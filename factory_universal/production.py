"""Persistent FIFO for Studio. HTTP threads only enqueue. One worker consumes jobs."""
import hashlib
import json
import re
import shutil
import sqlite3
import threading
import unicodedata
import uuid
import zipfile
from contextlib import ExitStack

MAX_BATCH = 20
MAX_ACTIVE = 32
WAKE = threading.Event()


class Problem(ValueError):
    def __init__(self, http, reason, code=''):
        self.http, self.reason, self.code = http, reason, code
        super().__init__(reason)


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS batches(
        id TEXT PRIMARY KEY, created_at TEXT NOT NULL, request_id TEXT UNIQUE,
        signature TEXT NOT NULL, reused INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS batch_items(
        batch_id TEXT NOT NULL REFERENCES batches(id), ordinal INTEGER NOT NULL,
        job_id TEXT NOT NULL REFERENCES jobs(id), PRIMARY KEY(batch_id,ordinal),
        UNIQUE (batch_id,job_id))""")
    db.execute('CREATE INDEX IF NOT EXISTS queue_status ON jobs(status)')
    # An already started native request is never replayed after a restart.
    db.execute("""UPDATE jobs SET status='failed',stage='interrupted',progress=100,
        message='Worker interrupted',error='Interrupted after starting. No automatic replay.'
        WHERE status='running'""")


def validate(api, body, batch):
    raw = body.get('topics') if batch else [body.get('topic')]
    if not isinstance(raw, list) or not 1 <= len(raw) <= 64:
        raise Problem(400, 'Enter 2–20 distinct topics')
    names = {}
    for value in raw:
        if not isinstance(value, str):
            raise Problem(400, 'Topic must be text')
        topic = unicodedata.normalize('NFC', ' '.join(value.split()))
        if not topic and batch:
            continue
        if not 3 <= len(topic) <= 180 or re.search(r'[\x00-\x1f\ud800-\udfff]', topic):
            raise Problem(400, 'Each topic must have 3–180 characters')
        names.setdefault(topic.casefold(), topic)
    if batch and not 2 <= len(names) <= MAX_BATCH:
        raise Problem(400, 'Enter 2–20 distinct topics')
    lang, duration = body.get('language'), body.get('duration_s')
    if not isinstance(lang, str) or lang not in api.LANGS:
        raise Problem(400, 'Language must be en, pl, ru or uk')
    if isinstance(duration, str) and duration.isdigit() and len(duration) == 2:
        duration = int(duration)
    if type(duration) is not int or duration not in api.DURATIONS:
        raise Problem(400, 'Duration must be 15, 30, 45 or 60 seconds')
    request_id = None
    if batch and 'request_id' in body:
        request_id = api.safe_id(body['request_id'])
        if not request_id:
            raise Problem(400, 'Invalid submission identifier')
    signature = hashlib.sha256(json.dumps([list(names),lang,duration]).encode()).hexdigest()
    return names, lang, duration, request_id, signature


def replay(db, request_id, signature):
    if not request_id:
        return None
    row = db.execute('SELECT id,signature,reused FROM batches WHERE request_id=?',(request_id,)).fetchone()
    if not row:
        return None
    if row['signature'] != signature:
        raise Problem(409, 'This submission identifier has already been used')
    ids = db.execute('SELECT job_id FROM batch_items WHERE batch_id=? ORDER BY ordinal',(row['id'],))
    return {'id':row['id'], 'job_ids':[r[0] for r in ids], 'reused':row['reused'], 'existing':True}


def enqueue(api, body, batch):
    names, lang, duration, request_id, signature = validate(api, body, batch)
    if request_id:
        with api.connect() as db:
            prior = replay(db, request_id, signature)
            if prior:
                return prior
    state = api.google_connection_status()
    if not state['ready']:
        raise Problem(503,state['message'],state['code'])
    if shutil.disk_usage(api.DATA).free < api.DISK_RESERVE_BYTES:
        raise Problem(507, 'Less than 2 GB free. No jobs were created.')
    origin = 'test' if not batch and body.get('origin') == 'test' else 'user'
    with api.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        prior = replay(db, request_id, signature)
        if prior:
            return prior
        active = db.execute("SELECT id,topic,status,language,duration_s,origin FROM jobs WHERE status IN ('queued','running')").fetchall()
        lookup = {row['topic'].casefold():row for row in active if
                  (row['language'],row['duration_s'],row['origin']) == (lang,duration,origin)}
        reused = len(names.keys() & lookup.keys())
        if len(active) + len(names) - reused > MAX_ACTIVE:
            raise Problem(429, 'Queue full. Try again when more videos are ready.', 'QUEUE_FULL')
        now = api.now()
        batch_id = str(uuid.uuid4())
        if batch:
            db.execute('INSERT INTO batches VALUES(?,?,?,?,?)',(batch_id,now,request_id,signature,reused))
        ids = []
        for pos,(key,topic) in enumerate(names.items(),1):
            existing = lookup.get(key)
            if existing:
                jid = existing['id']
            else:
                jid = str(uuid.uuid4())
                db.execute("""INSERT INTO jobs(id,created_at,updated_at,topic,language,duration_s,status,stage,progress,message,origin)
                    VALUES(?,?,?,?,?,?,'queued','queued',0,'Waiting in queue',?)""",(jid,now,now,topic,lang,duration,origin))
            ids.append(jid)
            if batch:
                db.execute('INSERT INTO batch_items VALUES(?,?,?)',(batch_id,pos,jid))
    WAKE.set()
    if batch:
        return {'id':batch_id,'job_ids':ids,'reused':reused}
    return {'id':jid,'status':existing['status'] if existing else 'queued','existing':bool(existing)}


def claim(api):
    with api.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute("SELECT 1 FROM jobs WHERE status IN ('running','validating','preflight') LIMIT 1").fetchone():
            return
        row = db.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY rowid LIMIT 1").fetchone()
        if row:
            db.execute("UPDATE jobs SET status='running', stage='research',updated_at=?,message='Preparing sources' WHERE id=?",
                       (api.now(), row[0]))
            return row[0]


def run_next(api):
    jid = claim(api)
    if not jid:
        return False
    try:
        api.cleanup()
        if shutil.disk_usage(api.DATA).free < api.DISK_RESERVE_BYTES:
            raise ValueError('Insufficient disk reserve')
        api.execute_job(jid)
    except Exception as exc:
        # Keep a failed item immutable and let the next topic run independently.
        with api.connect() as db:
            db.execute("""UPDATE jobs SET status='failed',stage='failed',progress=100,updated_at=?,
                message='Worker stopped',error=? WHERE id=? AND status='running'""",
                (api.now(),api.scrub_error(exc),jid))
    return True


def consume(api):
    while True:
        WAKE.clear()
        try:
            if run_next(api):
                continue
        except sqlite3.Error:
            # Lost claims are never re-sent. Recheck unstarted rows after a transient lock.
            pass
        WAKE.wait(5)


def queue_positions(db):
    return {row[0]:i for i,row in enumerate(db.execute(
        "SELECT id FROM jobs WHERE status='queued' ORDER BY rowid"),1)}


def compact(api, row, positions):
    job = dict(row)
    job['manifest'] = json.loads(job['manifest']) if job.get('manifest') else None
    result = api.public_job(job)
    if result['status'] in ('queued','running'):
        result['queue_position'] = positions.get(job['id'],0)
    full = result.get('manifest') or {}
    if full:
        keys = ('script','script_mode','sources','resolved_topic','resolved_entity_id','input_needed','input_reason','output_license','subtitle_count')
        result['manifest'] = {key:full[key] for key in keys if key in full}
        result['manifest']['media_providers'] = sorted({v['provider'] for v in full.get('visuals',[]) if v.get('provider')})
    return result


def summaries(db, batch_id=None):
    rows = db.execute("""SELECT b.id,b.created_at,COUNT(*) AS total,
        SUM(j.status='ready') AS ready_count, SUM(j.status IN ('queued','running')) AS active_count,
        SUM(j.status NOT IN ('ready','queued','running')) AS failed_count,
        MAX(CASE WHEN i.ordinal=1 THEN j.topic END) AS first_topic
        FROM batches b JOIN batch_items i ON i.batch_id=b.id JOIN jobs j ON i.job_id=j.id
        WHERE (? IS NULL OR b.id=?) GROUP BY b.id
        HAVING SUM(j.status!='expired')>0 ORDER BY b.created_at DESC LIMIT 20""",(batch_id,batch_id))
    return list(map(dict,rows))


def detail(api, bid):
    with api.connect() as db:
        db.execute('BEGIN')
        result = summaries(db,bid)
        if not result:
            raise Problem(404,'Batch not found')
        pos = queue_positions(db)
        rows = db.execute("""SELECT j.* FROM batch_items i JOIN jobs j ON j.id=i.job_id
            WHERE i.batch_id=? ORDER BY i.ordinal""",(bid,))
        return dict(result[0],jobs=[compact(api,r,pos) for r in rows])


def archive(api, handler, data):
    # Pin only complete exports before starting the response. Stream without
    # a duplicate MP4 or archive on disk, including during retention cleanup.
    files = []
    with ExitStack() as stack:
        for index, job in enumerate(data['jobs'],1):
            jid = api.safe_id(job['id'])
            if job['status'] != 'ready' or not jid or jid != job['id']:
                continue
            folder = api.RENDER / jid
            title = re.sub(r'[^\w. -]+',' ',job['topic'])[:68].strip(' .') or 'video'
            prefix = f'{index:02} - {title}/'
            if folder.is_symlink():
                raise Problem(409,'One of the videos is unavailable')
            for name in ('final.mp4','credits.txt','captions.srt','universal-manifest.json'):
                path = folder / name
                if name == 'captions.srt' and not path.exists() and not (job.get('manifest') or {}).get('subtitle_count'):
                    continue
                try:
                    if path.is_symlink() or not path.is_file():
                        raise OSError()
                    files.append((prefix+('video.mp4' if name=='final.mp4' else name),stack.enter_context(path.open('rb'))))
                except OSError:
                    raise Problem(409,'Video export unavailable. Refresh the list.')
        if not files:
            raise Problem(409,'No completed videos in this batch')
        handler.send_response(200)
        handler.send_header('Content-Type','application/zip')
        handler.send_header('Content-Disposition',f'attachment; filename="studio-{data["id"]}.zip"')
        handler.send_header('Cache-Control','no-store')
        handler.end_headers()
        try:
            with zipfile.ZipFile(handler.wfile,mode='w',compression=zipfile.ZIP_STORED) as out:
                rows = [{k:job[k] for k in ('id','topic','language','duration_s','status','stage')} for job in data['jobs']]
                out.writestr('summary.json',json.dumps({'id':data['id'],'jobs':rows},ensure_ascii=False,indent=2))
                for name,src in files:
                    with out.open(name,'w') as dest:
                        shutil.copyfileobj(src,dest,1024*256)
        except (BrokenPipeError,ConnectionResetError):
            return
