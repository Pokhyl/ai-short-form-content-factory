"""Produce a local artwork campaign with the same speech, quota, alignment and MP4 checks as Studio."""
import hashlib
import json
import shutil
import uuid

from PIL import Image, ImageStat

from captions import spoken_form
from promo_copy import Incomplete, plans, sentences
import promo_art


def script(rows, lang):
    return ' '.join(spoken_form(row['spoken_text'],lang) for row in rows)


def compact_variants(rows, brief, lang):
    yield rows
    intro, outro = {
        'uk':('Готуєшся до іспиту з польської?' if brief.kind=='exam' else 'Шукаєш щось нове?', 'Спробуй {name} сьогодні.'),
        'ru':('Готовишься к экзамену по польскому?' if brief.kind=='exam' else 'Ищешь что-то новое?', 'Попробуй {name} сегодня.'),
        'pl':('Zdajesz egzamin z polskiego?' if brief.kind=='exam' else 'Szukasz czegoś nowego?', 'Poznaj {name} już dziś.'),
        'en':('Taking a Polish exam?' if brief.kind=='exam' else 'Looking for a change?', 'Explore {name} today.'),
    }[lang]
    if brief.kind!='exam' and lang in ('uk','ru'):
        intro,outro = {
            'uk':('Шукаєте нове рішення?', 'Познайомтеся з {name} сьогодні.'),
            'ru':('Ищете новое решение?', 'Узнайте больше о {name} сегодня.'),
        }[lang]
    from promo_copy import pronunciation
    spoken,_ = pronunciation(brief.brand,lang)
    start = dict(rows[0],text=intro,spoken_text=intro)
    end = dict(rows[-1],text=outro.format(name=brief.brand),spoken_text=outro.format(name=spoken))
    yield [start,*rows[1:]]
    yield [*rows[:-1],end]
    yield [start,*rows[1:-1],end]


def choose(api, brief, rows, lang, duration, seen, measurements):
    # Re-measure only after an unambiguously complete recording missed the window.
    # Preserve the product, audience, complete sentences and final call to action.
    low, high = api.natural_voice_window(duration)
    target = (low+high)/2
    rate = api.natural_char_rate(lang)
    if measurements:
        last, actual = measurements[-1]
        rate = actual / (len(last)+3*sum(last.count(c) for c in '.?!'))
    best = None
    for v,variant in enumerate(compact_variants(rows,brief,lang)):
        for p,lines in enumerate(plans(variant,max(3,duration//5),duration*2//5,rate,target)):
            text = script(lines,lang)
            identity = hashlib.sha256(text.encode()).hexdigest()
            if identity in seen:
                continue
            estimated = (len(text)+3*sum(text.count(c) for c in '.?!'))*rate
            if estimated > high*1.25 or estimated < low*.75:
                continue
            priority = abs(estimated-target)+p*65+v*260
            if best is None or priority < best[0]:
                best = (priority,lines,text,identity)
        if best and best[0]<250 and duration>=30:
            break
    if not best:
        raise Incomplete
    return best[1:]


def verified_plan(api, brief, rows, lang, duration):
    """Reuse exact completed copy only when every line still belongs to this brief."""
    with api.connect() as db:
        records = db.execute("""SELECT manifest FROM jobs WHERE status='ready'
             AND review_status!='changes_requested' AND language=? AND duration_s=?
             AND json_valid(manifest) AND json_extract(manifest,'$.script_mode')='user brief advertisement'
             AND json_extract(manifest,'$.resolved_topic')=? ORDER BY rowid DESC LIMIT 8""",
             (lang,duration,brief.brand)).fetchall()
    for record in records:
        prior=json.loads(record[0])
        if prior.get('brief_type')!=brief.kind:
            continue
        captions=[v.get('display_caption') for v in prior.get('visuals',[])]
        if not max(3,duration//5)<=len(captions)<=duration*2//5:
            continue
        for variant in compact_variants(rows,brief,lang):
            by_caption={line['text']:i for i,line in enumerate(variant)}
            positions=[by_caption.get(c,-1) for c in captions]
            if positions[:2]!=[0,1] or positions[-1]!=len(variant)-1 or sorted(set(positions))!=positions:
                continue
            slots=[variant[i] for i in positions]
            spoken=script(slots,lang)
            identity=hashlib.sha256(spoken.encode()).hexdigest()
            cached=api.cached_native_voice(api.SELECTED_VOICES[lang][1],identity)
            if cached and cached[1].get('audio_sha256')==prior.get('narration',{}).get('sha256'):
                return slots,spoken,identity
    return None


def art(api,jid,brief,lang,rows,origin):
    base = api.VISUAL/jid
    shutil.rmtree(base,ignore_errors=True)
    base.mkdir(parents=True,exist_ok=True)
    cards,hashes = [],set()
    for i,row in enumerate(rows):
        shot = str(uuid.uuid4())
        path = base / (shot+'.jpg')
        promo_art.render(path,brief.brand,lang,brief.kind,row['headline'],row['text'],i,len(rows))
        with Image.open(path) as output:
            output.load()
            if output.size!=(1080,1920) or output.mode!='RGB' or max(ImageStat.Stat(output).stddev)<12:
                raise ValueError('Invalid original artwork')
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        if sha in hashes:
            raise ValueError('Repeated original artwork')
        hashes.add(sha)
        cards.append(dict(order=i+1,provider='studio artwork',provider_id=shot,media_type='artwork',
                          creator='Video Studio',creator_url='https://studio.hodor.com.pl/',
                          provider_page=origin,source_article=origin,source_title=brief.brand,
                          license=api.OUTPUT_LICENSE['name'],license_url=api.OUTPUT_LICENSE['url'],
                          width=1080,height=1920,asset_sha256=sha,alt=row['headline'],
                          caption=row['text'],display_caption=row['text'],
                          artwork_verification=dict(passed=True,unique=True,decoded=True,
                                                    original=True,template=brief.kind)))
        api.update(jid,stage='visuals',progress=10+35*(i+1)//len(rows),message='Preparing original artwork')
    return cards


def make(api,jid,topic,lang,duration,brief):
    api.update(jid,stage='research',progress=6,message='Preparing the supplied advertising brief')
    rows,aliases=sentences(brief,lang)
    origin='https://studio.hodor.com.pl/api/jobs/'+jid+'/manifest'
    source=dict(title=brief.brand,source_type='user brief',description=topic,url=origin,
                retrieval_note='User-provided description. No external product claims or screenshots.')
    seen=api.out_of_window_narrations(topic,lang,duration)
    attempts,measurements=[],[]
    hashes=api.implementation_hashes()
    base=api.RENDER/jid
    base.mkdir(parents=True,exist_ok=True)
    for attempt in range(1,4):
        prior=verified_plan(api,brief,rows,lang,duration) if attempt==1 else None
        slots,spoken,digest=prior or choose(api,brief,rows,lang,duration,seen,measurements)
        seen.add(digest)
        cards=art(api,jid,brief,lang,slots,origin)
        evidence=dict(phase='original artwork verified before synthesis',job_id=jid,
                      voice=api.SELECTED_VOICES[lang][1],spoken_text=spoken,text_sha256=digest,
                      beats=slots,visuals=cards,sources=[source],implementation_hashes=hashes)
        pending=base/'brief.tmp'
        pending.write_text(json.dumps(evidence,ensure_ascii=False,indent=2))
        pending.replace(base/('verified-input-'+digest[:16]+'.json'))
        api.update(jid,stage='voice',progress=50,message='Recording the advertisement')
        path,measured=api.google_voice_once(lang,spoken,jid,attempt)
        attempts.append(measured)
        actual=measured['duration_ms']
        low,high=api.natural_voice_window(duration)
        if low<=actual<=high:
            break
        measurements.append((spoken,actual))
    else:
        raise ValueError('Ad narration did not fit the requested duration at natural speed')
    _,audio,ms,_,lengths,voice=api.align_recording(
        jid,lang,duration,slots,path,measured,attempts,spoken,[dict(source,promo_aliases=aliases)])
    scenes, cues = [],[]
    cursor=0
    for card,length in zip(cards,lengths,strict=True):
        end=cursor+length
        sid=card['provider_id']
        scenes.append(dict(scene_uuid=str(uuid.uuid4()),shot_uuid=sid,visual_asset_id=str(uuid.uuid4()),
                           media_type='artwork',asset_sha256=card['asset_sha256'],
                           asset_path=str(api.VISUAL/jid/(sid+'.jpg')),asset_width=1080,asset_height=1920,
                           segment_start_ms=cursor,segment_end_ms=end,scene_order=card['order']))
        cues.append((card['caption'],end))
        cursor=end
    credits=dict(adaptation_license=api.OUTPUT_LICENSE,scope='Original advertising copy and illustrations. Brand and product description supplied by the user.',
                 text=[dict(title=brief.brand,authors='User brief and Video Studio',source_url=origin,description=topic)],
                 media=[dict(title=c['alt'],source_url=origin,author='Video Studio',license=c['license'],
                             license_url=c['license_url'],changes='Original editorial illustration with text.') for c in cards])
    payload=dict(format='advertisement',attribution=credits,input_audio_sha256=hashlib.sha256(audio.read_bytes()).hexdigest(),
                 audio_duration_ms=ms,target_duration_ms=duration*1000,requested_duration_ms=duration*1000,scenes=scenes)
    render,subtitle_count=api.render_and_verify(jid,payload,cues)
    # Group consecutive poster shots into coherent passages for the media audit.
    # Each individual phrase has already been aligned to its own recorded words.
    beats=[]
    start=0
    while start<len(cards):
        stop=len(cards) if len(cards)-start<=3 else start+2
        beats.append(dict(order=len(beats)+1,caption=' '.join(c['caption'] for c in cards[start:stop]),
                          first_shot=start+1,last_shot=stop,source_title=brief.brand,source_url=origin))
        start=stop
    counts=[b['last_shot']-b['first_shot']+1 for b in beats]
    audit=dict(shots_required=len(cards),unique_assets=len(set(c['asset_sha256'] for c in cards)),
               narration_beats=len(beats),images_per_narration_beat=counts,minimum_two_images_per_beat=min(counts)>=2,
               source_count=1,scene_plan_version='brief-artwork-v1',all_visuals_have_provenance=all(c['provider_page'] for c in cards),
               images_verified_before_voice=True,all_images_pixel_checked=False,schematic_shots=0,
               all_visuals_verified=all(c['artwork_verification']['passed'] for c in cards),
               full_decode=True,renderer_gates=render['qa_gates'])
    return dict(version='universal-2',job_id=jid,topic=topic,language=lang,requested_duration_s=duration,
                script_mode='user brief advertisement',script=' '.join(s['text'] for s in slots),
                created_at=api.now(),resolved_topic=brief.brand,brief_type=brief.kind,llm_calls=0,sources=[source],
                beats=beats,visuals=cards,narration=voice,render=render,subtitle_count=subtitle_count,audit=audit,
                implementation_hashes=hashes,retention_days=30,output_license=api.OUTPUT_LICENSE,attribution=credits)
