#!/usr/bin/env python3
import base64, hashlib, threading, json, os, re, shutil, sqlite3, subprocess, time, urllib.parse, urllib.request, uuid, wave, unicodedata, sys, signal, math
import production
import promo_copy
from datetime import datetime, timezone
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from visual_verifier import VisualVerifier
import photo_index
import explain
from captions import spoken_form

DATA=Path('/data'); ROOT=DATA/'factory-universal'; DB=ROOT/'jobs.sqlite3'
RENDER=DATA/'renders'; VISUAL=DATA/'visuals'; VOICE=DATA/'voiceovers'
SETTINGS=json.load(open(os.getenv('FACTORY_SETTINGS','/run/secrets/settings.json')))
PROVIDERS=json.load(open(os.getenv('VISUAL_CREDENTIALS','/run/secrets/visual-providers.json')))
PROJECT=json.load(open(os.getenv('PROJECT_SETTINGS','/run/secrets/n8n-project-settings.json')))
BASE_PATH=urllib.parse.urlparse(PROJECT.get('STUDIO_PUBLIC_ORIGIN','')).path.rstrip('/')
WORKER=os.getenv('MEDIA_WORKER_URL','http://shorts-v2-media-worker-1:3001').rstrip('/')
LANGS={'en':'en','pl':'pl','ru':'ru','uk':'uk'}; DURATIONS={15,30,45,60}
STOP=set('the and for with from that this are was were have has into its which their about when where what how why over under after before through between each more most some than then they them these those there here because while also such many much very just often can could will would been being who whose your you our not but all one two three first second new used made make use using known called include including during according part parts people роки років який яка яке які цей ця це ці того для про при після перед між через також може має було були його її їх свої свій вони він все усі більш менш дуже інші один одна одно дві два три что это как для при после перед между через также может имеет было его ее их свои он она все более менее очень другие אחד'.split())
ROOT.mkdir(parents=True,exist_ok=True)

def implementation_hashes():
 base=Path(__file__).parent
 return {name:hashlib.sha256((base/name).read_bytes()).hexdigest() for name in ('app.py','storyboard.py','visual_verifier.py','photo_duplicates.py','renderer.py','alignment_core.py','source_translation.py','occupational_sources.py','operational_examples.py','schematics.py','cosmology.py','captions.py','photo_index.py','explain.py','science_art.py','stock.py','production.py','promo_art.py','promo_copy.py','promotion.py','promo_business.py')}

def now(): return datetime.now(timezone.utc).isoformat()
class JobConnection(sqlite3.Connection):
 # sqlite3 commits/rolls back a managed connection but otherwise leaves it open.
 def __exit__(self,*args):
  try:return super().__exit__(*args)
  finally:self.close()
def connect():
 c=sqlite3.connect(DB,timeout=20,factory=JobConnection); c.row_factory=sqlite3.Row
 c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA busy_timeout=20000')
 return c
def init_db():
 with connect() as c:
  c.execute("""CREATE TABLE IF NOT EXISTS jobs(\n   id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,\n   topic TEXT NOT NULL, language TEXT NOT NULL, duration_s INTEGER NOT NULL,\n   status TEXT NOT NULL, stage TEXT NOT NULL, progress INTEGER NOT NULL,\n   message TEXT NOT NULL, error TEXT, manifest TEXT,\n   review_status TEXT NOT NULL DEFAULT 'pending', review_note TEXT)""")
  if 'origin' not in {row['name'] for row in c.execute('PRAGMA table_info(jobs)')}:c.execute("ALTER TABLE jobs ADD COLUMN origin TEXT NOT NULL DEFAULT 'user'")
  c.execute('CREATE TABLE IF NOT EXISTS source_decisions(topic_key TEXT NOT NULL,language TEXT NOT NULL,entity_id TEXT NOT NULL,decision TEXT NOT NULL,note TEXT,created_at TEXT NOT NULL,PRIMARY KEY(topic_key,language,entity_id))')
  c.execute("CREATE TABLE IF NOT EXISTS voice_attempts(job_id TEXT NOT NULL,attempt INTEGER NOT NULL,text_sha256 TEXT NOT NULL,voice TEXT NOT NULL,state TEXT NOT NULL,receipt TEXT,PRIMARY KEY(job_id,attempt))")
  production.init(c)
def update(jid,**fields):
 fields['updated_at']=now()
 with connect() as c:c.execute('UPDATE jobs SET '+','.join(k+'=?' for k in fields)+' WHERE id=?',(*fields.values(),jid))
def get_job(jid):
 with connect() as c:r=c.execute('SELECT * FROM jobs WHERE id=?',(jid,)).fetchone()
 if not r:return None
 d=dict(r);d['manifest']=json.loads(d['manifest']) if d['manifest'] else None;return d
def subject_rejected(topic,lang,entity_id):
 if not entity_id:return False
 try:
  with connect() as c:row=c.execute("SELECT decision FROM source_decisions WHERE topic_key=? AND language=? AND entity_id=?",(' '.join(topic.casefold().split()),lang,entity_id)).fetchone()
  return bool(row and row['decision']=='rejected')
 except sqlite3.OperationalError:return False
def reject_subject(topic,lang,entity_id,note='Owner rejected this source interpretation'):
 if not re.fullmatch(r'Q[1-9][0-9]*',str(entity_id)):raise ValueError('missing resolved subject identity')
 with connect() as c:c.execute("INSERT OR REPLACE INTO source_decisions(topic_key,language,entity_id,decision,note,created_at) VALUES(?,?,?,'rejected',?,?)",(' '.join(topic.casefold().split()),lang,entity_id,note,now()))

def public_job(j):
 if not j:return None
 result={k:j[k] for k in ('id','created_at','updated_at','topic','language','duration_s','status','stage','progress','message','error','review_status','review_note')}|{'manifest':j['manifest'],'origin':j.get('origin','user')}
 if j['status']=='ready':
  from cosmology import origin_question
  if origin_question(j['topic']) and (j.get('manifest') or {}).get('resolved_entity_id')!='Q323':
   result['subject_warning']='The source for this older video does not match the Big Bang. Create a new version before sharing.'
 return result
def safe_id(x):
 try:return str(uuid.UUID(x))
 except Exception:return None
def tokens(s):
 s=unicodedata.normalize('NFC',s or '').replace(chr(0x301),'')
 out=[]
 for x in re.findall(r'[^\W_]+',s or '',re.UNICODE):
  x=x.lower()
  if len(x)<=2 or x in STOP:continue
  if x.isascii() and x.isalpha():
   if len(x)>4 and x.endswith('ies') and x not in {'species','series'}:x=x[:-3]+'y'
   elif len(x)>4 and x.endswith('oes') and x not in {'shoes','canoes','oboes'}:x=x[:-2]
   elif len(x)>4 and x.endswith(('ches','shes','xes','zes')):x=x[:-2]
   elif len(x)>3 and x.endswith('s') and not x.endswith(('ss','us','is')) and x not in {'mars','news','lens','bias','species','series'}:x=x[:-1]
  out.append(x)
 return out
def topic_terms(text,lang):
  stop={
   'pl':set('jak sie się jest są oraz dla który która które tych tego lub w na od do z ze o po przy przez jakimi jakie ich może nie aby że ten ta to jest bylo było ich'.split()),
   'ru':set('как это для что где когда который которая которые этот эта эти из в во на по с со от при между после перед как не и а или чтобы'.split()),
   'uk':set('як це для що де коли який яка яке які цей ця ці із зі з в у на по при між після перед не і та або щоб'.split())
  }
  actions={
   'pl':r'^(rob\w*|zrob\w*|wytwarz\w*|produk\w*|powst\w*|tworz\w*|proces\w*|wykon\w*)$',
   'ru':r'^(дел\w*|сдел\w*|изготов\w*|производ\w*|созда\w*|получ\w*|процесс\w*)$',
   'uk':r'^(роб\w*|зроб\w*|виготов\w*|виробля\w*|виробниц\w*|створ\w*|отрим\w*|процес\w*)$'
  }
  if lang=='en':return [x for x in tokens(text) if x not in {'make','made','manufacture','manufacturing','produce','production','process','how'}]
  suffixes={
   'pl':('owego','owej','owym','owych','ego','emu','ych','ymi','ej','ami','ach','ania','enie','owa','owe','owy','owi','ów','om','em','ie','ki','ka','ek','y','i','a','e','u'),
   'ru':('иями','ями','ами','ого','ему','ому','ыми','ими','ая','яя','ое','ее','ые','ие','ых','их','ой','ый','ий','ую','юю','ам','ям','ах','ях','ов','ев','а','я','ы','и','е','о','у','ю'),
   'uk':('ями','ами','ого','ому','ої','ими','ими','ими','ая','яя','еє','іє','их','ій','ий','ою','єю','ам','ям','ах','ях','ів','ев','а','я','и','і','ї','е','о','у','ю')
  }
  out=[]
  for word in re.findall(r'[^\W_]+',unicodedata.normalize('NFC',text or '').replace(chr(0x301),'').lower(),re.UNICODE):
   if word in STOP or word in stop.get(lang,set()) or re.fullmatch(actions.get(lang,r'(?!)'),word):continue
   for suffix in suffixes.get(lang,()):
    if len(word)-len(suffix)>=4 and word.endswith(suffix):word=word[:-len(suffix)];break
   if len(word)>2:out.append(word)
  return out

def manufacturing_intent(text):
 return bool(re.search(r'\b(?:make|made|making|manufactur\w*|produc\w*|fabricat\w*|build|create|zrobi\w*|produk\w*|wytwarz\w*|powstaj\w*|изготов\w*|производ\w*|виробля\w*|виробниц\w*|виготов\w*)\b',text,re.I))

def manufacturing_subject(topic,lang):
 # Strip only recognized wrappers. Keep qualifiers, negation and word order.
 wrappers={
  'en':r'how (.+) (?:is|are) made|(?:manufacturing|production) of (.+)|(.+) (?:manufacturing|production)',
  'pl':r'(?:produkcja|wytwarzanie) (.+)',
  'ru':r'(?:производство|изготовление) (.+)',
  'uk':r'(?:виробництво|виготовлення) (.+)',
 }
 match=re.fullmatch(wrappers[lang],' '.join(source_title_key(topic).rstrip('?').split()))
 return next(group for group in match.groups() if group) if match else ''

def prior_ready_jobs(topic,lang,duration,entity):
 subject=manufacturing_subject(topic,lang) if entity else ''
 with connect() as db:
  rows=db.execute("""SELECT topic,manifest,review_status,review_note FROM jobs
      WHERE language=? AND duration_s=? AND status='ready' AND manifest IS NOT NULL
      AND (topic=? OR (?!='' AND json_extract(manifest,'$.resolved_entity_id')=?))
      ORDER BY (topic=?) DESC, created_at DESC""",(lang,duration,topic,subject,entity,topic)).fetchall()
 return [row for row in rows if row['topic']==topic or manufacturing_subject(row['topic'],lang)==subject][:12]

LEGAL_OUTCOME=re.compile(r'\b(?:death sentence|life imprisonment|sentenced to|prison sentence|'
                         r'kara (?:śmierci|pozbawienia wolności)|skazan\w* na|'
                         r'позбавлен\w* волі|лишени\w* свободы|до розстрілу|к расстрелу|'
                         r'засуджен\w* до|приговор[её]н\w* к)\b',re.I)

def incidental_manufacturing_history(text,topic):
 return manufacturing_intent(topic) and bool(LEGAL_OUTCOME.search(text)) and not bool(
  LEGAL_OUTCOME.search(topic) or re.search(r'\b(?:history|historic\w*|dziej\w*|histori\w*|істор\w*|истори\w*)\b',topic,re.I))

def incidental_material_behavior(text,topic):
 if not manufacturing_intent(topic):return False
 # Weather exposure, comparisons between products and damage after
 # manufacture do not establish an operation for a manufacturing beat.
 behavior=(r'\b(?:stronger than|harder than|more brittle than|mi[cę]ksz\w* niż|mocniejsz\w* niż|'
           r'міцніш\w* (?:ніж|за)|твердіш\w* (?:ніж|за)|прочнее (?:чем|обычн\w*)|'
           r'(?:internal|residual) stresses|внутрішн\w* напружен\w*|внутренн\w* напряжен\w*)\b'
           r'|\b(?:stored outdoors|outdoor exposure|przechowywan\w* na zewnątrz|'
           r'зберіга\w* на відкритому повітрі|хран\w* на открытом воздухе)\b'
           r'|\b(?:causes? (?:breakage|cracking)|will (?:break|crack|shatter)|'
           r'призвед\w* до (?:розлом\w*|руйнуван\w*|тріщин\w*)|'
           r'привед\w* к (?:разрушен\w*|растрескиван\w*))\b')
 if not re.search(behavior,text,re.I):return False
 applied=(r'\b(?:is|are|was|were) (?:then )?(?:heated|cooled|pressed|cut|shaped|fired|'
          r'dried|processed|treated)\b|\b(?:нагріва(?:ють|ється|ються)|охолоджу(?:ють|ється|ються)|пресую\w*|'
          r'випалю\w*|обробля\w*|нагрева\w*|охлажда\w*|обрабатыва\w*|'
          r'podgrzew\w*|schładza\w*|prasowan\w*|wypala\w*)\b')
 return not re.search(applied,text,re.I)

def process_signal(text,lang):
  patterns={
   'en':r'\b(melt(?:s|ed|ing)?|molten|form(?:s|ed|ing)?|blow(?:s|n|ing|pipe)?|anneal(?:s|ed|ing)?|cool(?:s|ed|ing)|inspect(?:s|ed|ing|ion|ions)?|furnaces?|batch|gobs?|press(?:es|ed|ing)?|feed(?:s|ing)?)\b',
   'pl':r'(top\w*|form\w*|wydmuch\w*|chłodz\w*|chlodz\w*|wyżarz\w*|wyzarz\w*|inspekc\w*|piec\w*|wsad\w*|kropl\w*)',
   'ru':r'(плав\w*|форм\w*|выдув\w*|охлажд\w*|отжиг\w*|провер\w*|печ\w*|смес\w*|капл\w*)',
   'uk':r'(плав\w*|форм\w*|видув\w*|охолодж\w*|відпал\w*|перевір\w*|печ\w*|шихт\w*|крап\w*)'
  }
  return len(re.findall(patterns.get(lang,patterns['en']),text or '',re.I|re.UNICODE))+len(re.findall({'en':r'\b(?:mix\w*|separat\w*|clean\w*|wash\w*|grind\w*|crush\w*|cook\w*|drain\w*|dry\w*|dri\w*|filter\w*|remov\w*|layer\w*|laid|add\w*|pour\w*|roll\w*|cut\w*|assembl\w*|bake\w*|stir\w*)','pl':r'\b(?:miesza\w*|rozdziel\w*|oczyszcz\w*|sus\w*|pras\w*|miel\w*|dodaj\w*|walc\w*|filtrow\w*)','ru':r'\b(?:смеш\w*|раздел\w*|очищ\w*|измельч\w*|дроб\w*|суш\w*|пресс\w*|фильтр\w*|добавля\w*|удаля\w*)','uk':r'\b(?:зміш\w*|розділ\w*|очищ\w*|подрібн\w*|прес\w*|суш\w*|фільтр\w*|дода\w*|видаля\w*)'}.get(lang,r'(?!)'),text or '',re.I|re.UNICODE))
WIKI_LAST_REQUEST=0.0
def pace_wikimedia_request(host):
 global WIKI_LAST_REQUEST
 if host.endswith('.wikipedia.org') or host in {'commons.wikimedia.org','www.wikidata.org','upload.wikimedia.org','thumb.wikimedia.org'}:
  pause=1.1-(time.monotonic()-WIKI_LAST_REQUEST)
  if pause>0:time.sleep(pause)
  WIKI_LAST_REQUEST=time.monotonic()

class WikiServiceError(ValueError):
 """MediaWiki may return an API error inside a successful HTTP response."""
 def __init__(self,error):
  self.reason=error.get('code','unknown') if isinstance(error,dict) else 'unknown'
  if self.reason in {'ratelimited','actionthrottledtext'}:
   self.code=429
  super().__init__('Wikimedia API unavailable: '+str(self.reason)[:80])

def check_wiki_response(data):
 if isinstance(data,dict) and data.get('error'):raise WikiServiceError(data['error'])
 return data

def http_json(url,headers=None,timeout=20):
 pace_wikimedia_request((urllib.parse.urlparse(url).hostname or '').lower())
 h={'User-Agent':'UniversalShortFactory/1.0 (https://studio.hodor.com.pl/; educational video research)','Accept':'application/json'};h.update(headers or {})
 with urllib.request.urlopen(urllib.request.Request(url,headers=h),timeout=timeout) as r:data=json.loads(r.read(8_000_000).decode('utf-8'))
 if urllib.parse.urlsplit(url).hostname in {'commons.wikimedia.org','www.wikidata.org'} or (urllib.parse.urlsplit(url).hostname or '').endswith('.wikipedia.org'):
  check_wiki_response(data)
 return data
class WikiHTML(HTMLParser):
 VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
 SKIP_TAGS={'script','style','table','figure','gallery'}
 SKIP_CLASSES={'mw-editsection','reference','navbox','metadata','mw-references-wrap','toc','sidebar','hatnote','ambox','vertical-navbox','reflist'}
 SKIP_SECTIONS={
  'en':{'references','notes','see also','further reading','external links','bibliography','works cited','sources'},
  'pl':{'przypisy','bibliografia','zobacz też','zobacz takze','dalsza lektura','linki zewnętrzne','źródła'},
  'ru':{'примечания','источники','литература','см. также','ссылки','внешние ссылки'},
  'uk':{'примітки','джерела','література','див. також','посилання','зовнішні посилання'}
 }
 def __init__(self,lang='en',paragraphs_only=False):
  self.paragraphs_only=paragraphs_only;self.paragraph_depth=0
  super().__init__(convert_charrefs=True);self.lang=lang;self.sup_level=0;self.sup_text=[];self.skip=0;self.skip_section=False;self.heading=None;self.heading_text=[];self.parts=[]
 def handle_starttag(self,tag,attrs):
  if self.sup_level:
   if tag not in self.VOID:self.sup_level+=1
   return
  if tag in {'h2','h3'}:
   if tag=='h2' and self.skip_section:self.skip_section=False
   self.heading=tag;self.heading_text=[];return
  if self.heading or self.skip_section:return
  if self.skip:
   if tag not in self.VOID:self.skip+=1
   return
  classes=set(dict(attrs).get('class','').split())
  if tag in self.SKIP_TAGS or classes&self.SKIP_CLASSES or (self.paragraphs_only and tag=='li'):
   if tag not in self.VOID:self.skip=1
   return
  if tag=='sup':self.sup_level=1;self.sup_text=[];return
  if tag=='sub':self.parts.append('_')
  if tag=='p':self.paragraph_depth+=1
  if tag in {'p','h4','li','br'}:self.parts.append('\n')
 def handle_endtag(self,tag):
  if self.sup_level:
   if tag not in self.VOID:self.sup_level-=1
   if not self.sup_level:
    value=''.join(self.sup_text).strip()
    if value and not re.fullmatch(r'\[[^\]]*\]|[⇨↗↑↓•*†‡]+',value):self.parts.append('^'+value)
    self.sup_text=[]
   return
  if self.heading:
   if tag==self.heading:
    name=re.sub(r'\s+',' ',' '.join(self.heading_text)).strip().lower();skip=self.SKIP_SECTIONS.get(self.lang,set())
    if tag=='h2' and name in skip:self.skip_section=True
     # Headings label structure but are not narration.
    self.heading=None;self.heading_text=[]
   return
  if self.skip_section:return
  if self.skip:
   if tag not in self.VOID:self.skip-=1
   return
  if tag=='p':self.paragraph_depth=max(0,self.paragraph_depth-1)
  if tag in {'p','h4','li'}:self.parts.append('\n')
  elif tag in {'a','b','strong','i','em','span'}:self.parts.append(' ')
 def handle_data(self,data):
  if self.sup_level:self.sup_text.append(data)
  elif self.heading:self.heading_text.append(data)
  elif not self.skip and not self.skip_section and (not self.paragraphs_only or self.paragraph_depth>0):self.parts.append(data)
 def text(self):
  raw=''.join(self.parts)
  raw=re.sub(r'[\t\f\v ]+',' ',raw)
  raw=re.sub(r' *\n+ *','\n',raw)
  return raw.strip()

def cache_fetch(key,fetch):
 cache=ROOT/'cache';cache.mkdir(exist_ok=True);path=cache/(hashlib.sha256(key.encode()).hexdigest()+'.json')
 try:
  if time.time()-path.stat().st_mtime<86400:
   data=json.loads(path.read_text())
   if not (isinstance(data,dict) and data.get('error')):return data
 except (OSError,ValueError):pass
 data=fetch()
 if not (isinstance(data,dict) and data.get('error')):
  tmp=path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
  try:tmp.write_text(json.dumps(data,ensure_ascii=False));tmp.replace(path)
  finally:tmp.unlink(missing_ok=True)
 return data
def measured_sentence_ms(text,lang):
 def measure():
  folder=ROOT/'tmp'/('speech-plan-'+str(uuid.uuid4()));folder.mkdir(parents=True,exist_ok=True)
  try:
   path=folder/'speech.wav';voice={'en':'en-us','pl':'pl','ru':'ru','uk':'uk'}[lang]
   subprocess.run(['espeak-ng','-v',voice,'-s','155','-w',str(path),'--',text],check=True,capture_output=True,timeout=15)
   with wave.open(str(path),'rb') as audio:return (audio.getnframes()*1000+audio.getframerate()-1)//audio.getframerate()
  finally:shutil.rmtree(folder,ignore_errors=True)
 return cache_fetch('speech-plan-natural-estimate-v2|'+lang+'|155|'+text,measure)
NATURAL_RATE_CACHE={}
def natural_char_rate(lang):
 if lang in NATURAL_RATE_CACHE:return NATURAL_RATE_CACHE[lang]
 from statistics import median
 try:
  with connect() as c:rows=c.execute("SELECT receipt FROM voice_attempts WHERE voice=? AND state='measured' AND receipt IS NOT NULL ORDER BY rowid DESC LIMIT 12",(SELECTED_VOICES[lang][1],)).fetchall()
  data=[json.loads(row['receipt']) for row in rows]
  values=[item['duration_ms']/item['characters'] for item in data if item.get('characters',0)>=120]
  if values:
   NATURAL_RATE_CACHE[lang]=median(values);return NATURAL_RATE_CACHE[lang]
 except (sqlite3.Error,ValueError,KeyError):pass
 NATURAL_RATE_CACHE[lang]={'en':65.0,'pl':65.0,'ru':70.0,'uk':70.0}[lang]
 return NATURAL_RATE_CACHE[lang]

NATURAL_INTERNAL_RATE_CACHE={}
def natural_internal_rate(lang):
 if lang in NATURAL_INTERNAL_RATE_CACHE:return NATURAL_INTERNAL_RATE_CACHE[lang]
 from statistics import median
 values=[]
 with connect() as db:rows=db.execute("SELECT job_id,receipt FROM voice_attempts WHERE voice=? AND state='measured' AND receipt IS NOT NULL ORDER BY rowid DESC LIMIT 12",(SELECTED_VOICES[lang][1],)).fetchall()
 for row in rows:
  try:
   receipt=json.loads(row['receipt']);digest=receipt['text_sha256']
   if not safe_id(row['job_id']) or not re.fullmatch('[a-f0-9]{64}',digest):continue
   evidence=json.loads((RENDER/row['job_id']/('verified-input-'+digest[:16]+'.json')).read_text())
   text=evidence['spoken_text']
   if hashlib.sha256(text.encode()).hexdigest()!=digest or evidence['voice']!=SELECTED_VOICES[lang][1]:continue
   estimate=measured_sentence_ms(text,lang)
   if estimate>0:values.append(receipt['duration_ms']/estimate)
  except (OSError,ValueError,KeyError):continue
 NATURAL_INTERNAL_RATE_CACHE[lang]=median(values) if values else None
 return NATURAL_INTERNAL_RATE_CACHE[lang]

def natural_duration_ms(text,lang):
 # Characters miss spoken numbers and punctuation. Blend two independently calibrated
 # estimates; eSpeak remains a silent internal measurement, never output audio.
 spoken=selected_voice_request(lang,text)['input']['text']
 characters=len(spoken)*natural_char_rate(lang);internal_rate=natural_internal_rate(lang)
 if internal_rate is None:return round(characters)
 return round((characters+measured_sentence_ms(spoken,lang)*internal_rate)/2)

def fit_narration(rows,count,lang,process_intent=False,duration_ms=None,required_sentence=None,natural=False,scope=(),accept=None,distinct_diagrams=False):
 # Exact-count duration-constrained selection over source sentences, measured in the selected voice.
 rate=natural_char_rate(lang) if natural else None
 cost_ms=lambda text:natural_duration_ms(text,lang)+round(rate) if natural else measured_sentence_ms(text,lang)
 step=10 if natural else 25
 budget=((duration_ms if duration_ms is not None else count*5000)-(0 if natural else 100))//step;states=[{} for _ in range(count+1)];states[0][(0,0)]=(0.0,())
 seen=set();candidates=[]
 for row in rows:
  norm=re.sub(r'\W+','',row[2].lower())
  if norm in seen:continue
  seen.add(norm);candidates.append(row)
  if len(candidates)>=240:break
 if len(candidates)>60:
  mandatory=next((row for row in candidates if row[2]==required_sentence),None)
  candidates=candidates[:40]+sorted(candidates[40:],key=lambda row:cost_ms(row[2]))[:20]
  if mandatory is not None and mandatory not in candidates:candidates[-1]=mandatory
 # Remember which scope terms a partial narration already covers. This
 # prevents a higher-ranked overview from replacing a topical plan of
 # the same length before the final scope check.
 scope_bits={term:1<<i for i,term in enumerate(sorted(scope))}
 full_scope=(1<<len(scope_bits))-1
 masks=[sum(scope_bits[term] for term in identifier_scope_terms(row[2],lang)&scope_bits.keys())
        for row in candidates] if scope_bits else [0]*len(candidates)
 present=0
 for mask in masks:present|=mask
 if present!=full_scope:return []
 normalized=[re.sub(r'\W+','',row[2].casefold()) for row in candidates] if natural else []
 actions=[visual_actions(row[2])-{'production'} for row in candidates]
 if distinct_diagrams:
  from schematics import relation
  relations=[relation(row[2]) for row in candidates]
 terms=[set(topic_terms(row[2],lang)) for row in candidates]
 penalties=[]
 conflicts=[]
 for i in range(len(candidates)):
  pair=[]
  blocked=set()
  for j in range(len(candidates)):
   if (process_intent and actions[i]&actions[j]) or (distinct_diagrams and relations[i]==relations[j]) or (natural and (normalized[i] in normalized[j] or normalized[j] in normalized[i])):
    blocked.add(j)
   overlap=len(terms[i]&terms[j])/max(1,len(terms[i]|terms[j]))
   pair.append((8*len(actions[i]&actions[j]) if process_intent else 0)+(10*overlap if overlap>.35 else 0))
  penalties.append(pair)
  conflicts.append(blocked)
 required=next((i for i,row in enumerate(candidates) if row[2]==required_sentence),None)
 if required_sentence and required is None:return []
 if required is not None:
  cost=(cost_ms(candidates[required][2])+step-1)//step
  if cost>budget:return []
  states[0].clear();states[1][(cost,masks[required])]=(candidates[required][0],(required,))
 for index,(score,source_index,sentence,words) in enumerate(candidates):
  if index==required:continue
  cost=(cost_ms(sentence)+step-1)//step
  if cost>budget:continue
  for selected in range(min(count,index+1+(required is not None)),0,-1):
   for (used,covered),(total,chosen) in list(states[selected-1].items()):
    target=used+cost
    if target>budget:continue
    if not conflicts[index].isdisjoint(chosen):continue
    candidate=(total+score-sum(penalties[index][old] for old in chosen),chosen+(index,))
    key=(target,covered|masks[index])
    if key not in states[selected] or candidate[0]>states[selected][key][0]:states[selected][key]=candidate
 if not states[count]:return []
 options=[(used,value) for (used,covered),value in states[count].items()
          if covered==full_scope and (not natural or used*step >= (duration_ms or count*5000)*.85)]
 if not options:return []
 # Natural speech must occupy the requested window; relevance breaks timing ties.
 target=(duration_ms or count*5000)*.95
 def rank(item):
  # Within one percentage point of the target, prefer coherent facts to
  # an incidental sentence that happens to be milliseconds closer.
  error=abs(item[0]*step-target)
  return (-max(0,error-target*.01),item[1][0],-error) if natural else (item[1][0],item[0])
 for _,(_,chosen) in sorted(options,key=rank,reverse=True) if accept else [max(options,key=rank)]:
  slots=[{'text':candidates[index][2],'language':lang,'source_index':candidates[index][1],'source_sentence':candidates[index][2],'score':candidates[index][0]} for index in chosen]
  if accept is None or accept(slots):return slots
 return []

def source_title_key(text):
 return unicodedata.normalize('NFKC',text).casefold().strip()

def joined_topic_title(topic):
 # Candidate for accidental word splitting, never a loose search synonym.
 parts=source_title_key(topic).split()
 if len(parts)!=2 or not all(part.isalpha() and len(part)>=2 for part in parts):return ''
 joined=''.join(parts)
 return joined if len(joined)>=7 else ''

def exact_source_title(topic,title):
 requested=source_title_key(topic)
 actual=source_title_key(title)
 if requested==actual:return 2
 return int(bool(joined_topic_title(topic)) and joined_topic_title(topic)==actual)

def source_match_rank(topic,source):
 return max(exact_source_title(topic,source.get('title','')),int(bool(joined_topic_title(topic)) and joined_topic_title(topic)==source.get('joined_title_alias')))

def topic_identifier(topic):
 candidates={}
 for match in re.finditer(r'(?<!\w)[A-Za-z0-9]+(?:[-.][A-Za-z0-9]+)*(?!\w)',topic):
  name=match[0]
  if 3<=len(name)<=40 and re.search('[A-Za-z]',name) and re.search('[0-9]',name):
   candidates.setdefault(name.casefold(),name)
 return next(iter(candidates.values())) if len(candidates)==1 else ''

def identifier_article(identifier,lang):
 def fetch():
  for query_lang in dict.fromkeys((lang,'en','pl','ru','uk')):
   params={'action':'query','titles':identifier,'redirects':1,'prop':'langlinks|pageprops','lllang':lang,'format':'json','formatversion':2}
   query=http_json('https://'+query_lang+'.wikipedia.org/w/api.php?'+urllib.parse.urlencode(params),timeout=12).get('query',{})
   pages=query.get('pages',[])
   if not pages or not pages[0].get('pageid') or 'disambiguation' in pages[0].get('pageprops',{}):continue
   page=pages[0]
   # Treat acronym redirects to a section as references, not entity identities.
   if any(row.get('tofragment') for row in query.get('redirects',[])):continue
   native=page['title'] if query_lang==lang else next((link['title'] for link in page.get('langlinks',[]) if link['lang']==lang),'')
   return {'title':page['title'],'language':query_lang,'native_title':native,
           'url':'https://'+query_lang+'.wikipedia.org/wiki/'+urllib.parse.quote(page['title'].replace(' ','_'))}
  return {}
 return cache_fetch('identifier-article-v1|'+lang+'|'+source_title_key(identifier),fetch)

def wikipedia(topic,lang):
  identifier=topic_identifier(topic)
  reference=identifier_article(identifier,lang) if identifier else {}
  if reference and not reference['native_title']:return []
  native_title=reference.get('native_title','')
  scoped_identifier=bool(native_title and source_title_key(topic)!=source_title_key(identifier))
  queries=[(topic,6)]
  made=manufacturing_intent(topic)
  core=list(dict.fromkeys(topic_terms(topic,lang)))
  suffix={'en':'manufacturing process','pl':'proces produkcji','ru':'процесс производства','uk':'процес виробництва'}
  stage={'en':'production method materials equipment','pl':'metoda produkcji materiały urządzenia','ru':'способ производства материалы оборудование','uk':'спосіб виробництва матеріали обладнання'}
  if made and core:
   subject=' '.join(core)
   if lang=='en':queries.insert(0,(subject+' making',8))
   else:queries.append((subject+' '+stage[lang],8))
   queries.insert(0,(subject+' '+suffix[lang],8))
  hits=[];seen=set();search_error=None
  for query,limit in ([] if native_title else queries):
   q=urllib.parse.urlencode({'action':'query','list':'search','srsearch':query,'srlimit':str(limit),'srnamespace':'0','format':'json','formatversion':'2'})
   try:data=check_wiki_response(http_json('https://'+lang+'.wikipedia.org/w/api.php?'+q,timeout=22))
   except WikiServiceError as failure:
    if getattr(failure,'code',None)==429:raise
    search_error=failure
    # The search index is separate from direct article access.
    if not hits:
     direct=urllib.parse.urlencode({'action':'query','titles':topic,'redirects':1,'prop':'pageprops','format':'json','formatversion':'2'})
     pages=http_json('https://'+lang+'.wikipedia.org/w/api.php?'+direct,timeout=20).get('query',{}).get('pages',[])
     hits.extend(page['title'] for page in pages if page.get('pageid') and 'disambiguation' not in page.get('pageprops',{}))
    break
   for hit in (data.get('query') or {}).get('search') or []:
    title=str(hit.get('title') or '').strip();key=str(hit.get('pageid') or title)
    if title and key not in seen:seen.add(key);hits.append(title)
  # A qualified homonym can dominate the search for a broken compound.
  # Try the joined spelling while retaining priority for any valid exact article.
  joined=joined_topic_title(topic)
  joined_target=''
  if joined and not native_title and not made and not any(exact_source_title(topic,title)==1 for title in hits):
   q=urllib.parse.urlencode({'action':'query','titles':joined,'redirects':1,'prop':'pageprops','format':'json','formatversion':'2'})
   pages=(http_json('https://'+lang+'.wikipedia.org/w/api.php?'+q,timeout=22).get('query') or {}).get('pages',[])
   page=pages[0] if len(pages)==1 else {}
   if page.get('pageid') and 'disambiguation' not in page.get('pageprops',{}):
    joined_target=page['title']
    if joined_target not in hits:hits.append(joined_target)
  core_set=set(core);method_terms=set(topic_terms({'en':'manufacturing making production process materials equipment','pl':'produkcja wytwarzanie proces materiały urządzenia','ru':'производство изготовление процесс материалы оборудование','uk':'виробництво виготовлення процес матеріали обладнання'}[lang],lang))
  def core_matches(title):
   words=set(topic_terms(title,lang))
   if lang!='en':
    roots=grounding_terms(title,lang)
    return {term for term in core_set if term[:4] in roots}
   return {term for term in core_set if term in words or (made and len(term)>=4 and any(word.startswith(term) and word[len(term):] in {'making','manufacturing','production','blowing'} for word in words))}
  hits=[title for title in hits if title==joined_target or exact_source_title(topic,title) or core_matches(title) or (made and bool(set(topic_terms(title,lang))&method_terms))]
  if made and len(core_set)>1:
   hits=[title for title in hits if core_matches(title)==core_set or bool((set(topic_terms(title,lang))-core_set)&method_terms) or (core_matches(title) and re.search(r'manufactur|produc|fabricat|process|produk|wytwarz|proces|производ|изготов|процесс|виробниц|виготов|процес',title,re.I))]
  hits=sorted(hits,key=lambda title:(-max(int(title==joined_target),exact_source_title(topic,title)),-len(core_matches(title)),-int(made and bool(re.search(r'making|manufactur|production|produk|wytwarz|производ|изготов|виробниц|виготов',title,re.I))),hits.index(title)))
  if native_title:hits=[native_title]
  if not hits and search_error:raise search_error
  if not hits:
   hints=['uk','ru','en','pl'] if re.search('[іїєґІЇЄҐ]',topic) else ['ru','uk','en','pl'] if re.search('[А-Яа-яЁё]',topic) else ['pl','en','ru','uk'] if re.search('[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]',topic) else ['en','pl','ru','uk']
   def foreign_hits(query_lang,brief):
    q=urllib.parse.urlencode({'action':'query','list':'search','srsearch':brief,'srlimit':'6','srnamespace':'0','format':'json','formatversion':'2'})
    return (http_json('https://'+query_lang+'.wikipedia.org/w/api.php?'+q,timeout=22).get('query') or {}).get('search') or []
   subject_match=re.fullmatch(r'(?:как|як)\s+[^\W\d_]+\s+(.+?)\s*[?]?',topic.strip(),re.I)
   for query_lang in hints:
    if query_lang==lang:continue
    foreign=foreign_hits(query_lang,topic)
    if not foreign and subject_match and query_lang in {'ru','uk'}:
     # Retry a short how-question by its subject when the full query returns
     # nothing. Require the complete subject in the native article title.
     subject=subject_match[1].strip()
     def roots(text):return grounding_terms(text.casefold().replace('ё','е'),query_lang)
     required=roots(subject)
     if len(required)>=2:
      foreign=[hit for hit in foreign_hits(query_lang,subject) if roots(hit['title'])==required]
    if not foreign:continue
    query_terms=grounding_terms(topic.casefold().replace('ё','е'),query_lang)
    def foreign_rank(hit):
     title_terms=grounding_terms(hit['title'].casefold().replace('ё','е'),query_lang)
     return (bool(query_terms&title_terms) and (len(title_terms)>1 or len(query_terms)==1),len(query_terms&title_terms)/max(1,len(title_terms)),-len(title_terms))
    foreign.sort(key=foreign_rank,reverse=True)
    if not foreign_rank(foreign[0])[1]:continue
    q=urllib.parse.urlencode({'action':'parse','page':foreign[0]['title'],'prop':'langlinks','format':'json'})
    links=(http_json('https://'+query_lang+'.wikipedia.org/w/api.php?'+q,timeout=22).get('parse') or {}).get('langlinks') or []
    translated=next((link.get('*') or link.get('title') for link in links if link.get('lang')==lang),'')
    if translated:hits=[translated];break
  out=[]
  for title in hits[:10]:
   try:
    q=urllib.parse.urlencode({'action':'parse','page':title,'prop':'text|langlinks','disableeditsection':'1','disablelimitreport':'1','format':'json'})
    parsed=http_json('https://'+lang+'.wikipedia.org/w/api.php?'+q,timeout=22).get('parse') or {}
    actual=str(parsed.get('title') or title).strip();html=((parsed.get('text') or {}).get('*') or '')
    parser=WikiHTML(lang,paragraphs_only=True);parser.feed(html);text=parser.text()
    if actual and len(text)>220 and 'may refer to:' not in text[:600].lower():out.append({'title':actual,'joined_title_alias':joined if title==joined_target else '','url':'https://'+lang+'.wikipedia.org/wiki/'+urllib.parse.quote(actual.replace(' ','_')),'text':text,'visual_title':actual if lang=='en' else next((str(link.get('*') or link.get('title') or '') for link in parsed.get('langlinks',[]) if link.get('lang')=='en'),''),'scoped_identifier':identifier if scoped_identifier else ''})
   except Exception as e:
    if getattr(e,'code',None)==429:raise
    continue
   if len(out)>=6:break
  return out
def sentences(paragraph):
 abbreviations=r'\b(?:англ|анг|нім|фр|лат|пол|ісп|нем|исп|итал|грец|польск|укр|рос|ang|niem|fr|łac|hiszp|e\.g|i\.e|U\.S|U\.K|Mr|Mrs|Dr|Prof|Inc|Ltd|Corp|Co|im|np|m\.in|m\.st|нар|род|itp|itd|tj|tzn|tzw|ok|godz|proc|por|rys|św|woj|pow|млн|млрд|тис|тыс|т\.е|т\.д|т\.п|гг|рис|ім|ст)\.'
 abbreviations+=r'|\b(?:ul|al|pl)\.(?=\s+[A-ZĄĆĘŁŃÓŚŹŻ])|(?<=\b[12]\d{3} )r\.'
 abbreviations+=r'|(?<=\d\s)(?:а\.\s*[ое]|a\.\s*u)\.(?=\s*[,;])'
 # A parenthetical language, date or acronym must not sever an article lead.
 protected=re.sub(r'\([^()\n]{1,250}\)',lambda m:m[0].replace('.',chr(0x2024)),paragraph)
 protected=re.sub(abbreviations,lambda match:match.group(0).replace('.',chr(0x2024)),protected,flags=re.I)
 protected=re.sub(r'(?<!\w)([A-ZА-ЯІЇЄҐ])\.(?=\s+[A-ZА-ЯІЇЄҐ])',lambda match:match.group(1)+chr(0x2024),protected)
 return [part.replace(chr(0x2024),'.') for part in re.split(r'(?<=[.!?])\s+',protected.strip())]

def unsupported_qualifier(sentence,topic,sources):
 # An article about a broad class does not establish photos for an unrepresented subtype.
 core=set(topic_terms(topic,'en'));represented=set().union(*(set(tokens(source['title'])) for source in sources))
 grammar=STOP|set('around near within without throughout against among like unlike than onto into larger smaller largest smallest longest shortest numerous several certain various different remaining potential potentially another other such these those total overall individual particular single multiple large small great higher lower historical modern'.split())
 words=re.findall(r'[^\W_]+',sentence.lower(),re.UNICODE)
 for index,word in enumerate(words):
  if not index or not set(tokens(word))&core:continue
  qualifier=words[index-1]
  if len(qualifier)<3 or not qualifier.isalpha() or qualifier in grammar or qualifier in core:continue
  if not set(tokens(qualifier))<=represented:return True
 return False

def entity_profile(sources,lang):
 if not sources:return {}
 title=sources[0].get('visual_title') or sources[0]['title']
 lookup_lang='en' if sources[0].get('visual_title') else lang
 def retrieve():
  query=urllib.parse.urlencode({'action':'query','titles':title,'prop':'pageprops','format':'json','formatversion':'2','redirects':'1'})
  pages=http_json('https://'+lookup_lang+'.wikipedia.org/w/api.php?'+query,timeout=20).get('query',{}).get('pages',[])
  qid=next((page.get('pageprops',{}).get('wikibase_item') for page in pages if page.get('pageprops',{}).get('wikibase_item')),None)
  if not qid:return {}
  entity=http_json('https://www.wikidata.org/wiki/Special:EntityData/'+qid+'.json',timeout=20).get('entities',{}).get(qid,{})
  claims=entity.get('claims',{})
  values=lambda prop:[item.get('mainsnak',{}).get('datavalue',{}).get('value') for item in claims.get(prop,[])]
  types={value.get('id') for value in values('P31') if isinstance(value,dict)}
  labels=entity.get('labels',{});name=labels.get('en',{}).get('value') or title
  native=labels.get(lang,{}).get('value') or sources[0]['title']
  descriptions=entity.get('descriptions',{})
  aliases=[name]+[value['value'] for value in entity.get('aliases',{}).get('en',[]) if len(value.get('value','').split())<=4]
  categories=[value for value in values('P373') if isinstance(value,str)]
  kind='human' if 'Q5' in types else 'concept' if name[:1].islower() else 'entity'
  english_text=sources[0]['text'] if lang=='en' else ''
  if kind=='concept' and not english_text and lookup_lang=='en':
   try:
    query=urllib.parse.urlencode({'action':'parse','page':title,'prop':'text','format':'json'})
    parsed=http_json('https://en.wikipedia.org/w/api.php?'+query,timeout=20).get('parse',{})
    parser=WikiHTML('en',paragraphs_only=True);parser.feed(parsed.get('text',{}).get('*',''))
    english_text=parser.text()[:5000]
   except Exception:pass
  vocabulary=sorted(set(tokens(english_text[:5000]+' '+descriptions.get('en',{}).get('value',''))))[:350]
  visual_lead=sentences(english_text.splitlines()[0])[0][:400] if kind=='concept' and english_text.strip() else ''
  return {'id':qid,'kind':kind,'name':name,'native_name':native,
          'native_description':descriptions.get(lang,{}).get('value',''),'visual_vocabulary':vocabulary,
          'labels':{language:labels.get(language,{}).get('value','') for language in LANGS},
          'aliases':list(dict.fromkeys(aliases))[:8],
          'commons_category':categories[0] if categories else '',
          'visual_description':visual_lead or re.sub(r'\s+since\b.*$','',descriptions.get('en',{}).get('value',''),flags=re.I).strip(),
          'visual_description_source':('https://en.wikipedia.org/wiki/'+urllib.parse.quote(title.replace(' ','_'))) if visual_lead else 'https://www.wikidata.org/wiki/'+qid,
          'source_url':'https://www.wikidata.org/wiki/'+qid}

 prefix='subject-profile-native-v1|' if lookup_lang!='en' else 'subject-profile-v5|'
 try:return cache_fetch(prefix+lang+'|'+title,retrieve)
 except urllib.error.HTTPError as error:
  if error.code in {429,503}:raise
  return {}
 except Exception:return {}
def omit_parenthetical_asides(text):
 depth=0;out=[]
 for char in text:
  if char=='(':depth+=1;continue
  if char==')':
   if depth:depth-=1;continue
  if not depth:out.append(char)
 return re.sub(r'\s+',' ',''.join(out)).strip()
def verified_human_categories(candidates,profile):
 root='Category:'+profile.get('commons_category','')
 if root=='Category:':return set()
 names=list(dict.fromkeys([profile.get('commons_category',''),profile.get('name','')]))
 def personal(category):
  value=category.removeprefix('Category:')
  return any(re.match(r'^(?:Portraits of |Photographs of |Cropped portraits of )?'+re.escape(name)+r'(?:$| (?:in|at|wearing|speaking|visiting|by)\b)',value,re.I) for name in names if name)
 wanted={category for p in candidates for category in p.get('categories',[]) if category!=root and personal(category)}
 wanted=set(sorted(wanted)[:50]);parents={};frontier=set(wanted)
 for _ in range(3):
  if not frontier:break
  titles='|'.join(sorted(frontier))
  def retrieve():
   params={'action':'query','titles':titles,'prop':'categories','cllimit':'max','format':'json'};found={}
   for _page in range(4):
    data=http_json('https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode(params),timeout=20)
    for page in data.get('query',{}).get('pages',{}).values():
     found.setdefault(page['title'],[]).extend(category['title'] for category in page.get('categories',[]))
    if not data.get('continue'):break
    params.update(data['continue'])
   return found
  parents.update(cache_fetch('commons-person-category-parents-v1|'+titles,retrieve))
  frontier={parent for category in frontier for parent in parents.get(category,[]) if parent!=root and parent not in parents and personal(parent)}
 def reaches(category,seen):
  if category==root:return True
  if category in seen:return False
  return any(reaches(parent,seen|{category}) for parent in parents.get(category,[]) if parent==root or personal(parent))
 return {category for category in wanted if reaches(category,set())}

def bind_human_images(candidates,profile):
 candidates=bind_place_images(candidates,profile)
 commons=[p for p in candidates if p.get('provider')=='commons'];entities={}
 verified_categories=verified_human_categories(commons,profile)
 for start in range(0,len(commons),50):
  batch=commons[start:start+50];ids='|'.join('M'+p['id'] for p in batch)
  if not ids:continue
  def retrieve():
   query=urllib.parse.urlencode({'action':'wbgetentities','ids':ids,'props':'claims','format':'json'})
   return http_json('https://commons.wikimedia.org/w/api.php?'+query,timeout=25).get('entities',{})
  try:entities.update(cache_fetch('commons-depicts-v1|'+ids,retrieve))
  except urllib.error.HTTPError as error:
   if error.code in {429,503}:raise
  except Exception:pass
 for p in commons:
  entity=entities.get('M'+p['id'],{});statements=entity.get('statements') or entity.get('claims') or {}
  depicts={claim.get('mainsnak',{}).get('datavalue',{}).get('value',{}).get('id') for claim in statements.get('P180',[])}
  category='Category:'+profile.get('commons_category','')
  if profile['id'] in depicts:basis='Commons structured depicts statement'
  elif profile.get('commons_category') and category in p.get('categories',[]):basis='Wikidata-linked Commons category'
  elif verified_categories.intersection(p.get('categories',[])):basis='Verified personal subcategory of Wikidata-linked Commons category'
  else:continue
  p['identity_verification']={'entity_id':profile['id'],'basis':basis,'file_page':p['source_url'],'entity_source':profile['source_url']}
 return candidates

def grounding_terms(text,lang):
 return {term[:4] if lang!='en' else term for term in topic_terms(text,lang)}

def context_dependent_sentence(text):
 # Detached continuations and strings of precision measurements
 # often fit the timer but make poor standalone spoken explanations.
 if re.match(r'^(?:При этом|При цьому|Із цього|Зокрема|В частности|По этой причине|З цієї причини|In this case|For this reason|W tym przypadku|Ponadto)\b',text,re.I):return True
 if re.search(r'±|\d+[,.]\d{4,}\b',text) or len(re.findall(r'\b\d+(?:[,.]\d+)?\b',text))>4:return True
 stems=[w[:6] for w in re.findall(r'[^\W\d_]{6,}',text.casefold())]
 if any(stems.count(stem)>=4 for stem in set(stems)):return True
 # Comparisons to omitted examples and editorial signposts do not stand alone.
 omitted=r'\b(?:even more (?:\w+ ){0,2}(?:examples|variants|forms|cases|versions)|as (?:noted|mentioned|discussed|described|shown) (?:above|below|earlier)|see (?:also|below|above)|discussed (?:below|later)|in the next section|як (?:вже )?згадувалося|розглядається далі|як зазначено вище|как (?:уже )?упоминалось|рассматривается далее|см\. выше|jak wspomniano|omówion\w* (?:dalej|poniżej))\b'
 if re.search(omitted,text,re.I):return True
 # Source paragraphs may refer to material omitted from a short video.
 leading=r'^(?:pozostał\w* częś\w*|поверх (?:цієї |такої )?маси|поверх (?:этой |такой )?массы|решта|остальн\w* часть|the remaining part|był on|była ona|byli oni|były one|ось чому|вот почему|that is why|that.s why|dlatego|згодом|пізніше|затем|впоследствии|subsequently|later|potem|następnie|the (?:outcome|result|wooden frame)\b|finally|lastly|unfortunately|according to some|according to many|furthermore|moreover|however|another|other|therefore|thus|in addition|for example|examples? include|another example|нарешті|на жаль|за оцінкою|по мнению|według niektórych|наостанок|крім того|однак|але|проте|зрештою|інше|інша|інший|отже|таким чином|наприклад|наконец|кроме того|однако|другое|другой|другая|следовательно|таким образом|например|wreszcie|ponadto|jednak|zatem|na przykład|na koniec)\b'
 references=r'\b(?:цього|цієї|цих|цим|цими|цій|этими|цей|ця|цю|ці|їх|її|його|такі|таких|такого|такої|така|такою|этой|этого|этих|такие|таких|такая|такой|такую|такое|tych|tej|tego|takie|takich|this|these|those|such)\b'
 pronouns=r'^(?:he|she|it|they|their|its|он|она|оно|они|его|ее|её|их|він|вона|воно|вони|це|його|її|їх|one|ona|ono|oni|jej|jego|ich)\b'
 reference=re.search(references,text,re.I)
 dangling=bool(reference and len(text[:reference.start()].split())<5)
 intro=re.match(r'^(?:in|on|at|during|among|for|under|within)\s+[^,]{1,65},\s*',text,re.I)
 unresolved=bool(intro and re.search(pronouns,text[intro.end():],re.I))
 omitted_expression=bool(re.search(r'\b(?:equation|formula|expression)\b[^.!?]{0,120}\b(?:is|are|was|were|becomes?)\s*[.!?]$',text,re.I))
 incomplete_date_clause=re.search(r'\b\w{4,}(?:aną|oną|anego|onego)\s+w\s+[12]\d{3}\s+r\.$',text,re.I)
 # An ordinal used as a pronoun needs a preceding named set. A numbered
 # subject such as "the first lighthouse" already supplies its own noun.
 bare_ordinal=r'^(?:the (?:first|second) (?:missed|hit|failed|succeeded|was|were)|(?:pierwszy|drugi|pierwsza|druga) (?:chybi\w*|trafi\w*|uderzy\w*|upad\w*|by[łl]\w*|zosta\w*)|(?:перший|другий|перша|друга) (?:влуч\w*|промах\w*|був|була)|(?:первый|второй|первая|вторая) (?:попал\w*|промах\w*|был\w*|была))\b'
 return bool(re.search(leading,text,re.I) or dangling or re.search(pronouns,text,re.I) or unresolved or omitted_expression or incomplete_date_clause or re.search(bare_ordinal,text,re.I))


def attach_native_aliases(sources,lang):
 if not sources or len(topic_terms(sources[0]['title'],lang))!=2:return sources
 title=sources[0]['title']
 def retrieve():
  query=urllib.parse.urlencode({'action':'query','titles':title,'prop':'redirects','rdlimit':'20','format':'json','formatversion':'2'})
  data=http_json('https://'+lang+'.wikipedia.org/w/api.php?'+query,timeout=20)
  return [r['title'] for page in data.get('query',{}).get('pages',[]) for r in page.get('redirects',[]) if r.get('ns',0)==0]
 try:sources[0]['native_aliases']=cache_fetch('native-topic-aliases-v1|'+lang+'|'+title,retrieve)
 except Exception:sources[0]['native_aliases']=[]
 return sources
def narrative_focus(sources,topic,lang):
 if not sources:return set()
 if sources[0].get('translation_model'):
  return grounding_terms(sources[0]['text'].splitlines()[0],lang)&grounding_terms(topic,lang)
 title=sources[0]['title'];terms=topic_terms(title,lang)
 if len(terms)!=2:return set()
 root=lambda term:term[:4] if lang!='en' else term
 head=root(terms[-1]);focus={root(terms[0])}
 for alias in sources[0].get('native_aliases',[]):
  words=topic_terms(alias,lang)
  if len(words)==2 and root(words[-1])==head:focus.add(root(words[0]))
 return focus

def source_overview_mode(sources):
 return bool(sources and sources[0].get('entity_profile',{}).get('id')) or any(source.get('source_type') in {'structured definition','government occupation'} for source in sources)

def biography_signal(text):
 # Prefer work and achievements over incidental short family anecdotes.
 return int(bool(re.search(r'\b(?:found(?:ed|er)|cofound\w*|establish\w*|invent\w*|discover\w*|research\w*|award\w*|prize|laureate|scientific|published|elected|founded|założy\w*|założyciel\w*|odkry\w*|bada\w*|nobla|nagrod\w*|wynal\w*|wybran\w*|zasnu\w*|засну\w*|основа\w*|винайш\w*|изобр\w*|відкри\w*|откры\w*|дослідж\w*|исслед\w*|нагород\w*|премі\w*|преми\w*|обран\w*)',text,re.I)))

def retain_named_model_asides(text):
 def retain(match):
  value=match.group(1)
  if len(value.split())<=4 and any(c.isupper() for c in value) and any(c.isdigit() for c in value) and any(c.isalpha() for c in value):return ' '+value+' '
  return match.group(0)
 return re.sub(r'\(([^()]*)\)',retain,text)

def process_definition(text):
 parts=re.split(r'\s[—–]\s|\b(?:is|are|jest|są|це|это|є)\b',text or '',maxsplit=1,flags=re.I)
 return len(parts)>1 and bool(re.search(r'manufactur|making|made from|made by|process of|wytwarz|produk|виготов|виробниц|изготов|производ',parts[1],re.I))

def process_scene_supported(text):
 return scene_actions(text)!={'production'} or process_definition(text)

def negated_process_statement(text):
 # An absent operation cannot be illustrated by a photograph of that
 # operation taking place. Skip standalone statements of absence.
 absence=(r'^\s*(?:no\s+|there (?:is|are) (?:usually |typically )?no\s+|'
          r'жод(?:ен|на|не|ні)\s+|ни один\s+|żaden\s+|żadna\s+)')
 return bool(re.match(absence,text,re.I) and visual_actions(text)-{'production'})

def foreign_name_catalogue(text,lang,topic):
 if lang not in {'ru','uk'} or re.search(r'list|catalog|список|перелік|каталог',topic,re.I):return False
 return len(re.findall(r'[A-Za-z]{2,}',text))>=3 and len(re.findall(r'[,;]',text))>=3

DEPENDENT_RELATIVE = {
  'en':r'\b(?:by|through|in|from|under|for|to|with|of) which\b',
  'pl':r'\b(?:w|przez|dzięki|za pomocą) któr\w*',
  'ru':r'\b(?:в|при|с помощью|посредством) котор\w*',
  'uk':r'\b(?:в|у|за допомогою|під час|через) як\w*',
 }

def truncated_dependent_clause(text,source,lang):
 if not re.search(DEPENDENT_RELATIVE.get(lang,r'(?!)'),text,re.I):return False
 def canonical(value):
  return re.sub(r'[^\w]+','',value.casefold())
 prefix=canonical(text)
 original=canonical(source)
 return prefix!=original and original.startswith(prefix)

def complete_clause_variants(text,lang):
 variants=[text]
 separators={
  'en':r',\s+(?:which|while|sometimes|such as|for example)\b|:',
  'pl':r',\s+(?:który|która|które|którzy)\b|\s+za\s+(?:badani\w*|odkry\w*|prac\w*)|:',
  'ru':r',\s+(?:который|которая|которое|которые)\b|\s+за\s+(?:исследован\w*|открыти\w*|работ\w*)|:',
  'uk':r',\s+(?:який|яка|яке|які)\b|\s+за\s+(?:дослідженн\w*|відкритт\w*|прац\w*)|:',
 }
 verbs={
  'en':r'\b(?:is|are|was|were|has|have|had|can|may|involves|consists|received|won|founded|discovered)\b',
  'pl':r'\b(?:jest|są|był|była|byli|były|został|została|otrzymał|otrzymała|otrzymali|odkrył|odkryła)\b',
  'ru':r'\b(?:является|имеет|составляет|насчитывает|получил|получила|получили|открыл|открыла|основал|основала|был|была|были)\b',
  'uk':r'\b(?:є|має|становить|налічує|отримав|отримала|отримали|відкрив|відкрила|заснував|заснувала|був|була|були)\b',
 }
 # A trailing aside about occasional difficulty can be left out while
 # retaining the complete operation, its object and the original source span.
 if lang=='en' and re.search(r'\b(?:involves|includes)\b',text,re.I):
  access_aside=re.search(r'\s+that (?:is|are) (?:sometimes|occasionally) (?:difficult|hard) to (?:reach|access|handle)\.$',text,re.I)
  if access_aside:
   prefix=text[:access_aside.start()]
   if not re.search(r'\b(?:only|unless|except|must|no|not|never)\b',prefix,re.I):variants.append(prefix+'.')
 for match in re.finditer(separators.get(lang,r'(?!)'),text,re.I):
  prefix=text[:match.start()].strip().rstrip(',;: .')
  if len(prefix.split())<6 or not re.search(verbs.get(lang,r'(?!)'),prefix,re.I):continue
  if re.match(r'^(?:while|although|because|when|if|after|before|whereas|gdy|kiedy|chociaż|ponieważ|jeśli|aby|когда|хотя|поскольку|если|чтобы|коли|хоча|оскільки|якщо|щоб)\b',prefix,re.I):continue
  if re.search(r'following|следующ|наступн|następując',prefix,re.I):continue
  if prefix.count('(')!=prefix.count(')'):continue
  # A copula in the main clause does not complete a following relative clause.
  # Keep the original when a cut might leave its subject without a predicate.
  if truncated_dependent_clause(prefix,text,lang):continue
  variants.append(prefix+'.')
 return list(dict.fromkeys(variants))[:4]

def shorter_occupation_intro(text):
 # OOH leads sometimes end with examples of ordinary workplaces.
 # Keep the occupation and its duties when eliding that example list.
 setting=r'(?:homes|businesses|factories|offices|workshops|stores|schools|hospitals)'
 places=re.search(r'\s+in '+setting+r', '+setting+r',? and '+setting+r'\.$',text,re.I)
 if not places:return text
 clause=text[:places.start()]
 return clause+'.' if not re.search(r'\b(?:only|must|never|not|no|except|unless)\b',clause,re.I) else text

def formation_request(sources,topic):
 return bool(sources and (compact_object(sources[0].get('entity_profile',{})) or black_hole_subject(sources[0].get('entity_profile',{}))) and
   re.search(r'\b(?:how .*\b(?:form\w*|born)|jak .*\b(?:powst\w*|rodz\w*)|(?:как|як)\s+(?:образ\w*|форм\w*|возник\w*|виник\w*|утвор\w*|народжу\w*))\b',topic,re.I))

def formation_explanation(text):
 causal=r'\b(?:collaps\w*|supernov\w*|колапс\w*|коллапс\w*|наднов\w*|сверхнов\w*|zapad\w*|supernow\w*)\b'
 result=r'\b(?:born|leaving behind|formed|виника\w*|возника\w*|залишаючи|оставляя|форму\w*|утвор\w*|образу\w*|powst\w*)\b'
 unrelated=r'\b(?:prevents?|pressure support|theor\w*|thought|припущен\w*|запобіг\w*|предотвращ\w*)\b'
 return bool(re.search(causal,text,re.I) and re.search(result,text,re.I) and not re.search(unrelated,text,re.I))

def formation_off_topic(text):
 return bool(re.search(r'\b(?:mergers?|kilonov\w*|gravitational waves|кілонов\w*|злиття|слияние|zderzeni\w*|annihilat\w*|анігілю\w*|аннигил\w*)\b',text,re.I))

def collapse_mechanism(text):
 return bool(re.search(r'\b(?:nuclear fuel|internal pressure|ядерн\w* палив\w*|термоядер\w* палив\w*|внутрішн\w* тиск\w*|ядерн\w* топлив\w*|внутренн\w* давлен\w*|paliw\w* jądrow\w*|ciśnieni\w* wewnętrzn\w*)\b',text,re.I))

def black_hole_formation_fact(text):
 if re.search(r'\b(?:by then|до того часу|к тому времени|вперше|впервые|primordial|первинн\w*|первичн\w*|початкові моменти|initial moments|quantum|квант\w*|mistakenly believed|помилково вважав|ошибочно полагал|gravitational lensing|гравітаційн\w* лінзуван\w*|гравитацион\w* линзирован\w*|[12]\d{3}\s+(?:році|году))\b|[≤≥=√]',text,re.I):return False
 return collapse_mechanism(text) or formation_explanation(text) or bool(re.search(
  r'\b(?:accretion disc|accretion disk|акрецій\w* диск\w*|аккрецион\w* диск\w*)\b',text,re.I))

def causal_question_body(topic):
 match=re.match(r'^\s*(?:why|dlaczego|czemu|почему|отчего|чому)\s+(.+?)\s*[?!.]*\s*$',topic,re.I)
 return match[1] if match else ''

def causal_question_query(topic):
 body=causal_question_body(topic)
 # Remove existential question framing while retaining the whole subject,
 # including negation, dates, places and other modifiers.
 return re.sub(r'^(?:are there|is there|there (?:are|is)|(?:существуют|існують|istnieją|występują))\s+','',body,flags=re.I)

def has_causal_evidence(text,required,lang):
 markers=r'\b(?:caused by|causes?|causing|because|due to|result(?:s|ing)? from|aris(?:e|es|ing) from|przyczyn\w*|w wyniku|wskutek|spowodowan\w*|wywołan\w*|через|внаслідок|спричинен\w*|зумовлен\w*|вследствие|из-за|потому что|обусловлен\w*|вызыва\w*)\b'
 return any(required<=grounding_terms(sentence,lang) and re.search(markers,sentence,re.I)
            and not context_dependent_sentence(sentence)
            for sentence in sentences(text))

def stellar_travel_question(topic):
 # Match the travel relation and its destination together. Keep additional
 # constraints (a named star, propulsion method, date, etc.) in normal search.
 body=causal_question_body(topic).casefold().replace('ё','е').replace('’',"'")
 patterns=(
  r"(?:(?:will|can|could|can't|couldn't|won't)\s+)?(?:(?:we|humans|people|humanity)\s+)?(?:(?:will|can|could|cannot|can't|couldn't|won't|never|not)\s+)*(?:fly|travel|go|get)\s+to\s+(?:the\s+)?(?:(?:nearby|nearest|neighboring|neighbouring|other)\s+)?stars",
  r'(?:(?:ми|мы)\s+)?(?:(?:ніколи|никогда|не|можемо|можем|зможемо|сможем)\s+)*(?:[дп]олет\w*|лет\w*|[дп]оліт\w*|літ\w*|дістатися|добратися)\s+(?:до|к)\s+(?:(?:найближч|ближайш|соседн|сусідн|друг|інш)\w*\s+)?(?:звезд|зір|зор)\w*',
  r'(?:(?:nigdy|nie|możemy)\s+)*(?:dolec\w*|polec\w*|lecieć|dotrzeć)\s+do\s+(?:(?:najbliższ|sąsiedn|inn)\w*\s+)?gwiazd',
 )
 return any(re.fullmatch(pattern,body) for pattern in patterns)

def stellar_travel_evidence(text):
 distance=r'\b(?:light[ -]years?|світлов\w*|светов\w*|lat świetlnych|lata świetlne)\b'
 obstacle=r'\b(?:speed of light|швидк\w* світла|скорост\w* света|prędkoś\w* światła|propulsion technolog\w*|(?:рушійн\w*|силов\w*|двигательн\w*) технолог\w*|technologi\w* napęd\w*|(?:speed|швидк\w*|скорост\w*|prędkoś\w*)\b.{0,175}\b(?:current spacecraft|сучасн\w* космічн\w* апарат\w*|современн\w* космическ\w* аппарат\w*|współczesn\w* statk\w* kosmiczn\w*))\b'
 return {name for name,pattern in (('distance',distance),('obstacle',obstacle)) if re.search(pattern,text,re.I)}

def stellar_travel_support(text):
 # Keep additional complete engineering facts available when a measured
 # alternate narration needs a longer or shorter set of source sentences.
 hazards=r'\b(?:interstellar dust|міжзорян\w* пил\w*|межзвездн\w* пыл\w*|pył\w* międzygwiezdn\w*)\b'
 impact=r'\b(?:collision\w*|damage\w*|зіткнен\w*|шкод\w*|столкновен\w*|поврежден\w*|zderze\w*|uszkodz\w*)\b'
 return bool(re.search(hazards,text,re.I) and re.search(impact,text,re.I))

STELLAR_DISTANCE_TARGETS={
 'Proxima Centauri':r'proxim\w*\s+centaur\w*|проксим\w*\s+центавр\w*',
 'Alpha Centauri':r'alpha\s+centaur\w*|альфа\s+центавр\w*|alfa\s+centaur\w*',
 "Barnard's Star":r'barnard.s star|(?:звезд\w*|зір\w*)\s+барнард\w*|gwiazd\w*\s+barnard\w*',
}

def stellar_travel_scene(slot,source):
 span=source.get('translated_spans',{}).get(str(slot['source_position']),{}).get('source_span',slot['source_sentence'])
 names=[name for name,pattern in STELLAR_DISTANCE_TARGETS.items() if re.search(pattern,span,re.I)]
 if names:return {'kind':'star observation','names':names}
 if re.search(r'\b(?:voyager|вояджер)\W*([12])\b',span,re.I):
  return {'kind':'spacecraft','names':['Voyager '+number for number in re.findall(r'\b(?:voyager|вояджер)\W*([12])\b',span,re.I)]}
 if 'distance' not in stellar_travel_evidence(slot['text']):
  return {'kind':'spacecraft context','names':[]}
 return {'kind':'star field','names':[]}

def stellar_scene_photo(photo,scene):
 if photo['provider']!='commons':return False
 title=photo.get('depiction','')
 details=photo.get('alt','').removeprefix(title).strip()
 metadata=' '.join((title,details,' '.join(semantic_categories(photo))))
 if re.search(r'\b(?:replica|artist.s|impression|illustration|diagram|simulation|annotated|scale model|engineering model|concept art|rendering|logo|chart|plot)\b',title+' '+sentences(details)[0],re.I):return False
 if scene['kind'] in {'star field','star observation'}:
  if scene['names']:
   def depicts(pattern):
    return re.search(pattern,title,re.I) or any(
     re.search(r'\b(?:shows?|depicts?|pictured|photograph of|image of|can be seen)\b[^.!?]{0,180}'+pattern,sentence,re.I)
     for sentence in sentences(details))
   if not any(depicts(STELLAR_DISTANCE_TARGETS[name]) for name in scene['names']):return False
  if re.search(r'asteroid streak|asteroid trail|(?:object name|object description):[^.]{0,80}(?:asteroid|comet)|\bcomet\b',title+' '+details,re.I):return False
  # A wide survey image can contain the named star even if it is only a point.
  credited=photo.get('creator','')+' '+details
  return bool(re.search(r'\b(?:NASA|ESA|Hubble|ESO|STScI|Digitized Sky Survey|NOIRLab|Pan-STARRS|observatory)\b',credited,re.I)
              and re.search(r'\b(?:telescope|sky survey|field of view|wide.field|imaged|observation|astrophotograph\w*)\b',metadata,re.I))
 if scene['names'] and not any(re.search(r'\b'+re.escape(name).replace(r'\ ',r'[ -]')+r'\b',metadata,re.I) for name in scene['names']):return False
 if scene['kind']=='spacecraft context' and re.search(r'\b(?:telescope|observator\w*|enclosure box|illustrations?)\b',title,re.I):return False
 return bool(re.search(r'\b(?:spacecraft|space probe|spacecraft bus)\b',metadata,re.I)
             and re.search(r'\b(?:clean room|cleanroom|prelaunch|pre.launch|assembly|integration|technicians?|testing|processing)\b',metadata,re.I))

def stellar_travel_queries(slots):
 queries=[]
 for slot in slots:
  scene=slot.get('stellar_scene',{})
  names=scene.get('names',[])
  if scene.get('kind')=='star observation':queries.extend(query for name in names for query in (name,name+' telescope'))
  elif scene.get('kind')=='star field':queries.extend(('stellar field Digitized Sky Survey','star field Hubble Milky Way'))
  elif scene.get('kind')=='spacecraft':
   queries.extend(query for name in names for query in (name+' spacecraft',name+' assembly',name.split()[0]+' spacecraft testing'))
  elif scene.get('kind')=='spacecraft context':queries.extend(('space probe spacecraft clean room','spacecraft prelaunch processing','spacecraft assembly'))
 return list(dict.fromkeys(queries))

def source_slots(sources,topic,count,lang='en',duration_s=None,excluded_narrations=(),max_beats=100):
  from schematics import apply_pronunciation,cited_pronunciation,concise_workflow_variants,diagram_views,explicit_hosting_subject,relation,workflow_profile
  target_ms=(duration_s if duration_s is not None else count*5)*1000
  formation=formation_request(sources,topic)
  black_hole_formation=formation and black_hole_subject(sources[0].get('entity_profile',{}))
  stellar_travel=bool(sources and sources[0].get('stellar_travel_question'))
  causal_scope=set(sources[0].get('causal_question_terms',())) if sources else set()
  object_terms=grounding_terms(sources[0]['title'] if formation else topic,lang)
  scope=identifier_scope(sources,topic,lang)
  translated_focus=(scope-{'company'}) if sources and sources[0].get('translation_model') else set()
  process_intent=manufacturing_intent(topic)
  distinct_diagrams=bool(sources and sources[0].get('schematic_plan'))
  duties_only=bool(sources and sources[0].get('occupational_duties_only'))
  landmark=bool(sources and named_landmark(sources[0].get('entity_profile',{})))
  focus=set() if process_intent else narrative_focus(sources,topic,lang)
  bottle_words=grounding_terms('bottle bottles бутылка пляшка пляшки butelka butelki',lang)
  container_words=grounding_terms('container containers packaging jar pojemnik pojemniki opakowanie тара контейнер контейнери',lang)
  human=bool(sources and sources[0].get('entity_profile',{}).get('kind')=='human')
  rows=[];source_positions={};source_spans={}
  definition_index=next((i for i,source in enumerate(sources) if source.get('source_type')=='structured definition'),None)
  definition=sources[definition_index]['text'] if definition_index is not None else None
  if human and definition:
   original_definition=definition;definition=omit_parenthetical_asides(retain_named_model_asides(definition))
   source_positions[(definition_index,definition)]=0;source_spans[(definition_index,definition)]=original_definition
  vernacular=lang in {'ru','uk'} and bool(sources) and bool(re.search(r'\b(?:insects?|animals?|plants?|birds?|mammals?|fish)\b',sources[0].get('entity_profile',{}).get('visual_description',''),re.I))
  if vernacular and definition and re.search(r'\b[A-Z][a-z]{2,}\b',definition):
   safe_lead=next((sentence for paragraph in sources[0]['text'].splitlines()[:5] for sentence in sentences(paragraph) if sentence.endswith(('.', '!', '?')) and 5<=len(sentence.split())<=60 and not re.search(r'[A-Za-z]{3,}',sentence) and not context_dependent_sentence(sentence)),None)
   if safe_lead:
    definition_index=0;definition=safe_lead
    source_positions[(0,safe_lead)]=sources[0]['text'].find(safe_lead);source_spans[(0,safe_lead)]=safe_lead

  if not definition and source_overview_mode(sources) and not stellar_travel:
   paragraph=next((p for p in sources[0]['text'].splitlines() if p.strip()),'')
   original=sentences(paragraph)[0] if paragraph else ''
   lead=original if sources[0].get('translation_model') else re.sub(r'\s+([,.;:!?])',r'\1',omit_parenthetical_asides(original)).strip()
   if lang=='en' and sources[0].get('short_occupation_intro'):lead=shorter_occupation_intro(lead)
   if process_intent and sources[0].get('strict_translated_scope'):
    proof=sources[0].get('translated_spans',{}).get(str(sources[0]['text'].find(original)),{})
    physical=visual_actions(proof.get('source_span',''))-{'production'}
    if physical and not physical<=visual_actions(lead):lead=''
   if lead.endswith(('.', '!', '?')) and 5<=len(lead.split())<=90 and len(lead)<=650 and not re.search(r'\^|(?<=\w)_(?=\w)|[⋅×➤]',lead) and not incidental_place_event(lead,topic,sources[0].get('entity_profile',{})) and not incidental_manufacturing_history(lead,topic):
    definition_index=0;definition=lead
    source_positions[(0,lead)]=sources[0]['text'].find(original);source_spans[(0,lead)]=original
  if definition:
   original_definition=source_spans.get((definition_index,definition),definition)
   definition_source=sources[definition_index]
   definition_proof=definition_source.get('translated_spans',{}).get(str(source_positions.get((definition_index,definition),0)),{})
   if distinct_diagrams and relation(definition)=='business process':
    alternatives=concise_workflow_variants(definition,definition_proof.get('source_span',original_definition),sources[0]['entity_profile'])
    if alternatives:
     position=source_positions.get((definition_index,definition),0)
     definition=alternatives[0]
     source_positions[(definition_index,definition)]=position;source_spans[(definition_index,definition)]=original_definition
   if (process_intent and not all(process_scene_supported(unit) and not negated_process_statement(unit) for unit in sentences(definition))
       or (distinct_diagrams and not diagram_views(sources[0]['entity_profile'],definition,definition_proof.get('source_span',original_definition),lang))
       or incidental_material_behavior(definition,topic) or (duties_only and occupational_requirements(definition))
       or any(excluded in original_definition for excluded in sources[definition_index].get('excluded_visual_sentences',[]))):
    definition_index=None;definition=None
  if definition:
   rows.append((40,definition_index,definition,definition.split()))
   source_positions.setdefault((definition_index,definition),0);source_spans.setdefault((definition_index,definition),definition)
  for si,src in enumerate(sources):
   if (definition or landmark) and si!=0:continue
   title_text=src['text'].splitlines()[0] if src.get('translation_model') else src['title']
   title_terms=grounding_terms(title_text,lang)
   paragraphs=src['text'].splitlines()
   profile=src.get('entity_profile',{})
   workflow=bool(src.get('revision_id') and workflow_profile(profile))
   for paragraph_index,paragraph in enumerate(paragraphs):
    if definition and paragraph_index>31 and not formation:continue
    if human and (si>0 or paragraph_index>31):continue
    if human and not re.search(r'critic|scandal|controvers|corrupt|критик|скандал|корупц|коррупц|kryty|afer',topic,re.I) and re.search(r'critic|scandal|controvers|corrupt|критик|скандал|корупц|коррупц|kryty|afer',paragraph,re.I):continue
    if definition and process_intent and not re.search(r'histor|ancient|истори|істор|dziej|handmade|manual|traditional|ручн|ręczn|традиц',topic,re.I) and re.search(r'ancient|centur|etymolog|invention|invented|traditional|originally|истори|древн|стародав|wynalezion|starożytn',paragraph,re.I):continue
    paragraph_start=src['text'].find(paragraph)
    units=sentences(paragraph)
    if definition and not src.get('translation_model') and len(units)>1 and (process_signal(paragraph,lang)>=2 or any(context_dependent_sentence(unit) for unit in units[1:])):units=units+[paragraph]
    variants=[(paragraph,paragraph)] if src.get('translation_model') else [(original,variant) for original in units for variant in complete_clause_variants(original,lang)]
    if workflow:
     proof=src.get('translated_spans',{}).get(str(paragraph_start),{})
     variants.extend((paragraph,variant) for variant in concise_workflow_variants(paragraph,proof.get('source_span',paragraph),profile))
    for original_sentence,sentence in variants:
     connected_block=original_sentence==paragraph and len(sentences(paragraph))>1
     source_position=paragraph_start+paragraph.find(original_sentence)
     if foreign_name_catalogue(sentence,lang,topic):continue
     if any(excluded in original_sentence for excluded in src.get('excluded_visual_sentences',[])):continue
     if duties_only and occupational_requirements(sentence):continue
     if incidental_place_event(sentence,topic,sources[0].get('entity_profile',{})) or incidental_manufacturing_history(sentence,topic) or incidental_material_behavior(sentence,topic):continue
     if process_intent and any(negated_process_statement(unit) for unit in sentences(sentence)):continue
     if human:sentence=retain_named_model_asides(sentence)
     if human or definition:sentence=omit_parenthetical_asides(sentence)
     proof=src.get('translated_spans',{}).get(str(source_position),{})
     if stellar_travel and lang=='uk' and re.search(r'\bpropulsion technolog',proof.get('source_span',''),re.I):
      sentence=sentence.replace('силових технологій','рушійних технологій')
     diagram=diagram_views(sources[0]['entity_profile'],sentence,proof.get('source_span',original_sentence),lang) if distinct_diagrams else []
     if distinct_diagrams and not diagram:continue
     hosting=False
     if workflow and paragraph_index and relation(sentence)=='hosting':
      hosting=bool(diagram_views(profile,sentence,proof.get('source_span',original_sentence),lang))
      if hosting:sentence=explicit_hosting_subject(sentence,paragraphs[paragraph_index-1],profile,lang)
     sentence=re.sub(r'\[[^\]]{1,240}\]','',sentence).strip();sentence=re.sub(r'\s+([,.;:!?])',r'\1',sentence);words=sentence.split()
     scope_hits=scope&identifier_scope_terms(sentence,lang) if scope else set()
     # Consecutive process facts can refer to the material through the
     # pinned article's original wording. Keep the original scope check
     # on the completed script, and require agreement on the physical step.
     evidence=src.get('translated_spans',{}).get(str(source_position),{}) if process_intent and src.get('strict_translated_scope') else {}
     step=scene_actions(sentence)-{'production'} if evidence else set()
     scoped_process_step=bool(step and step<=visual_actions(evidence['source_span']))
     if translated_focus and not translated_focus&scope_hits and not scoped_process_step and not hosting and not diagram:continue
     if vernacular and re.search(r'[A-Za-z]{3,}',sentence):continue
     first=re.search(r'[^\W_]',sentence,re.UNICODE)
     identifier=(src.get('scoped_identifier') if src.get('translation_model') else '') or (profile.get('native_name','') if hosting else '')
     named_lead=bool(identifier and re.match(re.escape(identifier)+r'\b',sentence,re.I))
     if not first or not (first.group().isupper() or first.group().isdigit() or named_lead):continue
     context_text=sentences(sentence)[0] if connected_block else sentence
     if context_dependent_sentence(context_text):continue
     if not sentence.endswith(('.', '!', '?')) or not (5 if process_intent or formation or stellar_travel else 8)<=len(words)<=(90 if definition and process_intent else 60 if definition else 24 if process_intent else 36):continue
     if stellar_travel and (
         not (stellar_travel_evidence(sentence) or stellar_travel_support(sentence))
         or re.search(r'[⁇�]|\b(?:hypothetical|гіпотетич\w*|гипотетич\w*|hipotetycz\w*)\b',sentence,re.I)):continue
     mechanism=black_hole_formation and collapse_mechanism(sentence)
     if black_hole_formation:
      if not black_hole_formation_fact(sentence):continue
     elif formation and not re.search(r'\b(?:collaps\w*|supernov\w*|newly formed|dens\w*|radius|rotat\w*|колапс\w*|коллапс\w*|наднов\w*|сверхнов\w*|народж\w*|густин\w*|плотност\w*|радіус\w*|радиус\w*|supernow\w*|zapad\w*|gęstoś\w*)\b',sentence,re.I):continue
     if formation and (formation_off_topic(sentence) or re.search(r'\b(?:вони|they)\b|[ρ=]',sentence,re.I)):continue
     if formation and '☉' in sentence:
      if not re.search(r'\d+\s*[-–]\s*\d+\s*M\s*_?☉',sentence):continue
      unit={'en':'solar masses','pl':'mas Słońca','ru':'масс Солнца','uk':'мас Сонця'}[lang]
      sentence=re.sub(r'(?<=\d)\s*M\s*_?☉',' '+unit,sentence);words=sentence.split()
     if re.search(r'\^|(?<=\w)_(?=\w)|[⋅×➤]',sentence):continue
     if re.search(r'[:;]\s*[\"”\u0027]?[.!?]$',sentence):continue
     if sentence.count('(')!=sentence.count(')') or re.search(r'\bIPA\s*:|U\+[0-9A-F]{4}|Unicode',sentence):continue
     if re.match(r'^(?:examples? include|another example|for example|such)\b',sentence,re.I):continue
     history_requested=bool(re.search(r'histor|ancient|истори|істор|dziej',topic,re.I))
     research_requested=bool(re.search(r'research|scientist|computer|дослід|дослiд|исслед|комп.ютер|учен|nauk|badani',topic,re.I))
     if not research_requested and re.search(r'humanity|supercomputer|людству|суперкомп|систематично спостерігати|systematically observ',sentence,re.I):continue
     if process_intent and not history_requested and re.search(r'\b(?:invention|invented|ancient|century|centuries|were|was)\b|древн|стародав|wynalezion|starożytn',sentence,re.I):continue
     sentence_terms=grounding_terms(sentence,lang);combined=sentence_terms|title_terms
     topic_hits=len(combined&object_terms);needed=min(2,len(object_terms))
     if object_terms&bottle_words and combined&container_words:topic_hits=max(topic_hits,min(2,len(object_terms)))
     if focus and not human and not (mechanism or stellar_travel or diagram or sentence_terms&focus or src.get('strict_translated_scope') and scope_hits):continue
     direct_topic=(human or bool(definition)) and si==0 and paragraph_index<5 or bool(sentence_terms&object_terms);process_overlap=process_signal(sentence,lang) if process_intent else 0
     if definition and si==0:topic_hits=max(topic_hits,needed)
     if needed and topic_hits<needed and not (scoped_process_step or stellar_travel):continue
     if not process_intent and not diagram and not mechanism and not stellar_travel and object_terms and (not direct_topic or (lang=='en' and not definition and not grounding_terms(' '.join(words[:6]),lang)&object_terms)):continue
     if lang=='en' and not human and not definition and not process_intent and not stellar_travel and unsupported_qualifier(sentence,topic,sources):continue
     if process_intent and not definition and not scoped_process_step and (not process_overlap or not direct_topic or not visual_actions(sentence)):continue
     if process_intent and not (visual_actions(sentence)-{'production'}) and not (si==0 and source_position<4 and process_definition(sentence)):continue
     score=((5 if process_intent else 30)/(1+paragraph_index) if definition else 0)+(8*process_overlap if definition and process_intent else 0)+topic_hits*4+len(sentence_terms&object_terms)*3+process_overlap*2+min(len(words),15)/15-.25*max(0,len(words)-15)+(3 if paragraph_index<2 and not process_intent else 0)+(4 if si==0 and not process_intent else 0)+(8 if si==0 and paragraph_index==0 and not process_intent else 0)
     score+=12*len(scope_hits)
     if causal_scope and has_causal_evidence(sentence,causal_scope,lang):score+=30
     if human:
      profile_terms=r'profile|account|username|logo|обліков\w* запис|уч[её]тн\w* запис|профил|профіл|логотип|profil\w*|konto'
      if not biography_signal(sentence) and re.search(profile_terms,sentence,re.I) and not re.search(profile_terms,topic,re.I):continue
      score+=12*biography_signal(sentence)
     rows.append((score,si,sentence,words));source_positions.setdefault((si,sentence),source_position);source_spans.setdefault((si,sentence),original_sentence)
  rows.sort(key=lambda x:(-x[0],x[1],abs(len(x[3])-13)))
  if definition:
   candidate=next((row for row in rows if row[1]==0 and source_positions[(row[1],row[2])]<4 and re.search(r'—|\b(?:is|are|jest|są|є|это)\b',row[2],re.I) and natural_duration_ms(row[2],lang)<=target_ms*.8),None)
   if process_intent and not (candidate and process_definition(candidate[2])):
    procedural=[row for row in rows if row[1]==0 and process_signal(row[2],lang)>=2 and grounding_terms(row[2],lang)&grounding_terms(sources[0]['title'],lang) and natural_duration_ms(row[2],lang)<=target_ms]
    if procedural:candidate=min(procedural,key=lambda row:(source_positions[(0,row[2])],-len(row[2])))
   if candidate and (definition_index!=0 or candidate[2]!=definition):
    rows=[row for row in rows if not (row[1]==definition_index and row[2]==definition)]
    definition_index=0;definition=candidate[2]
  if formation:
   explanations=[row for row in rows if formation_explanation(row[2]) and natural_duration_ms(row[2],lang)<=target_ms*.62]
   explanation=min(explanations,key=lambda row:source_positions[(row[1],row[2])],default=None)
   if explanation:
    definition_index=explanation[1];definition=explanation[2]
  all_rows=list(rows)
  opening=min((row for row in rows if row[1]==0 and source_positions[(row[1],row[2])]<len('\n'.join(sources[0]['text'].splitlines()[:2])) and measured_sentence_ms(row[2],lang)<=target_ms*.6),key=lambda row:source_positions[(row[1],row[2])],default=None) if not process_intent else None
  if definition:opening=next(row for row in rows if row[1]==definition_index and row[2]==definition)
  chosen=[];seen=set();used=set();source_counts={};action_counts={}
  while rows and len(chosen)<count:
   best_i=max(range(len(rows)),key=lambda i:rows[i][0]+.3*len(set(topic_terms(rows[i][2],lang))-used)+2/(1+source_counts.get(rows[i][1],0))-(8 if process_intent else 0)*sum(action_counts.get(action,0) for action in visual_actions(rows[i][2]) if action!='production'))
   score,si,sentence,words=rows.pop(best_i);norm=re.sub(r'\W+','',sentence.lower())
   if norm in seen:continue
   seen.add(norm);chosen.append({'text':sentence,'language':lang,'process_intent':process_intent,'source_index':si,'source_sentence':sentence,'score':score})
   used.update(topic_terms(sentence,lang));source_counts[si]=source_counts.get(si,0)+1
   for action in visual_actions(sentence):action_counts[action]=action_counts.get(action,0)+1
  if len(chosen)!=count:return []
  if opening is not None and not any(slot['text']==opening[2] for slot in chosen):
   chosen[-1]={'text':opening[2],'language':lang,'process_intent':process_intent,'source_index':opening[1],'source_sentence':opening[2],'score':opening[0]}
  def ordered(slots):
   for slot in slots:
    key=(slot['source_index'],slot['text']);slot['source_position']=source_positions[key];slot['source_sentence']=source_spans[key]
    slot['process_intent']=process_intent
    if distinct_diagrams and (pronunciation:=cited_pronunciation(sources[0],lang)):
     slot['spoken_text']=apply_pronunciation(slot['text'],pronunciation)
   if process_intent and not definition and not re.search(r'histor|ancient|истори|істор|dziej',topic,re.I):
    stage_order={'heat':0,'shape':1,'fire':2,'cool':3,'decorate':4,'inspect':5}
    return sorted(slots,key=lambda x:(max((stage_order[action] for action in visual_actions(x['text']) if action in stage_order),default=0),x['source_index'],x['source_position']))
   return sorted(slots,key=lambda x:(0 if definition and x['source_index']==definition_index else 1,x['source_index'],x['source_position']))
  def new_narration(slots):
   expanded=expand_source_blocks(ordered(slots),max_beats)
   if not expanded:return False
   if process_intent:expanded=order_process_slots(expanded)
   if black_hole_formation and (not script_covers_identifier_scope(sources,topic,lang,expanded) or (
       target_ms>=30000 and not any(collapse_mechanism(slot['text']) for slot in expanded))):return False
   return narration_digest(lang,expanded) not in excluded_narrations and (
    not (stellar_travel or causal_scope) or script_covers_identifier_scope(sources,topic,lang,expanded))
  timed_overview=bool(definition or stellar_travel or causal_scope or source_overview_mode(sources))
  # A single remaining fact is still useful to the research layer.
  # The independent pre-synthesis duration gate applies even in this case.
  if timed_overview and len(all_rows)==count==1 and not (scope or definition or stellar_travel or causal_scope or excluded_narrations):
   return ordered(chosen) if natural_duration_ms(chosen[0]['text'],lang)<=target_ms else []
  if timed_overview or scope or sum(measured_sentence_ms(slot['text'],lang) for slot in chosen)>target_ms-100:
   chosen=fit_narration(all_rows,count,lang,process_intent,target_ms,required_sentence=opening[2] if opening and not stellar_travel else None,natural=timed_overview,scope=scope if len(scope)<=4 else (),accept=new_narration if excluded_narrations or stellar_travel or causal_scope or black_hole_formation else None,distinct_diagrams=distinct_diagrams)
  return ordered(chosen)
def source_cache_key(topic,lang):
 version='v16' if re.match(r'^\s*(?:как|як)\s',topic,re.I) else 'v15' if lang=='en' and manufacturing_intent(topic) else 'v14'
 return 'wikipedia-'+version+'|'+lang+'|'+topic

MANUFACTURING_BRIEF=re.compile(r'^(?:(?:работа\s+на|робота\s+на|работа\s+в|робота\s+у)\s+)?(?:производств\w*|виробництв\w*|изготовлен\w*|виготовлен\w*)\s+(.+)$',re.I)
MANUFACTURING_EN=r'\b(?:manufactur\w*|produc\w*|fabricat\w*|build\w*|built|construct\w*|assembl\w*|mak(?:e|es|ing))\b'

def translated_search_query(topic,lang,translate):
 # Translate the object and qualifiers separately when the brief explicitly
 # names a manufacturing process. Whole-phrase translation can turn a
 # manufacturing industry into an unrelated activity sharing the same object.
 match=MANUFACTURING_BRIEF.fullmatch(topic.strip())
 if match:
  subject=translate(match[1],lang)
  if subject:return 'manufacturing '+subject
 query=translate(topic,lang)
 if re.search(r'\b(?:производств|виробництв|изготовлен|виготовлен)\w*\b',topic,re.I):
  query=re.sub(r'\bindustry\b','manufacturing',query,flags=re.I)
  if not re.search(MANUFACTURING_EN,query,re.I):return ''
 return query

def business_audience_query(query):
 # Retain the audience as a category and the whole subject as search terms.
 match=re.fullmatch(r'(.+?)\s+for (?:your|a|the) (?:business|company|firm)\s*[.!?]?',query.strip(),re.I)
 return 'business '+match[1].strip() if match else query

def indexed_english_articles(query):
 def retrieve():
  params=urllib.parse.urlencode({'q':'site:en.wikipedia.org '+query,'format':'json','language':'en'})
  results=http_json('http://searxng:8080/search?'+params,timeout=12).get('results',[])
  titles={}
  for row in results:
   url=urllib.parse.urlsplit(row.get('url',''))
   if url.scheme!='https' or url.netloc!='en.wikipedia.org' or not url.path.startswith('/wiki/') or url.fragment:continue
   title=urllib.parse.unquote(url.path[6:]).replace('_',' ')
   if not title or ':' in title or '/' in title or title.lower().startswith(('list of ','index of ')):continue
   titles.setdefault(title,{'title':title,'url':'https://en.wikipedia.org/wiki/'+urllib.parse.quote(title.replace(' ','_'))})
   if len(titles)>=6:break
  return list(titles.values())
 try:return cache_fetch('indexed-english-articles-v1|'+query,retrieve)
 except urllib.error.HTTPError as error:
  if error.code==429:raise ValueError('Secondary research search was rate-limited (HTTP 429)') from error
  return []
 except (OSError,ValueError):return []

def article_supports_query(article,query,lang='en'):
 def terms(text):
  if lang=='en':
   text=''.join(char for char in unicodedata.normalize('NFKD',text) if not unicodedata.combining(char))
  return grounding_terms(text,lang)
 required=terms(query)
 if not required:return False
 title=article['title']
 # Model making and simulations describe a different subject from the
 # corresponding real-world activity unless that qualifier was requested.
 qualifiers=r'\b(?:scale models?|toys?|miniatures?|simulat\w*|miniatur\w*|zabawk\w*|симуляц\w*|мініатюр\w*|миниатюр\w*|іграш\w*|игруш\w*)\b'
 if re.search(r'^models?\b|'+qualifiers,title,re.I) and not re.search(r'\bmodels?\b|'+qualifiers,query,re.I):return False
 def has_process(text):
  return bool(re.search(MANUFACTURING_EN,text,re.I)) if lang=='en' else manufacturing_intent(text)
 needs_manufacture=has_process(query)
 return any(required<=terms(title+' '+paragraph) and
            (not needs_manufacture or has_process(title+' '+paragraph))
            for paragraph in article['text'].splitlines())

def translated_article(reference,lang,query=''):
 from source_translation import MODEL,article_view
 from storyboard import ensure_source
 title=reference['title']
 source={**reference,'visual_title':title}
 try:ensure_source([source],'en',sys.modules[__name__])
 except ValueError:return []
 if query and not article_supports_query(source,query):return []
 profile=entity_profile([source],'en')
 # Translated personal names need the native biography link resolver.
 if not profile.get('id') or profile.get('kind')=='human':return []
 source['entity_profile']=profile
 key='article-translation-v1|'+MODEL+'|'+lang+'|'+source['revision_url']
 def translate():
  view=article_view(source,lang,sentences)
  return {name:view[name] for name in ('text','source_language','translation_model','translated_spans')} if view else {}
 view=cache_fetch(key,translate)
 return [source|view] if view else []

def translated_research_sources(topic,lang,duration=None,excluded_url=''):
 from source_translation import QUERY_MODEL,configured_for,english_query,query_configured_for
 if not configured_for(lang):return []
 identifier=topic_identifier(topic)
 reference=identifier_article(identifier,lang) if identifier else {}
 if reference.get('language')=='en' and not reference.get('native_title'):
  if excluded_url and reference.get('url')==excluded_url:return []
  return translated_article({**reference,'scoped_identifier':identifier},lang)
 if not query_configured_for(lang):return []
 query=cache_fetch('search-query-en-v2|'+QUERY_MODEL+'|'+lang+'|'+topic,lambda:translated_search_query(topic,lang,english_query))
 if not query:return []
 search_query=business_audience_query(query)
 business_scope=search_query!=query
 query=search_query
 candidates=cache_fetch(source_cache_key(query,'en'),lambda:wikipedia(query,'en'))
 checked=set()
 for discover in (lambda:candidates,lambda:indexed_english_articles(query)):
  for candidate in discover():
   if excluded_url and candidate['url']==excluded_url:continue
   title=source_title_key(candidate['title'])
   if title in checked:continue
   checked.add(title)
   if 'text' in candidate and not article_supports_query(candidate,query):continue
   sources=translated_article({**candidate,'strict_translated_scope':True,'english_search_topic':query,'business_audience_scope':business_scope},lang,query)
   if not sources:continue
   if duration is None:return sources
   if not script_covers_identifier_scope(sources,topic,lang,sources):continue
   plan=plan_script(sources,topic,lang,duration)
   if not plan:continue
   if manufacturing_intent(topic) and natural_duration_ms(' '.join(slot['text'] for slot in plan),lang)<duration*750:continue
   return sources
 return []

def occupational_research(topic,lang,duration):
 from occupational_sources import article,catalog,subject
 requested=subject(topic) if lang=='en' else ''
 if not requested:return []
 def parse_paragraphs(html):
  parser=WikiHTML('en',paragraphs_only=True)
  parser.feed(html)
  return parser.text()
 try:
  matches=cache_fetch('bls-occupation-index-v1',catalog).get(requested,{})
  if len(matches)!=1:return []
  path,label=next(iter(matches.items()))
  source=cache_fetch('bls-duties-v1|'+path,lambda:article(path,label,parse_paragraphs))
 except urllib.error.HTTPError as error:
  if error.code==429:raise ValueError('Occupational handbook temporarily rate-limited (HTTP 429)') from error
  return []
 except (OSError,ValueError):return []
 if not source:return []
 source={**source,'visual_title':label,'entity_profile':{'kind':'concept','name':label,
         'visual_vocabulary':sorted(set(tokens(label+' '+source['text'][:1800])))}}
 # Catalog aliases can identify a broad family. Use the official title in
 # planning only when it contains the complete requested occupation.
 if not grounding_terms(requested,'en')<=grounding_terms(source['title'],'en'):return []
 if duration and not plan_script([source],topic,lang,duration):return []
 return [source]

def load_sources(topic,lang,duration=None):
 from cosmology import origin_question,TITLES
 if origin_question(topic):
  title=TITLES[lang]
  sources=load_wikipedia_sources(title,lang,duration)
  if sources and sources[0].get('entity_profile',{}).get('id')=='Q323' and sources[0]['title'].casefold()==title.casefold():
   return [{**sources[0],'question_topic':title,'primary_question_source':True}]
  return []
 if stellar_travel_question(topic):
  return stellar_travel_sources(topic,lang,duration)
 occupation=occupational_research(topic,lang,duration)
 if occupation:return occupation
 query=causal_question_query(topic)
 if query and not re.search(r'\b(?:no|not|never|cannot|nie|nigdy|не|нет|немає|ніколи|никогда)\b',query,re.I):
  required=grounding_terms(query,lang)
  if required:
   candidates=load_wikipedia_sources(query,lang,duration)
   if candidates:
    primary=candidates[0]
    if primary.get('revision_id') and required<=grounding_terms(primary['title'],lang) and any(
        has_causal_evidence(paragraph,required,lang) for paragraph in primary['text'].splitlines()):
     scoped={**primary,'question_topic':primary['title'],'causal_question_terms':sorted(required)}
     if not duration or plan_script([scoped],topic,lang,duration):return [scoped]
 return load_wikipedia_sources(topic,lang,duration)

def stellar_travel_sources(topic,lang,duration):
 # Use the verified native article when possible and its corresponding
 # English edition when the local translation model can provide more evidence.
 canonical={'en':'Interstellar travel','pl':'Podróże międzygwiezdne','ru':'Межзвёздный полёт','uk':'Міжзоряний політ'}[lang]
 native=load_wikipedia_sources(canonical,lang)
 def check(article):
  if not article.get('revision_id'):return []
  source={**article,'stellar_travel_question':True,'question_topic':canonical}
  if not duration or plan_script([source],topic,lang,duration):return [source]
  return []
 if native and source_title_key(native[0].get('visual_title') or '')=='interstellar travel':
  verified=check(native[0])
  if verified:return verified
 from source_translation import configured_for
 if configured_for(lang):
  reference={'title':'Interstellar travel','url':'https://en.wikipedia.org/wiki/Interstellar_travel'}
  for article in translated_article(reference,lang,'travel to nearby stars'):
   verified=check(article)
   if verified:return verified
 return []

def alternate_process_sources(topic,lang,duration,primary):
 # For a broad material or product request, a separately cited production
 # method can provide a complete storyboard when the overview cannot.
 subject=manufacturing_subject(topic,lang)
 if len(grounding_terms(subject,lang))!=1 or topic_identifier(subject) or primary.get('source_type'):return []
 if primary.get('translation_model'):
  return translated_research_sources(topic,lang,duration,excluded_url=primary['url'])
 from storyboard import ensure_source
 try:
  candidates=cache_fetch(source_cache_key(topic,lang),lambda:wikipedia(topic,lang))
  for candidate in candidates:
   if candidate['url']==primary['url'] or not article_supports_query(candidate,topic,lang):continue
   if re.search(r'\b(?:history|historical|ancient|medieval|histori\w*|dziej\w*|істор\w*|истор\w*)\b',candidate['title'],re.I):continue
   source=dict(candidate)
   try:ensure_source([source],lang,sys.modules[__name__])
   except ValueError:continue
   if not source.get('revision_id') or source.get('revision_url')==primary.get('revision_url') and primary.get('revision_url'):continue
   if not article_supports_query(source,topic,lang):continue
   profile=entity_profile([source],lang)
   if not profile.get('id') or profile.get('kind')=='human' or named_place_subject(profile):continue
   if subject_rejected(topic,lang,profile['id']):continue
   source['entity_profile']=profile
   plan=plan_script([source],topic,lang,duration)
   if not plan or not plan[0].get('process_intent'):continue
   script=' '.join(slot['text'] for slot in plan)
   if natural_duration_ms(script,lang)>=scene_narration_floor([source],topic,duration):
    return [source]
 except urllib.error.HTTPError as error:
  if error.code==429:raise ValueError('Wikipedia temporarily rate-limited (HTTP 429); alternative source search stopped') from error
  raise
 return translated_research_sources(topic,lang,duration,excluded_url=primary['url'])

def load_wikipedia_sources(topic,lang,duration=None):
 current=ROOT/'cache'/(hashlib.sha256(source_cache_key(topic,lang).encode()).hexdigest()+'.json')
 try:
  sources=attach_native_aliases(relevant_sources(cache_fetch(source_cache_key(topic,lang),lambda:wikipedia(topic,lang)),topic,lang),lang)
  if not sources:return translated_research_sources(topic,lang,duration)
  if sources:
   from storyboard import ensure_source
   ensure_source(sources,lang,sys.modules[__name__])
   profile=entity_profile(sources,lang);sources[0]['entity_profile']=profile
   if manufacturing_intent(topic) and named_place_subject(profile):
    native_names=[sources[0]['title'],profile.get('native_name','')]
    if not any(grounding_terms(name,lang)&grounding_terms(topic,lang) for name in native_names):
     return translated_research_sources(topic,lang,duration)
   description=profile.get('native_description','').strip().rstrip('.')
   if description:description=sentences(description)[0].rstrip('.!?')
   label=profile.get('native_name','').strip()
   original=grounding_terms(topic,lang)
   known=' '.join([sources[0]['title']]+list(profile.get('labels',{}).values()))
   grounded=bool(source_match_rank(topic,sources[0]) or original&grounding_terms(known,lang)) or (lang=='en' and any(len(term)>=4 and any(word.startswith(term) and word[len(term):] in {'making','manufacturing','production','blowing'} for word in tokens(known)) for term in original))
   if description and label and grounded and 15<=len(description)<=220:
    definition=label[:1].upper()+label[1:]+' — '+description+'.'
    sources.append({'title':label+' — Wikidata','url':profile['source_url'],'text':definition,
                    'visual_title':sources[0].get('visual_title',''),
                    'source_type':'structured definition','label':label,'description':description})
  return sources
 except urllib.error.HTTPError as error:
  if error.code!=429:raise
  raise ValueError('Wikipedia temporarily rate-limited (HTTP 429); no saved sources for this topic') from error

def relevant_sources(sources,topic,lang):
 definitions=[source for source in sources if source.get('source_type')=='structured definition']
 sources=[source for source in sources if source.get('source_type')!='structured definition']
 terms=topic_terms(topic,lang)
 def stem(word):return word[:4] if not word.isascii() else word
 process_intent=manufacturing_intent(topic)
 historical=r'\b(?:history|historic\w*|ancient|medieval|starożytn\w*|średniowiecz\w*|давньо\w*|стародав\w*|середньовіч\w*|древн\w*|средневек\w*|істор\w*|истори\w*)\b'
 historical_requested=bool(re.search(historical,topic,re.I))
 def title_rank(source):
  title=topic_terms(source['title'],lang)
  matched=sum(any(stem(a)==stem(b) or (process_intent and lang=='en' and len(a)>=4 and b.startswith(a) and b[len(a):] in {'making','manufacturing','production','blowing'}) for b in title) for a in terms)
  method=bool(process_intent and re.search(r'making|manufactur|production|produk|wytwarz|производ|изготов|виробниц|виготов',source['title'],re.I))
  dated=bool(process_intent and not historical_requested and re.search(historical,source['title'],re.I))
  return (source_match_rank(topic,source),matched,not dated,int(method),-len(title))
 ranked=sorted(sources,key=title_rank,reverse=True)
 if not ranked:return []
 anchor=ranked[0]
 topic_words={stem(word) for word in terms}
 def vocabulary(source):return {stem(word) for word in topic_terms(source['text'][:1800],lang) if len(word)>3}-topic_words
 basis=vocabulary(anchor)
 def same_name_other_sense(source):
  base=lambda title:re.sub(r'\s*\([^)]*\)\s*','',title).strip().casefold()
  return base(source['title'])==base(anchor['title']) and source['title'].casefold()!=anchor['title'].casefold()
 return [anchor]+[source for source in ranked[1:] if not same_name_other_sense(source) and len(basis&vocabulary(source))>=3]+definitions
def expand_source_blocks(slots,max_beats):
 expanded=[]
 for slot in slots:
  for text in sentences(slot['text']):
   row=dict(slot);row['text']=text;expanded.append(row)
 return expanded if len(expanded)<=max_beats else []

def order_process_slots(slots):
 # Preserve source claims while presenting physical stages in their causal order.
 stages={'production':-1,'mix':0,'heat':1,'melt':1,'shape':2,'drain':3,'press':4,'dry':5,'fire':6,'cool':7,'cut':8,'decorate':9,'inspect':10}
 return sorted(slots,key=lambda slot:(stages[next(iter(scene_actions(slot['text'])))],slot.get('source_index',0),slot.get('source_position',0)))

def identifier_scope_terms(text,lang):
 root_length=5 if lang in {'uk','ru'} else 4
 return {('company' if lang in {'uk','ru'} and re.match(r'^(?:ф[іи]рм|компан|підприєм|предприят)',term)
          else term if lang=='en' else term[:root_length]) for term in topic_terms(text,lang)}

def identifier_scope(sources,topic,lang):
 identifier=sources[0].get('scoped_identifier','') if sources else ''
 if not identifier and not (sources and sources[0].get('strict_translated_scope')):return set()
 if sources[0].get('business_audience_scope'):
  topic=re.sub(r'\b(?:для\s+(?:(?:ваш|сво)\w*\s+)?(?:фірм\w*|фирм\w*|компан\w*|бізнес\w*|бизнес\w*|підприєм\w*)|for (?:your|a|the) (?:business|company|firm))\s*[.!?]?$',{'uk':'бізнес','ru':'бизнес','en':'business','pl':'biznes'}[lang],topic,flags=re.I)
 scope=re.sub(r'\b(?:с помощью|за допомогою|za pomocą|by means of|using|ваш(?:а|ей|ої|у|е|его|ого|им|ими|их|і)?)\b',' ',topic,flags=re.I)
 return identifier_scope_terms(scope,lang)-identifier_scope_terms(identifier,lang)

def script_covers_identifier_scope(sources,topic,lang,slots):
 if sources and sources[0].get('primary_question_source'):
  from cosmology import UNIVERSE,HOT,DENSE,EXPAND,matches
  first=slots[0]['text'] if slots else ''
  return matches(first,UNIVERSE) and (matches(first,HOT,DENSE) or matches(first,EXPAND))
 if sources and sources[0].get('stellar_travel_question'):
  return set().union(*(stellar_travel_evidence(slot['text']) for slot in slots))=={'distance','obstacle'}
 if sources and sources[0].get('causal_question_terms'):
  required=set(sources[0]['causal_question_terms'])
  return any(has_causal_evidence(slot['text'],required,lang) for slot in slots)
 if formation_request(sources,topic):
  if black_hole_subject(sources[0].get('entity_profile',{})) and not all(black_hole_formation_fact(slot['text']) for slot in slots):return False
  return any(formation_explanation(slot['text']) for slot in slots) and not any(formation_off_topic(slot['text']) for slot in slots)
 return identifier_scope(sources,topic,lang)<=identifier_scope_terms(' '.join(slot['text'] for slot in slots),lang)

def plan_script(sources,topic,lang,duration,max_beats=None,excluded_narrations=()):
 if explain.active(sources,topic,sys.modules[__name__]):
  plan=explain.formation_plan(sources[0],lang,duration,int(max_beats or duration//5),excluded_narrations,sys.modules[__name__])
  if plan and script_covers_identifier_scope(sources,topic,lang,plan):return plan
 if sources and sources[0].get('primary_question_source'):
  from cosmology import origin_plan
  timeline=origin_plan(sources[0],lang,duration,int(max_beats or duration//5),excluded_narrations,sys.modules[__name__])
  if timeline:return timeline
 if sources and sources[0].get('operational_steps'):
  from operational_examples import plans
  candidates=[]
  for plan in plans(sources[0],lang):
   if len(plan)>(max_beats or max(2,int(duration//5))) or narration_digest(lang,plan) in excluded_narrations:continue
   predicted=natural_duration_ms(' '.join(slot['text'] for slot in plan),lang)
   if duration*710<=predicted<=duration*1150:candidates.append((abs(predicted-duration*950),plan))
  return min(candidates,key=lambda item:item[0])[1] if candidates else []
 identifier=sources[0].get('scoped_identifier','') if sources else ''
 if sources and sources[0].get('question_topic'):topic=sources[0]['question_topic']
 if sources and not sources[0].get('strict_translated_scope') and source_match_rank(topic,sources[0])==1:
  topic=sources[0]['title']
 process_intent=manufacturing_intent(topic)
 structured=source_overview_mode(sources)
 limit=int(min(max_beats or 100,max(2,duration//5)))
 preferred=min(limit,max(2,int((max_beats*5 if max_beats else duration)//10)))
 counts=list(range(preferred,0,-1))+list(range(preferred+1,limit+1)) if structured else range(int(min(max_beats or 100,max(2,duration//(5 if process_intent else 7)))),1,-1)
 if sources and sources[0].get('schematic_plan'):
  counts=[count for count in counts if count*3>=(max_beats or duration//5)]
 plans=[]
 for count in counts:
  options={'excluded_narrations':excluded_narrations,'max_beats':int(max_beats or duration//5)} if structured and excluded_narrations else {}
  slots=source_slots(sources,topic,count,lang,duration_s=duration,**options)
  if len(slots)==count:
   if structured:
    expanded=expand_source_blocks(slots,int(max_beats or duration//5))
    if process_intent:expanded=order_process_slots(expanded)
    if expanded and script_covers_identifier_scope(sources,topic,lang,expanded) and (
        not excluded_narrations or narration_digest(lang,expanded) not in excluded_narrations):
     if sources[0].get('question_topic'):
      for slot in expanded:slot['resolved_topic']=sources[0]['question_topic']
     spoken=selected_voice_request(lang,' '.join(slot['text'] for slot in expanded))['input']['text']
     predicted=natural_duration_ms(spoken,lang)
     plans.append((abs(predicted-duration*950),abs(count-preferred),-sum(slot.get('score',0) for slot in expanded),expanded))
   elif script_covers_identifier_scope(sources,topic,lang,slots) and (
       not excluded_narrations or narration_digest(lang,slots) not in excluded_narrations):return slots
 if plans:
  # Score relevance alongside timing inside a narrow window. Use average
  # evidence score to avoid rewarding extra beats just for their count.
  return min(plans,key=lambda row:(max(0,row[0]-duration*15),row[2]/len(row[3]),row[0],row[1]))[3]
 if sources and not process_intent and not identifier and not sources[0].get('question_topic') and not sources[0].get('strict_translated_scope') and not formation_request(sources,topic):
  canonical=sources[0]['title']
  if canonical.casefold()!=topic.casefold():
   slots=plan_script(sources,canonical,lang,duration,max_beats=max_beats,excluded_narrations=excluded_narrations)
   for slot in slots:slot['resolved_topic']=canonical
   return slots
 return []

def shot_beats(shot_count,beat_count):
 if beat_count<1 or shot_count<2*beat_count:raise ValueError('storyboard requires at least two images per narration beat')
 return [index*beat_count//shot_count for index in range(shot_count)]

class ShotCapacityError(ValueError):pass
class SchematicPlanRequired(ValueError):pass
class IllustratedNarrationUnavailable(ValueError):pass

class PhotoPoolTooSmall(ShotCapacityError):
 def __init__(self,available,minimum):
  self.available=available
  super().__init__(f'Photo search found {available} candidates; at least {minimum} are required')

def storyboard_beats(shot_count,slots):
 counts=[2]*len(slots)
 if sum(counts)>shot_count:raise ValueError('At least two scene images are required per narration beat')
 weights=[0 if slot.get('visual_role')=='establishing' else max(1,len(slot['text'])) for slot in slots]
 for _ in range(shot_count-sum(counts)):
  eligible=[i for i,slot in enumerate(slots) if counts[i]<slot.get('visual_shot_cap',2 if slot.get('visual_role')=='establishing' and slot.get('entity_profile',{}).get('kind')=='human' else shot_count)]
  if not eligible:raise ShotCapacityError('Verified scene capacity cannot cover all required images')
  index=max(eligible,key=lambda i:weights[i]/max(1,counts[i]-1))
  counts[index]+=1
 return [i for i,count in enumerate(counts) for _ in range(count)]

def photo_search(topic,lang):
 from stock import search
 return search(sys.modules[__name__],topic)

def plain_metadata(value):
 parser=WikiHTML();parser.feed(str(value or ''))
 return re.sub(r'\s+',' ',parser.text()).strip()
OUTPUT_LICENSE={'name':'CC BY-SA 4.0','url':'https://creativecommons.org/licenses/by-sa/4.0/'}


def supported_commons_license(name,url,artist):
 allowed={'Public domain','CC0','CC BY 2.0','CC BY 2.5','CC BY 3.0','CC BY 4.0','CC BY-SA 3.0','CC BY-SA 4.0'}
 if name not in allowed:return False
 if name.startswith('CC BY') and (not url or not artist):return False
 if name.startswith('CC BY-SA'):
  parsed=urllib.parse.urlsplit(url);expected='/licenses/by-sa/'+name.rsplit(' ',1)[-1]
  if parsed.scheme not in {'http','https'} or parsed.hostname!='creativecommons.org' or not (parsed.path.rstrip('/')==expected or parsed.path.startswith(expected+'/')):return False
 return True

def output_credits(sources,visuals):
 text=[]
 for source in sources:
  structured=source.get('source_type')=='structured definition'
  text.append({'title':source['title'],'source_url':source.get('revision_url') or source['url'],'authors':'Wikidata contributors' if structured else 'Wikipedia contributors','license':'CC0' if structured else 'CC BY-SA 4.0','license_url':'https://creativecommons.org/publicdomain/zero/1.0/' if structured else OUTPUT_LICENSE['url'],'changes':'Selected source excerpts; parentheses and punctuation may be normalized; narrated and captioned.'})
  if source.get('source_type')=='government occupation':
   text[-1].update({key:source[key] for key in ('authors','license','license_url','source_sha256')})
  if source.get('translation_model'):text[-1]['changes']='Selected source sentences, machine-translated, narrated and captioned.'
 media=[{'title':row.get('depiction') or row['alt'],'author':row['creator'],'source_url':row['source_url'],'license':row['license'],'license_url':row.get('license_url'),'changes':row.get('changes','Resized and captioned.')} for row in visuals]
 return {'adaptation_license':OUTPUT_LICENSE,'text':text,'media':media,'scope':'Factory contributions to this video adaptation; original component licence notices remain applicable.'}

COMMONS_IMAGE_FIELDS={'action':'query','prop':'imageinfo|categories','cllimit':'50','iiprop':'url|size|extmetadata','iiurlwidth':1280,'format':'json'}

def commons_photo_candidates(data,query):
 found=[]
 for page in sorted((data.get('query') or {}).get('pages',{}).values(),key=lambda x:x.get('index',999)):
  for im in page.get('imageinfo',[]):
   meta=im.get('extmetadata') or {}
   get=lambda key:plain_metadata((meta.get(key) or {}).get('value',''))
   license_name=get('LicenseShortName');license_url=get('LicenseUrl')
   if not supported_commons_license(license_name,license_url,get('Artist')):continue
   original_url=im.get('url','');original_size=int(im.get('size') or 0);pixels=int(im.get('width') or 0)*int(im.get('height') or 0)
   prefer_original=0<original_size<=4_000_000 and 0<pixels<=20_000_000 and urllib.parse.urlsplit(original_url).path.lower().endswith(('.jpg','.jpeg','.png','.webp'))
   url=original_url if prefer_original else im.get('thumburl') or original_url;host=urllib.parse.urlparse(url).hostname
   if host not in {'upload.wikimedia.org','thumb.wikimedia.org'}:continue
   width=int(im.get('thumbwidth') or im.get('width') or 0);height=int(im.get('thumbheight') or im.get('height') or 0)
   if min(width,height)<640:continue
   source='https://commons.wikimedia.org/w/index.php?curid='+str(page['pageid'])
   found.append({'provider':'commons','categories':[category['title'] for category in page.get('categories',[])],'id':str(page['pageid']),'alt':plain_metadata(page.get('title',''))+' '+get('ImageDescription'),'depiction':plain_metadata(page.get('title','')),'query':query,'url':url,'original_url':original_url,'original_size':original_size,'original_pixels':pixels,'source_url':source,'creator':get('Artist') or get('Credit') or 'Wikimedia Commons','creator_url':im.get('descriptionurl') or source,'width':width,'height':height,'license':license_name,'license_url':license_url,'changes':'resized and composited with narration captions'})
 return found

def category_photos(category):
 def retrieve():
  params=urllib.parse.urlencode({**COMMONS_IMAGE_FIELDS,'generator':'categorymembers','gcmtitle':'Category:'+category,'gcmtype':'file','gcmlimit':50})
  return check_wiki_response(http_json('https://commons.wikimedia.org/w/api.php?'+params,timeout=20))
 data=cache_fetch('commons-category-files-v1|'+category,retrieve)
 return commons_photo_candidates(data,'Category:'+category)

def commons_search(query,limit=20):
 params=urllib.parse.urlencode({**COMMONS_IMAGE_FIELDS,'generator':'search','gsrsearch':query+' filetype:bitmap','gsrnamespace':6,'gsrlimit':max(1,min(50,int(limit)))})
 data=cache_fetch('commons-v4|'+str(limit)+'|'+query,lambda:check_wiki_response(http_json('https://commons.wikimedia.org/w/api.php?'+params,timeout=25)))
 return commons_photo_candidates(data,query)

def indexed_commons_titles(results):
 titles={}
 for result in results:
  try:url=urllib.parse.urlsplit(result.get('url',''))
  except ValueError:continue
  if url.scheme!='https' or url.netloc!='commons.wikimedia.org' or not url.path.startswith('/wiki/'):continue
  title=urllib.parse.unquote(url.path[6:]).replace('_',' ')
  if not re.fullmatch(r'File:[^|#\[\]\x00-\x1f]{1,240}\.(?:jpe?g|png|webp)',title,re.I):continue
  titles.setdefault(title,None)
  if len(titles)>=12:break
 return list(titles)

def indexed_commons_photos(queries):
 titles={}
 for query in queries:
  def retrieve():
   params=urllib.parse.urlencode({'q':'site:commons.wikimedia.org/wiki/File: '+query,'format':'json','language':'en'})
   return indexed_commons_titles(http_json('http://searxng:8080/search?'+params,timeout=8).get('results',[]))
  for title in cache_fetch('indexed-commons-titles-v1|'+query,retrieve):
   titles.setdefault(title,query)
 if not titles:return []
 params=urllib.parse.urlencode({**COMMONS_IMAGE_FIELDS,'titles':'|'.join(titles),'redirects':1})
 data=cache_fetch('indexed-commons-files-v1|'+'|'.join(titles),lambda:http_json('https://commons.wikimedia.org/w/api.php?'+params,timeout=12))
 # The web index supplies filenames. Commons supplies the attribution,
 # description and image URLs used by the existing verification pipeline.
 photos=commons_photo_candidates(data,'web index')
 for photo in photos:
  if photo['depiction'] in titles:photo['query']=titles[photo['depiction']]
 return photos

def article_photo_candidates(source):
 url=urllib.parse.urlsplit(source['url']);revision=source.get('revision_id')
 language=(url.hostname or '').removesuffix('.wikipedia.org')
 if url.scheme!='https' or url.hostname!=language+'.wikipedia.org' or not re.fullmatch('[a-z][a-z-]{0,15}',language) or not isinstance(revision,int) or revision<1:return []
 reference='https://'+url.hostname+'/w/index.php?oldid='+str(revision)
 def retrieve():
  params=urllib.parse.urlencode({'action':'parse','oldid':revision,'prop':'images','format':'json'})
  files=http_json('https://'+url.hostname+'/w/api.php?'+params,timeout=15).get('parse',{}).get('images',[])
  titles=list(dict.fromkeys('File:'+filename for filename in files if re.search(r'\.(?:jpe?g|png|webp)$',filename,re.I)))[:36]
  if not titles:return []
  params=urllib.parse.urlencode({**COMMONS_IMAGE_FIELDS,'titles':'|'.join(titles),'redirects':1})
  data=http_json('https://commons.wikimedia.org/w/api.php?'+params,timeout=20)
  # Commons resolves every file's license and attribution independently.
  return [{**row,'article_media_revision':reference} for row in commons_photo_candidates(data,reference)]
 return cache_fetch('article-commons-v1|'+reference,retrieve)

def planet_galleries(profile):
 if not named_astronomical_subject(profile) or not re.search(r'\b(?:planet|moon|satellite)\b',profile.get('visual_description',''),re.I):return ()
 name=profile.get('name','')
 if not name or profile.get('commons_category','').casefold() not in {name.casefold(),name.casefold()+' (planet)',name.casefold()+' (moon)'}:return ()
 return ('Featured pictures of '+name,name+' landscapes','Panoramic photographs of '+name)

def institutional_gallery_photo(photo,profile):
 # A direct Commons membership plus an institutional description may identify
 # mission filenames that contain only a camera serial and exposure ID.
 if not institutional_astronomical_photo(photo):return False
 groups=planet_galleries(profile)
 return any('Category:'+group in photo.get('categories',[]) for group in groups)

def source_photo_supplement(source):
 profile=source.get('entity_profile',{})
 if not profile or source.get('photo_supplement_loaded'):return False
 api=sys.modules[__name__]
 if not source.get('article_media_loaded'):
  for photo in photo_index.optional(api,lambda:article_photo_candidates(source)):DISCOVERED_PHOTOS.setdefault((photo['provider'],photo['id']),photo)
  source['article_media_loaded']=True
 for photo in photo_index.optional(api,lambda:photo_index.linked_photos(api,source)):
  DISCOVERED_PHOTOS.setdefault((photo['provider'],photo['id']),photo)
 category=profile.get('commons_category')
 if category or photo_index.galleries(profile):
  categories=[category] if category else []
  # Search can be unavailable while direct category and revision lookups
  # still work. Add one bounded city view, keeping native place verification.
  if named_place_subject(profile) and re.search(r'\b(?:city|town|capital)\b',profile.get('visual_description',''),re.I):
   categories.append('Aerial photographs of '+category)
  categories.extend(planet_galleries(profile))
  categories.extend(photo_index.galleries(profile))
  for group in dict.fromkeys(categories):
   category_title='Category:'+group
   for photo in photo_index.optional(api,lambda:category_photos(group)):
    candidate=DISCOVERED_PHOTOS.setdefault((photo['provider'],photo['id']),photo)
    # A direct category membership can be paginated out of prop=categories.
    candidate['categories']=list(dict.fromkeys([*candidate.get('categories',[]),category_title]))
 source['photo_supplement_loaded']=True
 return True

def previous_scene_photos(job,slots,sources):
 keys={(slot['text'],sources[slot['source_index']]['url'],sources[slot['source_index']].get('revision_url')) for slot in slots}
 keys={key for key in keys if key[2]}
 if not keys:return
 entity=sources[0].get('entity_profile',{}).get('id')
 rows=prior_ready_jobs(job['topic'],job['language'],job['duration_s'],entity)
 rows=[row for row in rows if row['review_status']!='changes_requested'][:8]
 current={}
 for slot in slots:
  source=sources[slot['source_index']]
  span=slot.get('source_sentence');start=slot.get('source_position',-1)
  if source.get('revision_url') and span and start>=0 and source.get('text','')[start:start+len(span)]==span:
   current[(slot['text'],source['url'],span)]=source['revision_url']
 matches={}
 for row in rows:
  previous=json.loads(row['manifest'] or '{}')
  revisions={source['url']:source.get('revision_url') for source in previous.get('sources',[])}
  same_request=row['topic']==job['topic']
  spans={(beat['caption'],beat['source_url']):beat.get('source_span') for beat in previous.get('beats',[])}
  for photo in previous.get('visuals',[]):
   source=photo.get('source_article')
   caption=photo.get('caption')
   revision=revisions.get(source)
   if revision and not same_request:revision=current.get((caption,source,spans.get((caption,source))))
   key=(caption,source,revision)
   pageid=str(photo.get('provider_id',''))
   if key in keys and photo.get('provider')=='commons' and re.fullmatch(r'[1-9]\d*',pageid):
    matches.setdefault(pageid,set()).add(key)
 if not matches:return
 ids='|'.join(list(matches)[:40])
 def retrieve():
  params=urllib.parse.urlencode({**COMMONS_IMAGE_FIELDS,'pageids':ids})
  return http_json('https://commons.wikimedia.org/w/api.php?'+params,timeout=20)
 try:data=cache_fetch('commons-previous-scene-v1|'+ids,retrieve)
 except urllib.error.HTTPError as error:
  if error.code in {429,503}:raise
  return
 except (OSError,ValueError):return
 for photo in commons_photo_candidates(data,'previously verified scene'):
  candidate=DISCOVERED_PHOTOS.setdefault(('commons',photo['id']),photo)
  candidate['previous_scene_keys']=sorted(matches[photo['id']])

def visual_context_title(slot,sources,lang):
 # Match the native-language fact to article introductions, then use their English titles.
 mapped=[source for source in sources if source.get('visual_title') and all(year in slot['text'] for year in re.findall(r'\b\d{4}\b',source['title']))]
 if not mapped:return slot.get('visual_title','')
 corpus=[set(topic_terms(source['title']+' '+source['text'][:1800],lang)) for source in mapped]
 weights={term:math.log(1+len(corpus)/(1+sum(term in doc for doc in corpus))) for doc in corpus for term in doc}
 query=set(topic_terms(slot['text'],lang))
 scores=[sum(weights.get(term,0)**2 for term in query&doc)/max(1,sum(weights[term]**2 for term in doc))**.5 for doc in corpus]
 return mapped[max(range(len(mapped)),key=lambda index:scores[index])]['visual_title']
def scoped_visual_title(slot,sources,lang):
 primary=sources[0]
 base=grounding_terms(primary['title'],lang);words=grounding_terms(slot['text'],lang)
 choices=[]
 for source in sources[1:]:
  if source.get('source_type')=='structured definition' or not source.get('visual_title'):continue
  extra=grounding_terms(source['title'],lang)-base
  if 1<=len(extra)<=2 and extra<=words:choices.append((len(extra),source['visual_title']))
 return max(choices,key=lambda item:item[0])[1] if choices else primary.get('visual_title','')

def media_search_topic(topic,lang,sources):
 structured=source_overview_mode(sources)
 process=manufacturing_intent(topic)
 if structured:
  if process and lang=='en':return ' '.join(dict.fromkeys(topic_terms(topic,'en')))+' manufacturing'
  profile=sources[0].get('entity_profile',{})
  title=sources[0].get('visual_title') or profile.get('name') or (sources[0]['title'] if lang=='en' else '')
  if title:
   if process and re.search(r'making$',title,re.I):return re.sub(r'making$','',title,flags=re.I).strip()+' manufacturing'
   return title
 if lang=='en':
  if sources and not set(topic_terms(topic,'en'))&set(topic_terms(sources[0]['title'],'en')):return sources[0].get('visual_title') or sources[0]['title']
  return topic
 terms=topic_terms(topic,lang)
 def relevance(source):
  title_terms=topic_terms(source['title'],lang)
  matched=sum(any(a==b or (len(a)>=4 and len(b)>=4 and a[:4]==b[:4]) for b in title_terms) for a in terms)
  return (matched,-len(title_terms))
 mapped=sorted([source for source in sources if source.get('visual_title')],key=relevance,reverse=True)
 title=mapped[0]['visual_title'] if mapped else ''
 if not title:raise ValueError('source articles have no English interlanguage title for visual discovery')
 if manufacturing_intent(topic):title+=' manufacturing'
 return title

def visual_queries(topic,lang,slots):
 core=list(dict.fromkeys(topic_terms(topic,lang)));queries=[topic]
 if slots and slots[0].get('source_driven'):
  titles=[slot.get('visual_title') for slot in slots if slot.get('visual_title')]
  if slots[0].get('process_intent'):
   subject=slots[0].get('entity_profile',{}).get('name') or ' '.join(core)
   industry=[subject+' mill'] if 'mill' in slots[0].get('entity_profile',{}).get('visual_vocabulary',[]) else []
   stages=[subject+' '+STAGE_QUERIES[next(iter(scene_actions(slot['text'])))] for slot in slots if scene_actions(slot['text'])!={'production'}]
   return list(dict.fromkeys(stages+[topic]+titles+industry+[subject+' '+term for term in ['factory','manufacturing','handmade','workshop','production machinery']]))[:7]
  return list(dict.fromkeys([topic]+titles))[:7]
 labels={'heat':'melting furnace','shape':'forming molding','cool':'annealing','inspect':'quality inspection','production':'manufacturing'}
 needed=set().union(*(visual_actions(slot['text']) if slot.get('process_intent',True) else set() for slot in slots))
 for action in ('inspect','cool','shape','heat','production'):
  if action not in needed:continue
  query=' '.join(core[:6]+[labels[action]])[:100]
  if query.casefold() not in {item.casefold() for item in queries}:queries.append(query)
 for slot in slots:
  if len(queries)>=7:break
  title=slot.get('visual_title','').strip()
  if title and title.casefold() not in {query.casefold() for query in queries}:queries.append(title)
 return queries[:7]

def media_aliases(topic):
 def retrieve():
  q=urllib.parse.urlencode({'action':'query','titles':topic,'prop':'redirects','rdlimit':'20','format':'json','formatversion':'2'})
  data=http_json('https://en.wikipedia.org/w/api.php?'+q,timeout=22)
  pages=(data.get('query') or {}).get('pages') or []
  names=[redirect['title'] for page in pages for redirect in page.get('redirects',[]) if redirect.get('ns',0)==0]
  result=[topic];seen={frozenset(tokens(topic))}
  for name in sorted(names,key=lambda text:(len(tokens(text)),text)):
   key=frozenset(tokens(name))
   if key and key not in seen and 1<=len(key)<=4 and '(' not in name:result.append(name);seen.add(key)
   if len(result)>=3:break
  return result
 try:return cache_fetch('visual-aliases-v1|'+topic,retrieve)
 except Exception:return [topic]
SEARCH_QUERIES={'stock':set(),'commons':set()}
DISCOVERED_PHOTOS={}
def named_astronomical_subject(profile):
 if profile.get('kind')!='entity':return False
 description=profile.get('visual_description','').strip().lower()
 pattern=r'^(?:(?:the|a|an|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|dwarf|minor|terrestrial|spiral|barred|elliptical|binary|variable|red|blue|yellow|white|giant|natural|main-sequence)\s+){0,5}(?:planet|star|galaxy|moon|satellite|nebula|asteroid|comet)\b'
 return bool(re.search(pattern,description) or re.match(r"^[\w-]+['’]s (?:only )?natural satellite\b",description))

def astronomical_identifiers(text):
 # Catalog designations are language-independent and can identify the
 # particular object discussed in an otherwise broad astronomy overview.
 pattern=r'(?<!\w)(SN|supernova)[ -]?(\d{4}[a-z]{1,3})(?!\w)|(?<!\w)(NGC|IC|Messier)[ -]?(\d{1,5})(?!\w)'
 return {('SN '+match[2].upper()) if match[1] else match[3].upper()+' '+match[4] for match in re.finditer(pattern,text,re.I)}

def scene_astronomical_identifiers(slot):
 profile=slot.get('entity_profile',{})
 description=profile.get('visual_description','')
 if named_astronomical_subject(profile) or re.search(r'\b(?:astronomical|stellar|galax(?:y|ies)|star|nebula|supernova|constellation)\b',description,re.I):
  return astronomical_identifiers(slot.get('text',''))
 return set()

def compact_object(profile):
 return profile.get('kind')=='concept' and bool(re.fullmatch(r'neutron star|pulsar|magnetar',profile.get('name',''),re.I))

def black_hole_subject(profile):
 return profile.get('kind')=='concept' and profile.get('name','').casefold()=='black hole'

def black_hole_observation(candidate,stellar=False):
 if not institutional_astronomical_photo(candidate):return False
 title=candidate.get('depiction','')
 details=candidate.get('alt','').removeprefix(title).strip()
 context=title+' '+details[:1100]
 if re.search(r'\b(?:artist|visuali[sz]\w*|simulat\w*|animation|illustrat\w*|render\w*|diagram|sonification|installation|composite of different objects|concept)\b',title+' '+sentences(details)[0],re.I):return False
 if re.search(r'\b(?:panels?|mosaics?|brightness temperature|\d+ observing (?:days|epochs))\b',context,re.I):return False
 if stellar:
  direct=title+' '+details[:950]
  if not re.search(r'\b(?:stellar[ -]mass|X[ -]ray binar\w*|black hole (?:in this binary|with a companion)|binary (?:system|companion)|microquasar|stellar collapse|black hole with a mass of (?:about |approximately )?[\d.]+ times)\b',direct,re.I):return False
  if re.search(r'\b(?:supermassive|active galactic nucleus|galactic nuclei|intermediate[ -]mass|(?:a thousand|thousands|[1-9]\d{3,}) times as massive as the Sun)\b',direct,re.I):return False
 return bool(re.search(r'\bblack holes?\b',context,re.I) and re.search(
  r'\b(?:X[ -]ray|infrared|optical|radio|Event Horizon Telescope|Chandra|Hubble|ALMA|observations?)\b',context,re.I))

def compact_object_observation(candidate,slot):
 # The detector image can show a point source and its surroundings. Identify
 # the object from the observatory description, not from its shape in pixels.
 profile=slot.get('entity_profile',{})
 if not compact_object(profile):return False
 if slot.get('visual_target') or re.search(r'\b(?:PSR\s+[BJ]?\d+|stellar interior|inside the star|всередині зор\w*|внутри звезд\w*|wnętrz\w* gwiazd\w*)\b',slot['text'],re.I):return False
 if not institutional_astronomical_photo(candidate):return False
 title=candidate.get('depiction','')
 description=candidate.get('alt','').removeprefix(title).strip()
 if re.search(r'\b(?:pullout|ullout|labels?|annotations?|montage|comparison|artist|illustration|insets?)\b',title,re.I):return False
 context=' '.join(sentences(description)[:3])
 object_name=r'neutron stars?|pulsars?|magnetars?' if profile['name'].casefold()=='neutron star' else re.escape(profile['name'])+r's?'
 return bool(re.search(r'\b(?:x[ -]ray|optical|infrared|radio|Chandra|Hubble|Webb)\b',context,re.I)
   and re.search(r'\b(?:image|observation|view|photograph)\b',context,re.I)
   and re.search(r'\b(?:'+object_name+r')\b',title+' '+context,re.I)
   and not re.search(r'\b(?:artist|visualization|simulat\w*|rendering|spectrum|optical bench|payload|data plot|these images)\b',context,re.I))

def century_labels(text):
 from alignment_core import _roman_numeral_to_int
 matches=re.findall(r'(?<!\w)([IVXLC]{1,6}|\d{1,2})(?:st|nd|rd|th|[-–.]?[йяийго]{1,2})?\.?\s*(?:centur(?:y|ies)|wiek\w*|століт\w*|столет\w*|век\w*)(?!\w)',text,re.I)
 return {int(value) if value.isdigit() else _roman_numeral_to_int(value.upper()) for value in matches}

def artifact_scene_centuries(slot):
 description=slot.get('entity_profile',{}).get('visual_description','')
 if re.search(r'\b(?:instrument|device|machine|tool|apparatus)\b',description,re.I):
  return century_labels(slot.get('text',''))
 return set()

def artifact_photo_centuries(photo):
 title=photo.get('depiction','')
 description=photo.get('alt','').removeprefix(title).strip()
 # Prefer the file title when it dates the object. The first caption sentence
 # is the archival description rather than an arbitrary year elsewhere.
 first=next(iter(sentences(description)),'')
 dated_description=re.search(r'\b(?:made|built|manufactured|crafted|produced|constructed|dates?) (?:in|to|from) (.{1,32})',first,re.I)
 context=title if century_labels(title) or re.search(r'\b[12]\d{3}\b',title) else dated_description.group(1) if dated_description else ''
 return century_labels(context)|{(int(year)-1)//100+1 for year in re.findall(r'\b[12]\d{3}\b',context)}

def named_landmark(profile):
 return bool(profile.get('id') and profile.get('commons_category') and re.match(r'^(?:(?:an?|the|historic|former|disused) )*(?:lighthouse|clock tower|watchtower)\b',profile.get('visual_description',''),re.I))

def named_place_subject(profile):
 return profile.get('kind')=='entity' and bool(re.search(r'\b(?:city|town|village|capital|municipality|country|island|mountain|national park|palace|castle|cathedral|monument)\b',profile.get('visual_description',''),re.I))

def incidental_place_event(text,topic,profile):
 # Present-day views can illustrate geography, but cannot establish a
 # dated trial, battle or other incidental historical event.
 event=r'\b(?:trials?|battles?|sieges?|uprisings?|treaties|treaty|wars?|occup\w*|founded|first mention\w*|proces\w*|bitw\w*|oblęż\w*|powstan\w*|traktat\w*|wojn\w*|założ\w*|wzmiank\w*|суд\w*|битв\w*|осад\w*|облог\w*|восстан\w*|повстан\w*|войн\w*|війн\w*|окупац\w*|оккупац\w*|заснув\w*|основан\w*|згадк\w*|упоминани\w*)\b'
 date=r'\b(?:[1-9]\d{2}|[12]\d{3})\b'
 early_year=r'\b(?:in|from|since|until|w|we|z|od|do|в|у|з|с|до)\s+(?:(?:the year|roku|року|года)\s+)?1[0-8]\d{2}\b(?![.,]\d|\s*(?:(?:km|mi|m|metres?|meters?|metr\w*|км|м|метр\w*)\b|м²))'
 historical_brief=r'\b(?:histor\w*|ancient|medieval|dziej\w*|średniowiecz\w*|истори\w*|істор\w*|древн\w*|середньовіч\w*)\b'
 historic_assembly=r'\b(?:general sejm|sejm\w* waln\w*|вальн\w* сейм\w*)\b'
 return bool(named_place_subject(profile) and not re.search('|'.join((event,date,historical_brief,historic_assembly)),topic,re.I)
             and not century_labels(topic)
             and (re.search(early_year,text,re.I) or re.search(historic_assembly,text,re.I)
                  or re.search(r'\b(?:world war|[iі]{1,2} wojn\w*|світов\w* війн\w*|миров\w* войн\w*|lokacja miasta)\b',text,re.I)
                  or any(century<20 for century in century_labels(text))
                  or (re.search(date,text) and re.search(event,text,re.I))))

PLACE_FEATURES={
 'river':r'\b(?:rivers?|riverbank\w*|Vistula|Wisł\w*|Wisla|rzek\w*|річк\w*|рек\w*|рік[аиу])\b',
 'escarpment':r'\b(?:escarpments?|bluffs?|steep slope\w*|skarp\w*|урвищ\w*|круч\w*|обрыв\w*|откос\w*)\b',
 'bridge':r'\b(?:bridges?|most(?:u|y|em|ów|ach|ami)|міст(?:ок|ки)|мост\w*)\b',
}

def place_scene_features(text,lang=None):
 features=[feature for feature,pattern in PLACE_FEATURES.items() if re.search(pattern,text,re.I)]
 if lang=='pl' and 'bridge' not in features and re.search(r'\bmost\b',text,re.I):features.append('bridge')
 return features

INSECT_SCENE_FEATURES={
 'antennae':r'\b(?:antenna(?:e|s)?|antennal|czułk\w*|вусик\w*|усик\w*)\b',
 'wings':r'\b(?:wings?|winged|skrzydł\w*|крил\w*|крыл\w*)\b',
 'stinger':r'\b(?:sting(?:er|ers|ing)?|żądł\w*|жал[аоу]|жалом)\b',
 'waggle dance':r'\b(?:waggle dance|bee dance|dance of (?:the )?bees|taniec pszcz\w*|танц\w*|танок)\b',
 'fossil':r'\b(?:fossils?|fossilized|skamieniałoś\w*|скам[’\x27]яніл\w*|окаменел\w*)\b',
 'brood':r'\b(?:brood|larv\w*|eggs?|czerw(?:iu|ia|ie|iem)?|larw\w*|jaj(?:a|ka|ek|ko)|личин(?:ок|к\w*)|яйц\w*|молодняк\w*)\b',
 'queen':r'\b(?:queen(?: bee)?|queen ant|queen wasp|królow\w*|matk\w* pszczel\w*|матк\w*|бджол[ауиі]-мат[іе]\w*)\b',
 'pollen':r'\b(?:pollen|pollen basket\w*|pył(?:ek|ku|kiem)|пил(?:ок|ку|ком)|пыльц\w*)\b',
 'proboscis':r'\b(?:proboscis|proboscides|trąbk\w*|хобот\w*)\b',
 'honey production':r'\b(?:honeycomb\w*|honey (?:extraction|production|processing|stores?)|(?:make|produce|store|extract|harvest)\w* honey|produkcj\w* miodu|plastry miodu|переробл\w*\b.{0,40}\b(?:на|в|у) мед|виробля\w* мед|виробництв\w* меду|пчелиные соты|производ(?:ств\w* м[её]да|ится м[её]д)|кг меду)\b',
 'pollination':r'\b(?:pollinat\w*|foraging|(?:drinking|collecting) nectar|on (?:a |the )?flower\w*|zapyl\w*|(?:за|об)пил\w*|опыл\w*)\b',
 'carrion feeding':r'\b(?:carrion|vulture bees?|padlin\w*|падал(?:ь|і|лю|ью))\b',
 'predation':r'\b(?:predat\w*|prey|eating a (?:bee|wasp|fly)|drapież\w*|ofiar\w*|жертв\w*|здобич\w*|прогодуван\w* птах\w*|хищн\w*|павук\w*)\b',
 'solitary insects':r'\b(?:solitary (?:bees?|wasps?|insects?)|samotnicz\w*|одиночн\w*)\b',
 'insect colony':r'\b(?:hive|beehive|insect colony|colony of bees|swarm of bees|kolektyw\w*|колективн\w* утворенн\w*|колони\w* пч[её]л|бджолин\w* колоні\w*)\b',
}

def insect_scene_features(text):
 return [feature for feature,pattern in INSECT_SCENE_FEATURES.items() if re.search(pattern,text,re.I)]

def insect_subject(profile):
 return bool(re.search(r'\binsects?\b',profile.get('visual_description',''),re.I))

def insect_photo_identity(candidate,profile):
 names=[profile.get('name',''),profile.get('native_name',''),*profile.get('aliases',[])]
 groups=[set(tokens(name)) for name in names if tokens(name)]
 if not groups:return True
 title=candidate.get('depiction','')
 description=candidate.get('alt','').removeprefix(title).strip()
 fields=[title,description[:150],*semantic_categories(candidate)]
 for field in fields:
  words=set(tokens(field))
  # A compound common name still identifies its parent insect group.
  if words&{'honeybee','bumblebee','stinglessbee','carpenterbee'}:words.add('bee')
  if any(group<=words for group in groups):return True
 return False

EXPLOSIVE_VOLCANIC_ACTIVITY=r'\b(?:explos\w*|pyroclastic (?:column|surge|flow)|(?:ash|tephra) (?:plume|cloud|column)|взрыв\w*|вибух\w*|eksplozj\w*)\b'
VOLCANIC_FEATURES={
 'eruption':(r'\b(?:erupt\w*|ash plume|ash cloud|erupcj\w*|wybuch\w*|виверж\w*|изверж\w*|вулканічн\w* поп[іе]л\w*|вулканическ\w* пепел\w*)\b','an erupting volcano with a visible ash plume or lava fountain'),
 'explosive eruption':(EXPLOSIVE_VOLCANIC_ACTIVITY,'an explosive eruption with a visible ash column rising above a volcano'),
 'lava flow':(r'\b(?:lava flows?|molten lava|law[ayę] (?:płyn\w*|spływ\w*)|(?:потік|поток\w*) лав[иы]|лавов\w* (?:потік|поток\w*))\b','a lava flow or its solidified channel in a volcanic landscape'),
 'crater':(r'\b(?:craters?|calderas?|kratery?|krater\w*|kalder\w*|кратер\w*|кальдер\w*)\b','a volcanic crater or caldera seen from above or from its rim'),
 'fumarole':(r'\b(?:fumarol\w*|фумарол\w*)\b','a visible steam vent on a volcanic slope'),
}

def volcanic_subject(profile):
 landform=r'(?:(?:strato|super)?volcano(?:es)?|volcanism|calderas?|volcanic (?:landform|island|crater lake))'
 if re.fullmatch(landform,profile.get('name',''),re.I):return True
 modifiers=r'(?:(?:an?|the|active|inactive|extinct|dormant|submarine|underwater|shield|ancient|small|large|quaternary|complex|composite)\s+)*'
 description=profile.get('visual_description','')
 return bool(re.match(modifiers+landform+r'\b',description,re.I) or re.search(r'\bvolcanic (?:island )?caldera\b',description))

def volcanic_features(text):
 return [feature for feature,(pattern,_) in VOLCANIC_FEATURES.items() if re.search(pattern,text,re.I)]

def volcanic_scene_features(text):
 features=[feature for feature in volcanic_features(text) if feature!='explosive eruption']
 # A list of eruption types can use general eruption imagery. A scene
 # describing explosions needs evidence of the explosive activity itself.
 if re.search(r'\b(?:explosions?|взрыв\w*|вибух\w*|eksplozj\w*)\b',text,re.I):
  return ['explosive eruption']
 return features

def conflicting_insect_identity(candidate,profile,features=()):
 # Hoverflies are often photographed on the same flowers as bees. Use the
 # named subject in the caption, before keyword and category lists.
 if not re.fullmatch(r'bees?',profile.get('name',''),re.I):return False
 title=candidate.get('depiction','')
 description=candidate.get('alt','').removeprefix(title).lstrip()
 identity=title+' '+description[:110]
 different_species=r'\b(?:hoverfl(?:y|ies)|(?:drone|bee)[ -]fl(?:y|ies)|Eristalis|Syrphidae|Bombyliidae|Bombylius|bee mimics?|bee or wasp|(?:it is|possibly|probably) a wasp|ant with wings)\b'
 incidental_bee=r'\b(?:ant lifting|dead bee|spider with (?:bee )?prey)\b'
 return bool(re.search(different_species,identity,re.I) or ('predation' not in features and re.search(incidental_bee,identity,re.I)))

def place_detail_query(slot,profile):
 if slot.get('place_features'):
  return ' '.join([profile.get('native_name') or profile['name'],*slot['place_features']])
 words=re.findall(r"[^\W\d_]+",slot['text'],re.UNICODE)
 names={name.casefold() for name in list(profile.get('labels',{}).values())+[profile.get('name','')]}
 for index in range(1,len(words)-1):
  pair=words[index:index+2]
  if all(word.istitle() for word in pair) and not any(word.casefold() in names for word in pair):
   return ' '.join(pair)+' '+(profile.get('native_name') or profile['name'])
 return ''

def place_identity(p,profile):
 if p.get('provider')!='commons':return False
 names=[profile.get('name',''),profile.get('native_name','')]+list(profile.get('labels',{}).values())
 categories=' | '.join(p.get('categories',[]))
 return any(name and re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',categories,re.I) for name in names)

def bind_place_images(candidates,profile):
 commons=[p for p in candidates if p.get('provider')=='commons']
 for start in range(0,len(commons),50):
  batch=commons[start:start+50];ids='|'.join(p['id'] for p in batch)
  def retrieve():
   params={'action':'query','pageids':ids,'prop':'categories','cllimit':'max','format':'json'}
   found={}
   for _ in range(4):
    data=http_json('https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode(params),timeout=20)
    for page in data.get('query',{}).get('pages',{}).values():
     found.setdefault(str(page['pageid']),[]).extend(c['title'] for c in page.get('categories',[]))
    continuation=data.get('continue')
    if not continuation:break
    params.update(continuation)
   return found
  categories=cache_fetch('commons-place-categories-v1|'+ids,retrieve)
  for p in batch:p['categories']=list(dict.fromkeys(p.get('categories',[])+categories.get(p['id'],[])))
 return candidates

def semantic_categories(candidate):
 return [category for category in candidate.get('categories',[]) if not re.search(r'\b(?:from|via|uploaded|taken with|photographs by|images by|files by|press photographs?|press photos?|published in)\b',category,re.I)]

def photographic_metadata(p,painting_scene=False):
 title=p.get('depiction','')
 description=p.get('alt','').removeprefix(title).strip()
 # Also inspect previously cached stock rows on every new storyboard.
 if p.get('provider') in {'pixabay','pexels'} and re.search(r'\b(?:abstract|wallpapers?|desktop backgrounds?|free backgrounds?|geometric patterns?|vector art|digital gradients?|background templates?)\b',title+' '+description,re.I):return False
 if re.search(r'\b(?:oil on canvas|artworks digital representation|paintings by|lithographs by)\b',' '.join(p.get('categories',[])),re.I):return False
 overlays=r'\b(?:added (?:text |color(?:ed)? )?(?:labels|arrows)|(?:modified|marked|overlaid) (?:the )?(?:image |photo(?:graph)? )?with (?:text |color(?:ed)? )?(?:labels|arrows))\b'
 if re.search(overlays,description+' '+p.get('creator',''),re.I):return False
 if re.search(r'\b(?:simulated (?:view|image|photo)|computer simulation|annotations?|conceptual (?:view|map|image)|compass and scale)\b',title+' '+description[:350],re.I):return False
 if re.search(r'\b(?:annotated|labeled|labelled|infographic|montage|multi.panel|before(?:[ _-]+and)?[ _-]+after)\b',title,re.I):return False
 nonphoto=r'\b(?:shows?|showing|displays?|plots?|depicts?) (?:a |an |the )?(?:spectrum|(?:light.?curve|spectral|intensity) plot|graph)\b|\b(?:inset(?: [a-z-]+){0,2} images?|series of [a-z]+ panels)\b|\[(?:top|bottom) (?:left|right)\]'
 if re.search(nonphoto,description[:950],re.I):return False
 # Match creator disclosures about this asset, including scientific archives
 # whose titles describe the subject but omit the production method.
 if re.search(r'\b(?:simulation (?:frames?|still|image)|still(?: frame)? from (?:a |an |the )?(?:planetarium show|animation|simulation)|(?:done|made|created|rendered|model(?:l)?ed) (?:in|with|using) (?:Blender|PlanetMaker|Cinema 4D|3ds Max|Maya)|procedural textures)\b',description[:950],re.I):return False
 if re.search(r'\b(?:image (?:has been |is )annotated|annotated to highlight|comparison star|(?:two|three|four) images (?:of .*? )?(?:are (?:shown|seen)|show)|multiple panels)\b',description[:750],re.I):return False
 if len(set(re.findall(r'(?:^|[.!?]\s+)\(([A-H])\)\s+[A-Z]',description[:950])))>=3:return False
 text=p.get('depiction','')+' '+p.get('alt','')+' '+p.get('creator','')+' '+' '.join(p.get('categories',[]))
 if painting_scene:
  # Keep the artwork exclusions while recognizing descriptions of a
  # person actively applying paint in a photograph.
  text=re.sub(r'\b(?:person|worker|artisan|craftsperson|artist|woman|man|potter) (?:is )?(?:hand[ -])?painting\b',' ',text,flags=re.I)
 if re.search(r'\bfig(?:ure)?[. ]+\s*\d+\b',p.get('depiction',''),re.I):return False
 return not re.search(r'\.svg\b|\b(?:logos?|wordmarks?|icons?|calendars?|scrapbooks?|advertisements?|advertising banners?|promotional graphics?|flyers?|fliers?|brochures?|signatures?|autographs?|handwriting|diagrams?|charts?|graphs?|graphique|caricatures?|cartoons?|source code|maps?|mapa|mapy|plan|карта|мапа|document|letterhead|billhead|invoice|certificate|patent|schematic|collage|montage|topographic map|drawing|illustration|woodcut|engraving|lithograph|painting|poster|computer.generated|CGI|artist[’\x27]?s? (?:impression|concept|rendering)|(?:3d|3-d|3 d) (?:render\w*|model\w*)|digital art\w*|ai.generated|wykres|schemat|rysunek|график|схема|діаграма|малюнок)\b',text,re.I)

HOSTING_PHOTO_LABELS={
 'en':'Illustrative photo · server infrastructure',
 'pl':'Zdjęcie ilustracyjne · infrastruktura serwerowa',
 'ru':'Иллюстративное фото · серверная инфраструктура',
 'uk':'Ілюстративне фото · серверна інфраструктура',
}
OBSERVATION_LABELS={
 'en':'Telescope observation',
 'pl':'Obserwacja teleskopowa',
 'ru':'Наблюдение с телескопа',
 'uk':'Спостереження телескопа',
}

def hosting_photo_context(candidate,slot):
 if not slot.get('hosting_photo') or candidate.get('provider')!='commons':return False
 title=candidate.get('depiction','')
 first=sentences(candidate.get('alt','').removeprefix(title).strip())[0]
 metadata=title+' '+first
 return bool(re.search(r'\b(?:data cent(?:er|re)s?|server (?:racks?|rooms?|cabinets?))\b',metadata,re.I))

def discover_photos(topic,lang,slots,visual_rejections=0):
 pool=dict(DISCOVERED_PHOTOS);errors=[]
 profile=slots[0].get('entity_profile',{}) if slots else {}
 aliases=list(dict.fromkeys(alias for slot in slots for alias in slot.get('topic_aliases',[])))
 photographic_example=any(slot.get('operation') for slot in slots)
 # A single English search per provider is sufficient to seed a general topic.
 stock_queries=[topic] if photo_index.supports_stock(sys.modules[__name__],profile,slots) else []
 for query in stock_queries:
  key=query.casefold().strip()
  if SEARCH_QUERIES['stock']:break
  SEARCH_QUERIES['stock'].add(key)
  try:
   for candidate in photo_search(query,lang):pool.setdefault((candidate['provider'],candidate['id']),candidate)
  except ImageServiceError:raise
  except Exception as e:
   if getattr(e,'code',None) in {429,503}:raise
   errors.append(str(e))
 # Commons supplements source-backed technical images, with a separate three-query bound.
 core_terms=list(dict.fromkeys(topic_terms(topic,lang)))
 core=' '.join(core_terms[:1])
 actions=set() if slots and slots[0].get('source_driven') else set().union(*(visual_actions(slot['text']) if slot.get('process_intent',True) else set() for slot in slots))
 labels={'heat':'furnace','shape':'forming','cool':'annealing','inspect':'inspection','production':'manufacturing'}
 queries=[((' '.join(core_terms) if action=='inspect' else core)+' '+labels[action]).strip() for action in ('cool','inspect','heat','shape','production') if action in actions][:3]
 if named_astronomical_subject(profile):
  terrain=bool(re.search(r'\b(?:planet|moon|satellite)\b',profile.get('visual_description',''),re.I))
  queries=([('incategory:"'+profile['commons_category']+'"')] if profile.get('commons_category') else [topic+' NASA'])+[topic+' rover panorama NASA',topic+' ESA photograph'] if terrain else [topic+' NASA',topic+' ESA',topic+' ESO']
 if slots and slots[0].get('source_driven') and slots[0].get('process_intent'):
  category=profile.get('commons_category')
  queries=([('incategory:"'+category+'"')] if category else [])+[topic+' machinery',' '.join(core_terms)+(' mill interior' if 'mill' in profile.get('visual_vocabulary',[]) else ' handmade')]
  stages=[(profile.get('name') or ' '.join(core_terms))+' '+STAGE_QUERIES[next(iter(scene_actions(slot['text'])))] for slot in slots if scene_actions(slot['text'])!={'production'}]
  equipment=list(dict.fromkeys(name for slot in slots for name in slot.get('process_equipment',[])))
  continuous=list(dict.fromkeys(name for slot in slots for name in continuous_process(slot)))
  specific=[topic+' '+CONTINUOUS_PROCESS[name][2] for name in continuous]
  stages=specific+equipment[:4]+stages
  actions_needed=list(dict.fromkeys(next(iter(scene_actions(slot['text']))) for slot in slots if scene_actions(slot['text'])!={'production'}))
  process_terms=slots[0].get('general_process_material') or ' '.join(core_terms)
  stages += [process_terms+' '+STAGE_QUERY_TOOLS[action][index] for index in range(2) for action in actions_needed]
  queries=list(dict.fromkeys(queries[:3]+stages))[:12]
 if named_place_subject(profile):
  name=profile['name']
  details=list(dict.fromkeys(slot.get('place_detail_query') for slot in slots if slot.get('place_detail_query')))
  queries=([name+' panorama incategory:"CC-BY-3.0"']+details+[name+' panorama incategory:"CC-BY-4.0"'])[:8]
 if named_landmark(profile):
  queries=['incategory:"'+profile['commons_category']+'"',topic+' photograph',profile['native_name']]
 if profile.get('kind')=='concept' and slots and not slots[0].get('process_intent'):
  queries=([('incategory:"'+profile['commons_category']+'"')] if profile.get('commons_category') else [])+[topic+' photograph',topic]
  if compact_object(profile):
   queries=[profile['name']+' supernova remnant Chandra',profile['name']+' X-ray image Chandra',
            profile['name']+' X-ray observatory image',*queries]
  if black_hole_subject(profile):
   queries=['black hole Chandra X-ray image','black hole Hubble observation',
            'black hole Event Horizon Telescope image','black hole X-ray binary observation',*queries]
   if any(slot.get('stellar_black_hole') for slot in slots):
    queries=['stellar-mass black hole Chandra image','black hole X-ray binary Chandra',
             'stellar remnant black hole telescope observation','black hole binary companion X-ray',*queries]
 if slots and slots[0].get('occupation_scene'):
  operations=list(dict.fromkeys(action for slot in slots for action in occupational_actions(slot['text'])))
  queries=[topic+' '+OCCUPATIONAL_ACTIONS[action][1] for action in operations]+[topic+' at work',*queries]
 if insect_subject(profile):
  details=list(dict.fromkeys(feature for slot in slots for feature in slot.get('insect_features',[])))
  queries=[topic+' '+feature for feature in details]+queries
 if volcanic_subject(profile):
  details=list(dict.fromkeys(feature for slot in slots for feature in slot.get('volcanic_features',[])))
  queries=[topic+' '+feature for feature in details]+queries
 if profile.get('kind')=='human':
  name=profile['name'];category=profile.get('commons_category') or name
  exclude=' -intitle:Caricature -intitle:graph'
  subject='haswbstatement:P180='+profile['id'] if re.fullmatch(r'Q[1-9][0-9]*',profile.get('id','')) else name+' portrait'
  queries=[subject,name+' incategory:"CC-BY-2.0"'+exclude,'intitle:"'+name+'" incategory:"CC-BY-4.0"'+exclude]
 from storyboard import query_plan
 scene_queries=query_plan(slots)
 if scene_queries:queries=list(dict.fromkeys(queries[:8 if volcanic_subject(profile) else 2]+scene_queries))[:48]
 stellar_queries=stellar_travel_queries(slots)
 commons_limit=3
 if slots and slots[0].get('occupation_scene'):commons_limit=8
 elif scene_queries:commons_limit=48
 elif slots and slots[0].get('process_intent'):commons_limit=12
 elif named_place_subject(profile) or insect_subject(profile) or volcanic_subject(profile):commons_limit=8
 elif slots and slots[0].get('source_driven') and slots[0].get('requested_shots',0)>=18:
  # Long overviews need a wider pool of separately licensed photographs.
  commons_limit=8
 if slots and slots[0].get('english_search_topic') and not (scene_queries or named_place_subject(profile) or named_astronomical_subject(profile)):
  # Search the verified article title and the original scoped research query.
  # A translated technical title alone may miss common names in image metadata.
  scoped=slots[0]['english_search_topic']
  commons_limit=max(commons_limit,5)
  keywords=' '.join(topic_terms(scoped,'en'))
  queries=list(dict.fromkeys([scoped,keywords,topic,*queries,scoped+' photograph']))[:commons_limit]
 if slots and slots[0].get('source_driven') and slots[0].get('requested_shots',0)>=18 and commons_limit==8 and not named_place_subject(profile):
  variants=[topic+' '+term for term in ('closeup','in nature','photography')]
  queries=list(dict.fromkeys(queries+[topic+' intitle:"'+topic+'"']+variants))[:commons_limit]
 if not queries:queries=list(dict.fromkeys([slot.get('visual_title') for slot in slots if slot.get('visual_title')]+[topic]+aliases))[:3]
 if stellar_queries:queries=stellar_queries[:12];commons_limit=12
 catalog_queries=list(dict.fromkeys(name for slot in slots for name in sorted(scene_astronomical_identifiers(slot))))
 periods=set().union(*(artifact_scene_centuries(slot) for slot in slots))
 dated_queries=[]
 for century in sorted(periods.intersection(range(4,22))):
  suffix={1:'st',2:'nd',3:'rd'}.get(century%10,'th') if century not in {11,12,13} else 'th'
  dated_queries.append(f'{topic} {century}{suffix} century')
 if (catalog_queries or dated_queries) and not (scene_queries or slots[0].get('process_intent')):
  queries=list(dict.fromkeys(queries[:1]+catalog_queries+dated_queries+queries[1:]))[:commons_limit]
 if slots and slots[0].get('process_intent'):
  # Leave part of the fixed budget for replacement scenes. The shared pool
  # already contains the broad results used by earlier drafts.
  commons_limit-=max(0,2-visual_rejections)
  if visual_rejections:queries=list(dict.fromkeys(visual_queries(topic,lang,slots)+queries))
 if any(slot.get('hosting_photo') for slot in slots):
  queries=['data center server racks','server room server racks',*queries]
  commons_limit+=2
 if photographic_example:
  from operational_examples import PHOTO_RULES
  queries=list(dict.fromkeys(query for slot in slots for query in PHOTO_RULES[slot['operation']][0]))
  commons_limit=max(commons_limit,len(SEARCH_QUERIES['commons'])+len(queries))
 if any(slot.get('cosmology') for slot in slots):
  from cosmology import DEEP_FIELDS
  for category in DEEP_FIELDS:
   for photo in category_photos(category):pool.setdefault((photo['provider'],photo['id']),photo)
  queries=[]
 for query in queries:
  key=query.casefold().strip()
  if key in SEARCH_QUERIES['commons'] and (pool or slots[0].get('search_unavailable')):continue
  if slots[0].get('search_unavailable'):break
  if key not in SEARCH_QUERIES['commons'] and len(SEARCH_QUERIES['commons'])>=commons_limit:continue
  SEARCH_QUERIES['commons'].add(key)
  try:
   for candidate in commons_search(query,limit=50 if profile.get('kind')=='human' or (slots and slots[0].get('source_driven')) else 20):pool.setdefault((candidate['provider'],candidate['id']),candidate)
  except Exception as e:
   if getattr(e,'code',None) in {429,503}:raise
   if isinstance(e,WikiServiceError):
    for slot in slots:slot['search_unavailable']=True
    errors.append(str(e));break
   errors.append('Commons: '+str(e))
 if not pool:raise ShotCapacityError('; '.join(errors) or 'No photo candidates found')
 DISCOVERED_PHOTOS.update(pool)
 return list(pool.values())

def photo_origin(p):
 if p.get('provider')!='commons':return (p.get('provider'),p.get('id'))
 title=re.sub(r'^File:','',p.get('depiction') or '',flags=re.I)
 title=re.sub(r'\.[a-z0-9]{2,5}$','',title,flags=re.I)
 title=re.sub(r'\b(?:edit(?:ed)?|cropped|crop|retouched|restored|enhanced|version|derivative|(?:max|high)[ -]+res(?:olution)?)\b',' ',title,flags=re.I)
 return ('commons-original',re.sub(r'[\W_]+','',title.casefold())) if title else ('commons',p.get('id'))


def photo_origins(p):
 origins={photo_origin(p)}
 # A photo and a preview of the same sequence can have different Flickr
 # identifiers and enough motion to pass the crop/resize test.
 if p.get('provider')=='commons':
  title=(p.get('depiction') or '').replace('_',' ')
  match=re.fullmatch(r'File:(?:Video\s*[-–—]\s*)?(.{24,})\s+\(\d{9,12}\)\.\w{2,5}',title,re.I)
  if match and len(set(tokens(match[1])))>=5:
   origins.add(('commons-sequence',' '.join(tokens(match[1])),(p.get('creator') or '').casefold()))
 # Commons derivatives can have unrelated filenames but retain the original
 # descriptive caption. Prefer diversity over multiple crops from that source.
 if p.get('provider')=='commons' and p.get('identity_verification'):
  description=p.get('alt','').removeprefix(p.get('depiction','')).strip()
  description=re.sub(r'\s+',' ',description).casefold()
  if len(description)>=80 and len(set(description.split()))>=10:
   origins.add(('commons-person-description',description))
 if p.get('provider')=='commons' and institutional_astronomical_photo(p):
  # Telescope archives may publish multiple crops or color mappings of one exposure.
  description=p.get('alt','').removeprefix(p.get('depiction','')).strip()
  signature=' '.join(token for token in tokens(' '.join(sentences(description)[:2])) if token not in STOP)
  if len(signature)>=100:origins.add(('commons-observation-description',signature))
  publication_id=re.search(r'\(((?:19|20)\d{2}-\d{2,4}(?:-\d{2,5})?)\)\.[a-z]+$',p.get('depiction',''),re.I)
  if publication_id:origins.add(('commons-observation-publication',publication_id.group(1)))
  release_id=re.search(r'\b((?:opo|eso|noirlab|noaoann)\d{4,})[a-z](?:\)|[ _-]|\.)',p.get('depiction',''),re.I)
  if release_id:origins.add(('commons-observation-release',release_id.group(1).casefold()))
  exposure=re.search(r'\bobtained by (.{4,100}?) in ((?:19|20)\d{2}), with (\d+) minutes? exposure in ([a-z-]+)',description,re.I)
  if exposure:
   subjects='|'.join(sorted(astronomical_identifiers(p.get('depiction',''))))
   if subjects:origins.add(('commons-observation-exposure',subjects,*[part.casefold() for part in exposure.groups()]))
 return origins

def dhash(im):
 im=ImageOps.grayscale(im).resize((9,8));p=list(im.getdata());n=0
 for y in range(8):
  for x in range(8):n=(n<<1)|(1 if p[y*9+x]>p[y*9+x+1] else 0)
 return n
def visual_actions(text):
 patterns={
  'melt':r'\b(?:melt\w*|molten|(?:roz|s)?topi\w*|(?:с|рас|пере|роз)?плав\w*)',
  'drain':r'\b(?:drain\w*|siev\w*|deckle\w*|paper mesh|paper mou?lds?|papermaking mou?lds?|wire mesh|(?:mesh|forming|wire|mould|mold|pulp) screens?\b|dewater\w*|odwad\w*|(?:od|prze)?sącz\w*|осуш\w*|обезвож\w*|зневод\w*|процідж\w*|відцідж\w*|сито\w*)',
  'press':r'\b(?:press\w*|squeez\w*|(?:s|wy)?pras\w*|(?:с|пере)?пресс\w*|(?:с|пере)?прес\w*)',
  'dry':r'\b(?:dry\w*|dried|dries|dryer\w*|(?:wy|do|po)?susz\w*|(?:вы|ви|по|під|до)?суш\w*)',
  'cut':r'\b(?:cut\w*|slit\w*|trim\w*|cię\w*|(?:раз)?рез(?:а|н)\w*|(?:роз)?різ(?:а|ьб)\w*|ріж\w*)',
  'mix':r'\b(?:mix\w*|stirr\w*|blend\w*|miesz\w*|смеш\w*|зміш\w*)',
  'heat':r'\b(?:furnace\w*|heat(?:ed|ing)|kiln\w*|topi\w*|piec\w*|плав\w*|печ(?:ь|и|і|ей|ах|ами|н\w*)\b|піч(?:чю|н\w*)?\b|нагр\w*)',
  'fire':r'\b(?:kiln(?:s|[ -]fired)?|fired in|fired at|kiln firing|wypa[lł]\w*|випал\w*|обжиг\w*|обжига\w*)\b',
  'decorate':r'\b(?:hand[ -]paint(?:ed|ing)|decorat(?:ing|ion)|glaz(?:ing|ed)|paint(?:ing|ed) (?:the|a|an|pots?|vases?|tiles?)\b|malowa\w*|szkliw\w*|розпис\w*|розмальов\w*|глазуру\w*|распис\w*|окраш\w*)',
  'shape':r'\b(?:blow(?:n|ing|pipe)?|blows|glassblow\w*|form(?:ed|ing)|mold\w*|mould\w*|shap(?:ed|ing)|wydmuch\w*|formow\w*|wyduw\w*|выдув\w*|формов\w*|видув\w*|форму(?:в|є|ю)\w*)',
  'cool':r'\b(?:cool(?:ed|ing)|anneal\w*|lehr|leer|chłodz\w*|wyżarz\w*|охлажд\w*|отжиг\w*|охолодж\w*|відпал\w*)',
  'inspect':r'\b(?:inspect\w*|quality control|quality check\w*|test(?:ed|ing)|kontrol\w*|sprawdz\w*|провер\w*|контрол\w*|перевір\w*)',
  'production':r'\b(?:factor(?:y|ies)|mill(?:ing)?|refiner\w*|manufactur\w*|\w{3,}making|production|assembly|automat\w*|machine\w*|fabryk\w*|produkc\w*|zakład\w*|завод\w*|производств\w*|виробниц\w*)'
 }
 return {key for key,pattern in patterns.items() if re.search(pattern,text or '',re.I)}
def scene_actions(text):
 actions=visual_actions(text)
 # A kiln is equipment. When a caption describes cooling or annealing in
 # one, require cooling evidence unless the caption also specifies firing.
 firing=r'\b(?:fired|firing|wypa[lł]\w*|випал\w*|обжиг\w*|обжига\w*)\b'
 if {'cool','fire'}<=actions and not re.search(firing,text,re.I):actions.remove('fire')
 # The main operation takes precedence over auxiliary heat/vacuum in a clause.
 for action in ('press','drain','cut','mix','melt','fire','dry','inspect','cool','shape','decorate','heat'):
  if action in actions:return {action}
 return {'production'}

STAGE_QUERIES={'press':'press','drain':'screen','cut':'cutting slitting','mix':'mixing raw materials','melt':'melting furnace','dry':'drying','inspect':'quality inspection','cool':'annealing','shape':'forming molding','heat':'heating','fire':'kiln firing','decorate':'decorating hand painting','production':'manufacturing'}
STAGE_QUERY_TOOLS={'drain':['mould','sieve'],'press':['pulp press','hydraulic press'],'dry':['drying sheets','drying racks'],'shape':['mould','forming'],'heat':['furnace','heating equipment'],'fire':['kiln firing','kiln loading'],'decorate':['decorating','worker painting'],'melt':['furnace','molten'],'cool':['annealing','cooling'],'inspect':['inspection','quality control'],'mix':['mixer','mixing'],'cut':['cutter','slitting'],'production':['machinery','factory']}

REEL_SLITTING=r'\b(?:slitter[ -]?rewinder|(?:reel|roll|coil|web) slitt(?:er|ing)|(?:reels?|rolls?|coils?)\b[^.!?]{0,55}\b(?:slit|slitting)|(?:slit|slitting)\b[^.!?]{0,40}\b(?:reels?|rolls?|coils?)|(?:продольн\w*|поздовжн\w*)\s+р[еі]з\w*[^.!?]{0,40}\bрулон\w*|ci[ęe]ci\w* wzdłużn\w*[^.!?]{0,40}\b(?:rol\w*|zwoj\w*))\b'
FORMING_SECTION=r'\b(?:tissue machines?|forming rolls?|wire section|сеточн\w* част\w*|сітков\w* част\w*|sekcj\w* sitow\w*)\b'
CONTINUOUS_PROCESS={
 'web forming section':(FORMING_SECTION,FORMING_SECTION+r'|\b(?:Fourdrinier|forming fabric)\b','forming section forming rolls'),
 'reel slitting':(REEL_SLITTING+r'|\bwinder section\b',REEL_SLITTING+r'|\b(?:slitting line|winder section)\b','slitter rewinder'),
}

def continuous_process(slot):
 if not slot.get('process_intent'):return ()
 return tuple(name for name,(caption,_,_) in CONTINUOUS_PROCESS.items() if re.search(caption,slot['text'],re.I))

OCCUPATIONAL_ACTIONS={
 'cut':(r'\b(?:cut(?:s|ting)?|saw(?:s|ing|ed)?|trim(?:s|ming|med)?)\b','cutting'),
 'shape':(r'\b(?:shap(?:e|es|ing|ed)|carv(?:e|es|ing|ed)|planing|turning wood)\b','shaping'),
 'measure':(r'\b(?:verif(?:y|ies|ying) dimensions|measur(?:e|es|ing|ed)|calipers?)\b','measuring'),
 'mix':(r'\b(?:mix(?:es|ing|ed)?|knead(?:s|ing|ed)?|stirr(?:ing|ed))\b','mixing'),
 'bake':(r'\b(?:bak(?:e|es|ing|ed)|putting (?:bread|trays?) in an? oven)\b','oven'),
 'assemble':(r'\b(?:assembl(?:e|es|ing|ed)|connect(?:s|ing|ed) (?:the )?parts|attach(?:es|ing|ed))\b','assembly'),
 'install':(r'\b(?:install(?:s|ing|ed|ation)?|wir(?:e|es|ing|ed))\b','installation'),
 'repair':(r'\b(?:repair(?:s|ing|ed)?|troubleshoot(?:s|ing)?|diagnos(?:e|es|ing|ed))\b','repair'),
}

def occupational_requirements(text):
 return bool(re.search(r'\b(?:qualified (?:as|to)|to practi[cs]e as|qualification\w*|apprenticeship\w*|'
                       r'certification\w*|licenses? required|licen[cs]ing requirement\w*|'
                       r'bachelor[’\']?s degree|school diploma|median (?:pay|wage)|annual salary)\b',text,re.I))

def occupational_actions(text):
 return [name for name,(pattern,_) in OCCUPATIONAL_ACTIONS.items() if re.search(pattern,text,re.I)]


def visual_competitors(topic,candidates):
 core=topic_terms(topic,'en');generic={'energy','power','system','process','technology','science','history','type','method','production','manufacturing'}
 anchors=[term for term in core if term not in generic]
 if len(anchors)<2 or any(word.endswith(('ing','ed')) for word in anchors[:-1]):return []
 head=anchors[-1];counts={};grammar=STOP|set('partial total full complete great large small closeup stunning dramatic beautiful captivating breathtaking detailed mesmerizing amazing during before after'.split())
 for candidate in candidates:
  words=re.findall(r'[a-z]+',(candidate.get('depiction') or candidate['alt']).lower());found=set()
  for index,word in enumerate(words):
   if not index or tokens(word)!=[head]:continue
   modifier=words[index-1]
   if len(modifier)>2 and modifier not in grammar and modifier not in core:found.add(modifier+' '+head)
  for phrase in found:counts[phrase]=counts.get(phrase,0)+1
 return ['A photograph of a '+phrase+'.' for phrase,count in sorted(counts.items(),key=lambda item:(-item[1],item[0])) if count>=3][:2]
def institutional_astronomical_photo(candidate):
 text=candidate.get('creator','')+' '+candidate.get('alt','')
 return candidate.get('provider')=='commons' and bool(re.search(r'\b(?:NASA|ESA|JPL|Hubble|STScI|ESO|USGS|NOIRLab|NAOJ|JAXA|ISRO|CNSA|Event Horizon Telescope Collaboration)\b',text,re.I)) and not re.search(r'\b(?:astronaut|cosmonaut|spacesuit|space suit|simulation|simulated|concept|analogue|analog|rendering)\b',candidate.get('alt',''),re.I)

def depicted_process_equipment(photo,slot):
 if not slot.get('process_equipment_descriptions'):return ''
 alt=photo.get('alt','')[:600]
 if not re.search(r'\b(?:at work|in use|operat(?:es?|ing|ed)|us(?:es|ing)|work(?:s|ing) (?:with|on)|throwing|forming|shaping)\b',alt,re.I):return ''
 words=tokens(alt)
 actions=scene_actions(slot['text'])-{'production'}
 for name,description in slot['process_equipment_descriptions'].items():
  if not actions.intersection(visual_actions(description)):continue
  label=tokens(name)
  if not label:continue
  def same(left,right):
   return left==right or min(len(left),len(right))>=6 and abs(len(left)-len(right))<=1 and left[:6]==right[:6]
  if any(all(same(a,b) for a,b in zip(label,words[start:])) for start in range(len(words)-len(label)+1)):return name
 return ''

def photo_score(p,slot,topic):
 painting_scene=bool(slot.get('process_intent') and scene_actions(slot['text'])=={'decorate'})
 if not photographic_metadata(p,painting_scene):return -1
 if photo_index.metaphorical_use(slot.get('entity_profile',{}),p):return -1
 if slot.get('detail'):
  rule=photo_index.DETAILS[slot['detail']]
  return 30 if p.get('provider')=='commons' and re.search(rule['metadata'],p.get('alt','')[:350],re.I) else -1
 if slot.get('cosmology'):
  from cosmology import observation_score
  return observation_score(p) if slot['cosmology']=='galaxies' and institutional_astronomical_photo(p) else -1
 if slot.get('stellar_scene'):
  return 20 if stellar_scene_photo(p,slot['stellar_scene']) else -1
 if slot.get('causal_question'):
  # A brand in a file title can match a phenomenon's name by spelling.
  # Exclude consumer packaging unless the definition concerns that product.
  product=r'\b(?:detergents?|laundry pods?|brand packaging|product packaging|product labels?)\b'
  metadata=p.get('depiction','')+' '+p.get('alt','')+' '+' '.join(semantic_categories(p))
  description=slot.get('entity_profile',{}).get('visual_description','')
  subject=' '.join((topic,slot.get('text',''),description))
  if re.search(product,metadata,re.I) and not re.search(product,subject,re.I):return -1
  # For water-level phenomena, require visual context beyond a matching name.
  # Commons search result pages can omit a file's product categories.
  water_level=r'\b(?:sea levels?|water levels?|tidal ranges?|storm surges?)\b'
  coast=r'\b(?:water|sea|ocean|coast\w*|shore\w*|beach\w*|estuaries|estuary|harbou?rs?|mudflats?|tidal|(?:high|low|incoming|outgoing|spring|neap) tide)\b'
  if re.search(water_level,description,re.I) and not re.search(coast,metadata,re.I):return -1
 if slot.get('operation'):
  from operational_examples import photo_score as operation_score
  return operation_score(p,slot['operation'])
 if hosting_photo_context(p,slot):return 0
 operation_metadata=p.get('depiction','')+' '+p.get('alt','')[:950]
 if any(not re.search(CONTINUOUS_PROCESS[name][1],operation_metadata,re.I) for name in continuous_process(slot)):return -1
 if slot.get('occupation_scene'):
  actions=occupational_actions(slot['text'])
  title=p.get('depiction','')
  description=p.get('alt','').removeprefix(title).strip()
  depicted=occupational_actions(title+' '+sentences(description)[0])
  if actions and not set(actions)&set(depicted):return -1
 toy_pattern=r'\b(?:toys?|toy model|playset|Spielzeug|zabawk\w*|іграш\w*|игруш\w*)\b'
 if re.search(toy_pattern,p.get('depiction') or p.get('alt',''),re.I) and not re.search(toy_pattern,topic,re.I):return -1
 periods=artifact_scene_centuries(slot)
 if periods and not periods&artifact_photo_centuries(p):return -1
 identifiers=scene_astronomical_identifiers(slot)
 if identifiers:
  observed=astronomical_identifiers(p.get('depiction','')+' '+' '.join(semantic_categories(p)))
  if not observed&identifiers:return -1
 profile=slot.get('entity_profile',{})
 if named_landmark(profile):
  if p.get('provider')!='commons' or 'Category:'+profile['commons_category'] not in p.get('categories',[]):return -1
  metadata=p.get('depiction','')+' '+p.get('alt','')[:500]
  if re.search(r'\b(?:miniatur\w*|scale models?|replicas?|makiet\w*|миниатюр\w*|мініатюр\w*|макет\w*)\b',metadata,re.I):return -1
  landmark_terms=r'\b(?:lighthouse|latarnia morska|latarn\w*|Leuchtturm|phare|fyrtårn|маяк\w*|clock tower|watchtower|wież\w* zegarow\w*)\b'
  if not re.search(landmark_terms,metadata,re.I) and not any(name and name.casefold() in metadata.casefold() for name in (profile['name'],profile.get('native_name',''))):return -1
  return 1+len(set(tokens(profile['name']))&set(tokens(metadata)))
 insect_profile=insect_subject(profile)
 insect_features=slot.get('insect_features',[])
 if insect_profile or insect_features:
  if conflicting_insect_identity(p,profile,insect_features):return -1
  if insect_profile and not insect_photo_identity(p,profile):return -1
  depicted_features=set(insect_scene_features(p.get('alt','')+' '+' '.join(semantic_categories(p))))
  if not set(insect_features)<=depicted_features:return -1
  title=p.get('depiction','')
  if 'pollination' in insect_features:
   if re.search(r'\b(?:hive|comb|frames?|honeycomb|beeswax)\b',title,re.I) and not re.search(r'\b(?:pollinating|on (?:a |the )?flower|orchard)\b',title,re.I):return -1
   if re.search(r'\b(?:queen marking|bee marked in|marking a queen)\b',p.get('alt',''),re.I):return -1
  if 'fossil' in depicted_features and 'fossil' not in insect_features and 'fossil' not in insect_scene_features(topic):return -1
 features=slot.get('volcanic_features',[])
 if volcanic_subject(profile):
  alt=p.get('alt','')
  description=alt.removeprefix(p.get('depiction','')).strip()
  data_product=(r'\b(?:false[ -]colou?r|(?:ash|tephra) plume (?:height|concentration|mass loading)|'
                r'superimposed (?:on|over|with) (?:a |the )?natural[ -]colou?r|colou?r corresponds to (?:the )?height)\b')
  if re.search(data_product,alt,re.I) or re.fullmatch(r'\d{1,4}[-/]\d{1,2}[-/]\d{1,4}\.?',description):return -1
  alien_terrain=r'\b(?:on (?:mars|venus|mercury|the moon|io|titan)|martian (?:surface|crater|volcano|landscape)|lunar (?:surface|crater)|venusian (?:surface|crater|volcano))\b'
  if re.search(alien_terrain,p.get('alt',''),re.I) and not re.search(r'\b(?:mars|venus|mercury|moon|io|titan|martian|lunar|venusian)\b',topic,re.I):return -1
  material_sample=r'\b(?:volcan(?:o|ic) stones?|volcanic rock specimens?|volcanic rock samples?)\b'
  if not features and re.search(material_sample,p.get('alt',''),re.I) and not re.search(material_sample,topic,re.I):return -1
 if features:
  alt=p.get('alt','')
  direct_features=set(features)&{'eruption','explosive eruption'}
  if direct_features:
   title=p.get('depiction','')
   description=alt.removeprefix(title).strip()
   scene=' '.join((title,sentences(description)[0]))
   if not direct_features<=set(volcanic_features(scene)):return -1
  observed=volcanic_features(alt+' '+' '.join(semantic_categories(p)))
  if not set(features).intersection(observed):return -1
 if slot.get('visual_target'):
  target=slot['visual_target']
  if named_astronomical_subject({'kind':target.get('kind'),'visual_description':target.get('description','')}) and not institutional_astronomical_photo(p):return -1
  from storyboard import target_score
  return target_score(p,slot,sys.modules[__name__])
 if compact_object(profile):return 18 if compact_object_observation(p,slot) else -1
 if black_hole_subject(profile):return 18 if black_hole_observation(p,slot.get('stellar_black_hole')) else -1
 if named_place_subject(profile):
  if not place_identity(p,profile):return -1
  # A dated archival event does not illustrate today's city. Restrict
  # historical images to matching dates.
  title=p.get('depiction','')
  dated=set(re.findall(r'(?<!\d)(?:18\d\d|19[0-7]\d)(?!\d)',title))
  if dated and not any(year in slot['text'] for year in dated):return -1
  if re.search(r'\b(?:after the war|wartime|postwar|during the war|marching|defilada|pochód)\b',p.get('alt','')[:250],re.I):return -1
  detail=slot.get('place_detail_query')
  features=slot.get('place_features',[])
  if not features and detail and p.get('query')!=detail:return -1
  if features and not set(features)<=set(place_scene_features(p.get('alt','')+' '+' '.join(semantic_categories(p)))):return -1
  overview=bool(re.search(r'\b(?:skyline|panorama|aerial|from above|z lotu ptaka)\b',p.get('alt','')[:250],re.I))
  return 2*len(set(tokens(slot['text']+' '+slot.get('visual_title','')))&set(tokens(p.get('alt',''))))+(.5 if p['height']>=p['width'] else 0)+3*overview
 if named_astronomical_subject(profile):
  if re.search(r'\b(?:with labels|fig(?:ure)?[ _.-]?\d+|satellite montage|comparison|multi.frame|size comparison|spectrogram|annotations?|arrows? point)\b',p.get('depiction','')+' '+p.get('alt','')[:300],re.I):return -1
  if p.get('provider')!='commons':return -1
  if not re.search(r'\b(?:NASA|ESA|JPL|Hubble|STScI|ESO|USGS|NOIRLab|NAOJ|JAXA|ISRO|CNSA)\b',p.get('creator','')+' '+p.get('alt',''),re.I):return -1
  if re.search(r'\b(?:astronaut|cosmonaut|spacesuit|space suit|simulation|simulated|concept|analogue|analog|rendering)\b',p.get('alt',''),re.I):return -1
 if slot.get('entity_profile',{}).get('kind')=='human':
  if re.search(r'\b(?:signature|autograph|letter|document|certificate|poster|propaganda|graffiti|mural|banner|caricature|billboard|stamp|statue|bust|sculpture)\b',p.get('depiction') or p['alt'],re.I):return -1
  return (20+(10 if re.search(r'portrait|cropped',p['alt'],re.I) else 0)+(3 if p['height']>=p['width'] else 0)) if p.get('identity_verification',{}).get('entity_id')==slot['entity_profile']['id'] else -1
 depiction=p.get('depiction') or p['alt']
 if slot.get('process_intent'):depiction+=' '+' '.join(semantic_categories(p))
 terms=set(tokens(topic+' '+slot['text']+' '+slot.get('visual_title','')));meta=set(tokens(depiction))
 for word in list(meta):
  if len(word)>8 and word.endswith('making'):meta.add(word[:-6])
 process_topic=bool(slot.get('process_intent') or manufacturing_intent(topic))
 equipment=depicted_process_equipment(p,slot) if process_topic else ''
 anchors=set(topic_terms(topic,'en'))-{'energy','power','system','process','technology','science','history','type','method','production','manufacturing'}
 material=slot.get('general_process_material','')
 if process_topic and anchors and not anchors&meta and material not in meta and not (equipment and slot.get('general_process_subject')):return -1
 if not process_topic and anchors:
  concept=slot.get('source_driven') and slot.get('entity_profile',{}).get('kind')=='concept'
  supported_concept=concept and bool(meta&set(slot['entity_profile'].get('visual_vocabulary',[])))
  names=[topic]+slot.get('topic_aliases',[])
  groups=[set(topic_terms(name,'en'))-{'energy','power','system','process','technology','science','history','type','method','production','manufacturing'} for name in names]
  category_identity=concept and any(group and group<=set(tokens(category)) for category in semantic_categories(p) for group in groups)
  if named_astronomical_subject(profile) and institutional_gallery_photo(p,profile):category_identity=True
  if not any(group and group<=meta for group in groups) and not supported_concept and not category_identity and not insect_profile:return -1
 if not process_topic and not slot.get('source_driven') and p.get('provider')=='pixabay' and len(anchors)>1 and not any(group and group<=set(tokens(tag)) for group in groups for tag in depiction.split(',')):return -1
 if p.get('provider') in {'pixabay','pexels'} and not process_topic and anchors and not any(group and group<=meta for group in groups):return -1
 if p.get('provider') in {'pixabay','pexels'} and re.search(r'\b(?:fantasy|sci[ -]?fi|digital art|3d render|ai[ -]generated)\b',depiction,re.I):return -1
 work_context=r'\b(?:factor(?:y|ies)|mill(?:ing)?|refiner\w*|manufactur\w*|production|assembly|machine\w*|workshop|artisan\w*|craftsman|glassblow\w*|furnace\w*|kiln\w*|industrial|anneal\w*|lehr|leer|oven|inspection box|final inspection|glass works|laborator\w*|\w{3,}making|handmade|bakery|kitchen|brewery|fabryk\w*|warsztat\w*|завод\w*|цех\w*|мастерск\w*|майстер\w*|виробниц\w*)'
 if process_topic and not equipment and not re.search(work_context,depiction,re.I) and not (visual_actions(depiction+' '+p.get('alt','')[:300])-{'production'}):return -1
 if process_topic:
  if re.search(r'press.conference|news.conference|press[ _-]photo(?:graph)?|publicity[ _-]photo',depiction,re.I) and not re.search(r'press.conference|news.conference',topic,re.I):return -1
  food=r'\b(?:food|rice paper|rice flour|spring rolls?|edible|pancakes?|tortillas?|noodles?|chocolate|cakes?|bread|potato)\b'
  if re.search(food,p.get('alt','')+' '+' '.join(p.get('categories',[])),re.I) and not re.search(food,topic,re.I):return -1
  uses=set(re.findall(r'\b(?:printing press|letter press|letterpress|paper printing|book printing|printing machine|dressmaking|origami|wrapping|writing|drawing|typewriter|paper bags|paper sacks)\b',depiction,re.I))
  if painting_scene:uses={use for use in uses if use.casefold() not in {'writing','drawing'}}
  if any(use.casefold() not in topic.casefold() for use in uses):return -1
  compounds=[word[:-6] for word in meta if len(word)>8 and word.endswith('making')]
  if compounds and not any(root in anchors for root in compounds):return -1
 if not process_topic:
  qualifiers={term for term in tokens(slot.get('visual_title','')) if term not in tokens(topic) and term.isalpha() and len(term)>=3}-{'energy','power','system','plant','factory','production','manufacturing','process','industry','technology','list','century'}
  if qualifiers and not qualifiers&meta:return -1
 required=scene_actions(slot['text']) if process_topic else set()
 action_description=(p.get('alt','').removeprefix(p.get('depiction','')) or '')[:300]
 action_metadata=depiction+' '+action_description
 if 'fire' in required and re.search(r'\b(?:excavat\w*|archaeolog\w*|ruins?|abandoned|disused)\b',action_metadata,re.I):return -1
 if 'decorate' in required and re.search(r'\b(?:tile cutters?|tile saws?|cutting saws?)\b',action_metadata,re.I):return -1
 if 'press' in required:
  wet_material=r'\b(?:wet|water|damp|moist|dewater\w*|wilgo\w*|mokr\w*|wod\w*|вод\w*|волог\w*|мокр\w*|влаг\w*)\b'
  dry_packing=r'\b(?:baling|baling press|baled|packed(?: in)? bales|scrap paper|waste paper|scrap metal|salvage drive|makulatur\w*|макулатур\w*|пресування відходів)\b'
  if re.search(wet_material,slot['text'],re.I) and re.search(dry_packing,action_metadata,re.I) and not re.search(wet_material,action_metadata,re.I):return -1
 if 'dry' in required:
  # A photo of handling an already dried item does not show the drying step.
  action_metadata=re.sub(r'\b(?:after (?:the )?drying|already dried|dry (?:paper|sheets?|cardboard|fibres?|fibers?))\b',' ',action_metadata,flags=re.I)
 depicted=visual_actions(action_metadata)
 if equipment:depicted.update(required-{'production'})
 specific=required-{'production'}
 if specific and not specific&depicted:return -1
 if specific and re.search(r'\b(?:exterior|outside|panorama|skyline)\b',depiction,re.I):return -1
 if required and not required&depicted and 'production' not in depicted:return -1
 previous_match=slot.get('previous_scene_key') in p.get('previous_scene_keys',[])
 return 2*len(terms&meta)+.8*len(set(tokens(topic))&meta)+8*len(required&depicted)+(5 if p.get('article_media_revision') else 0)+(6 if slot.get('visual_title') and slot['visual_title'].casefold()==p.get('query','').casefold() else 0)+(.5 if p['height']>=p['width'] else 0)+(40 if previous_match else 0)
def scene_photo_score(candidate,slot,topic):
 if slot.get('visual_target_optional'):
  return max((photo_score(candidate,{**slot,'visual_target':target},topic) for target in slot.get('visual_targets',[])),default=-1)
 return photo_score(candidate,slot,topic)
PIXEL_VERIFIER=None
def get_pixel_verifier():
 global PIXEL_VERIFIER
 if PIXEL_VERIFIER is None:PIXEL_VERIFIER=VisualVerifier()
 return PIXEL_VERIFIER

def release_pixel_verifier():
 global PIXEL_VERIFIER
 if PIXEL_VERIFIER is None:return
 PIXEL_VERIFIER=None
 import gc
 gc.collect()
 # Return free ONNX allocator pages before the separate alignment worker
 # loads its speech model on the same host.
 from ctypes import CDLL
 trim=getattr(CDLL(None),'malloc_trim',None)
 if trim is not None:trim(0)
def pixel_check(raw,topic,slot,candidate=None):
 if slot.get('detail'):
  rule=photo_index.DETAILS[slot['detail']]
  return get_pixel_verifier().check(raw,rule['subject'],set(),'',[],topic,
   extra_positives=[rule['positive']],extra_negatives=[rule['negative']])
 if slot.get('cosmology')=='galaxies':
  return get_pixel_verifier().check(raw,'a deep field telescope photograph of distant galaxies',set(),'',[],topic,
   extra_positives=['Many galaxies of different sizes in a dark star field observed by a space telescope.','Hubble Space Telescope image of a cluster of distant galaxies.'],
   extra_negatives=['A diagram, simulated image, labelled chart or graphic with text.','A photo of telescope hardware.','An explosion or fireworks on Earth.'])
 if slot.get('stellar_scene'):
  scene=slot['stellar_scene']
  if scene['kind'] in {'star field','star observation'}:
   return get_pixel_verifier().check(raw,'a telescope observation of stars in the night sky',set(),'',[],topic,
    extra_positives=['A telescope photograph of bright stars as point sources on a dark background.','An astronomical survey image of a star field.'],
    extra_negatives=['A telescope or an observatory building photographed from the ground.','A chart, labelled map, simulated planet or computer illustration.'])
  return get_pixel_verifier().check(raw,'a documentary photograph of a real spacecraft under assembly or test',set(),'',[],topic,
   extra_positives=['A photograph of a space probe being inspected by technicians.','A real spacecraft with its electronics and antenna in a laboratory clean room.'],
   extra_negatives=['A spacecraft concept illustration, miniature, or museum replica.','An empty laboratory or a scientist with no spacecraft visible.'])
 if slot.get('operation'):
  from operational_examples import PHOTO_RULES
  action=PHOTO_RULES[slot['operation']][2]
  return get_pixel_verifier().check(raw,action,set(),'',[],topic,
   extra_positives=['A documentary photograph of '+action+'.'],
   extra_negatives=['A person at a generic office desk with a laptop.','A logo, diagram or packaging graphic.','A city street or exterior with no visible checkout equipment.'])
 if candidate and hosting_photo_context(candidate,slot):
  return get_pixel_verifier().check(raw,'a photograph of physical server racks in a data center',set(),'',[],topic,
   extra_positives=['Photograph of rows of computer servers in a server room.'],
   extra_negatives=['A computer illustration, map, or diagram.','An empty corridor, an office library or shelves with no servers.'])
 if slot.get('visual_target'):
  target=slot['visual_target'];intent=target.get('intent',{});display_name=target['name']
  if len(display_name)<3 and target.get('anchor','').isascii() and len(target.get('anchor',''))>=3:display_name=target['anchor']
  subject=display_name+' — '+intent.get('visual',target.get('description',''))
  negatives=intent.get('negative_descriptions',[])+['A close-up portrait photograph of a person with no visible scene object.','A screenshot of a website, app interface or social media profile.','A standalone corporate logo or wordmark on a plain background.','A generic photograph of people at an unrelated meeting.','A flat digital advertisement or promotional text banner.']
  positives=['A photograph of '+display_name+' '+obj+'.' for obj in intent.get('visual_objects',[])[:3]]
  audit=get_pixel_verifier().check(raw,subject,set(),'',[],topic,extra_negatives=negatives,extra_positives=positives)
  if intent.get('name')=='person event':
   human=get_pixel_verifier().check_person(raw,(candidate or {}).get('identity_verification') or {})
   audit['human_content_verification']=human; audit['passed']=audit['passed'] and human['passed']
  if intent.get('name')=='family group':
   # A famous surname must not make a solo portrait or distant crowd a family scene.
   group=get_pixel_verifier().check(raw,'members of a family photographed together',set(),extra_positives=['A photograph of a family posing together.','A photograph of parents with their children.','A photograph of several family members walking together.'],extra_negatives=['A photograph of a man standing alone.','A photograph of a woman standing alone.','A photograph of only one person.','A wide view of a large crowd at a rally.'])
   audit['family_group_verification']=group;audit['passed']=audit['passed'] and group['passed']
  audit['scene_target']=target;return audit

 if slot.get('entity_profile',{}).get('kind')=='human':
  identity=(candidate or {}).get('identity_verification') or {}
  if identity.get('entity_id')!=slot['entity_profile']['id']:raise ValueError('portrait lacks source-backed subject identity')
  audit=get_pixel_verifier().check_person(raw,identity,slot['entity_profile'].get('visual_description',''))
  audit['identity_verification']=identity;return audit
 if slot.get('source_driven'):
  profile=slot.get('entity_profile',{})
  if candidate and black_hole_subject(profile) and black_hole_observation(candidate):
   return get_pixel_verifier().check(raw,'a telescope observation of a black hole and its astronomical surroundings',set(),'',[],topic,
     extra_positives=['An astronomical image of luminous matter surrounding a black hole.','A telescope image of a galaxy or an X-ray source containing a black hole.'],
     extra_negatives=['A computer simulation of a black hole.','A labelled graph, diagram or photographic view of a telescope instrument.'])
  if candidate and compact_object_observation(candidate,slot):
   return get_pixel_verifier().check(raw,'an astronomical telescope observation of a compact stellar object and its surroundings',set(),'',[],topic,
     extra_positives=['An X-ray telescope image of a glowing supernova remnant or pulsar nebula.','A telescope photograph of a point source amid bright interstellar gas.'],
     extra_negatives=['A telescope instrument photographed on Earth.','A labeled graph, chart, diagram, CGI star or illustration.'])
  if named_landmark(profile):
   name=profile['name']
   return get_pixel_verifier().check(raw,name+' — '+profile['visual_description'],set(),'',[],topic,
     extra_positives=['A photograph clearly showing '+name+'.'],
     extra_negatives=['A wide view of a harbor without a visible landmark.','An unrelated skyline, street or landscape.'])
  if volcanic_subject(profile):
   features=slot.get('volcanic_features',[])
   if features:
    subject=VOLCANIC_FEATURES[features[0]][1]
    positives=['A photograph of '+VOLCANIC_FEATURES[feature][1]+'.' for feature in features]
    negatives=['A quiet mountain panorama with no volcanic activity.','A town, storefront, or street sharing a volcano name.'] if 'crater' not in features else ['A town, storefront, or street sharing a volcano name.']
    if 'explosive eruption' in features:negatives.append('A quiet stream of glowing lava with no ash plume.')
   else:
    subject='a volcano in a natural landscape'
    positives=['A photograph of a volcanic cone rising above the surrounding landscape.','A natural volcanic crater or a volcanic eruption.']
    negatives=['A photograph of a town or storefront sharing a volcano name.']
   return get_pixel_verifier().check(raw,subject,set(),'',[],topic,extra_positives=positives,extra_negatives=negatives)
  features=slot.get('place_features') or slot.get('insect_features')
  if features:
   if slot.get('insect_features')==['pollination']:
    name=profile['name']
    return get_pixel_verifier().check(raw,name+' collecting nectar on a flower',set(),'',[],topic,
      extra_positives=['A close photograph of a '+name+' carrying pollen and feeding on a flower.','A '+name+' pollinating the center of a flower.'],
      extra_negatives=['An insect walking on the ground or on wood.','A flower with no insect on it.','A fly with large compound eyes hovering near a flower.'])
   if 'predation' in slot.get('insect_features',[]):
    name=profile['name']
    return get_pixel_verifier().check(raw,'a predator holding a '+name+' as prey',set(),'',[],topic,
      extra_positives=['A spider holding a '+name+' in its legs.','A bird holding a '+name+' in its beak.'],
      extra_negatives=['A single insect feeding on a flower with no predator nearby.','A beehive or a group of bees on a honeycomb.'])
   feature=' and '.join(features)
   subject=profile['name']+' — '+feature
   return get_pixel_verifier().check(raw,subject,set(),'',[],topic,
     extra_positives=['A photograph of the '+feature+' in '+profile['name']+'.'],
     extra_negatives=['A generic photograph of '+profile['name']+' without visible evidence of '+feature+'.'])
  if named_astronomical_subject(profile):
   name=profile['name']
   positive=['A photograph of '+name+' in space.']
   if re.search(r'\b(?:planet|moon|satellite)\b',profile.get('visual_description',''),re.I):
    positive+=['A photograph of the rocky surface of '+name+' taken by a rover.','An orbital photograph of the surface of '+name+'.']
   return get_pixel_verifier().check(raw,name,set(),'',[],name,extra_positives=positive,extra_negatives=['A photograph of a spacecraft being built in a laboratory.','A person wearing an astronaut costume on Earth.','A collage of multiple labeled satellite images.','A topographic map with a color legend.','A small irregular moon or asteroid above a planet.','An artists concept or simulated view of a planet.'])
  if slot.get('occupation_scene'):
   subject=profile['name']
   actions=occupational_actions(slot['text'])
   positive=['A photograph of '+subject.lower()+' '+OCCUPATIONAL_ACTIONS[action][1]+' at work.' for action in actions]
   return get_pixel_verifier().check(raw,subject,set(),slot['text'],[],topic,extra_positives=positive,
      extra_negatives=['Unused tools on a table.','A portrait in work clothes without the person performing a task.'])
  if slot.get('process_intent'):
   actions=scene_actions(slot['text'])
   subject=slot.get('general_process_material') if actions&{'fire','decorate'} else ''
   subject=subject or ' '.join(dict.fromkeys(topic_terms(topic,'en'))) or topic
   equipment=depicted_process_equipment(candidate or {},slot)
   positives=['A photograph of someone operating a '+equipment+' during manufacturing.'] if equipment else []
   negatives=['A typewriter, office printer or a person wrapping a parcel.']
   if 'decorate' not in actions:negatives.insert(0,'A person writing or drawing on finished '+subject+'.')
   if equipment:negatives.append('An idle '+equipment+' displayed without anyone using it.')
   return get_pixel_verifier().check(raw,subject,actions,slot['text'] if slot.get('language')=='en' else '',slot.get('visual_competitors',[]),topic,extra_negatives=negatives,extra_positives=positives)
  visual_subject=slot.get('visual_title') or topic
  description=profile.get('visual_description','') if visual_subject.casefold() in {profile.get('name','').casefold(),topic.casefold()} else ''
  subject=visual_subject+(' — '+description if description else '')
  extras=['A wide landscape photograph of a flower garden.'] if re.search(r'\binsects?\b',profile.get('visual_description',''),re.I) else []
  plain_subject=['A photograph of '+visual_subject+'.'] if description and profile.get('kind')=='concept' else []
  return get_pixel_verifier().check(raw,subject,set(),'',slot.get('visual_competitors',[]),topic,extra_negatives=extras,extra_positives=plain_subject)
 visual_subject=(slot.get('visual_title') or topic) if not slot.get('process_intent',True) else topic
 subject=' '.join(dict.fromkeys(topic_terms(visual_subject,'en')))
 return get_pixel_verifier().check(raw,subject or topic,visual_actions(slot['text']) if slot.get('process_intent',True) else set(),slot['text'] if slot.get('language','en')=='en' else '',slot.get('visual_competitors',[]),topic)

def photo_audit_context(topic,slot):
 target=slot.get('visual_target') or {};profile=slot.get('entity_profile',{})
 context={'topic':topic,'target':{key:target.get(key) for key in ('id','name','anchor','description','intent')},
          'profile':{key:profile.get(key) for key in ('id','kind','name','visual_description')},
          'visual_title':slot.get('visual_title'),'competitors':slot.get('visual_competitors',[]),
          'source_driven':slot.get('source_driven'),'process_intent':slot.get('process_intent'),'language':slot.get('language'),
          'features':{key:slot.get(key) for key in ('place_features','insect_features','volcanic_features')}}
 if not target and (slot.get('process_intent') or not slot.get('source_driven')):context['caption']=slot['text']
 if slot.get('occupation_scene'):context['occupation_caption']=slot['text']
 if slot.get('process_equipment_descriptions'):context['process_equipment']=slot['process_equipment_descriptions']
 if slot.get('detail'):context['detail']=slot['detail']
 if slot.get('hosting_photo'):context['hosting_photo']=True
 if slot.get('operation'):context['operation']=slot['operation']
 if slot.get('cosmology'):context['cosmology']=slot['cosmology']
 if slot.get('stellar_scene'):context['stellar_scene']=slot['stellar_scene']
 if slot.get('general_process_material'):context['process_material']=slot['general_process_material']
 return hashlib.sha256(json.dumps(context,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def allocate_photos(candidates,slots,topic,shot_count=None,scene_slots=None,edges=None,allow_partial=False):
 # Assign the entire storyboard before downloads, preserving scarce assets for scenes that need them.
 if edges is None:
  choices=scene_slots if scene_slots is not None else [slots[beat] for beat in shot_beats(shot_count if shot_count is not None else len(slots)*2,len(slots))]
  edges=[]
  for slot in choices:
   scored=[(scene_photo_score(candidate,slot,topic),index) for index,candidate in enumerate(candidates)]
   edges.append([index for score,index in sorted(scored,key=lambda entry:-entry[0]) if score>=0])
 owner={}
 def assign(scene,seen):
  # Take an available match before displacing an earlier scene's best photo.
  for candidate in edges[scene]:
   if candidate not in seen and candidate not in owner:
    owner[candidate]=scene;return True
  for candidate in edges[scene]:
   if candidate in seen:continue
   seen.add(candidate)
   if assign(owner[candidate],seen):owner[candidate]=scene;return True
  return False
 for scene in sorted(range(len(edges)),key=lambda index:len(edges[index])):
  if not assign(scene,set()) and not allow_partial:
   from storyboard import SceneUnavailable
   raise SceneUnavailable(scene_slots[scene] if scene_slots else slots[shot_beats(len(edges),len(slots))[scene]],'not enough scene-matched images for the storyboard; shot '+str(scene+1))
 allocated=[None]*len(edges)
 for candidate,scene in owner.items():allocated[scene]=candidates[candidate]
 return allocated

def rank_storyboard_photos(candidates,scene_slots,beat_for_shot,topic):
 # The same caption and target often span several shots. Score each pair once.
 def portrait_priority(candidate):
  width,height=candidate.get('width') or 0,candidate.get('height') or 0
  # Rank portrait subjects by the area they can occupy without a crop.
  return min(width*1920/(height*1080),height*1080/(width*1920)) if width>0 and height>0 else 0
 portraits=[portrait_priority(candidate) for candidate in candidates]
 def order(index,score):return (-score,-portraits[index],index)
 scores={};shot_options=[];edges=[]
 for slot,beat in zip(scene_slots,beat_for_shot):
  choices=[slot]
  if slot.get('visual_target_optional'):
   choices.extend({**slot,'visual_target':target} for target in slot['visual_targets'] if target['id']!=slot['visual_target']['id'])
  options=[];eligible={}
  for choice in choices:
   key=(beat,(choice.get('visual_target') or {}).get('id'),choice.get('detail'))
   if key not in scores:
    scored={index:score for index,candidate in enumerate(candidates) if (score:=photo_score(candidate,choice,topic))>=0}
    scores[key]=(scored,sorted(scored,key=lambda index:order(index,scored[index])))
   scored,ranked=scores[key]
   options.append((choice,ranked))
   for index,score in scored.items():eligible[index]=max(score,eligible.get(index,-1))
  shot_options.append(options)
  edges.append(sorted(eligible,key=lambda index:order(index,eligible[index])))
 return shot_options,edges

def font(size,bold=False):
 paths=['/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if bold else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf','/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf']
 for p in paths:
  try:return ImageFont.truetype(p,size)
  except OSError:pass
 return ImageFont.load_default()
def wrap(text,face,width=916):
 lines=[];cur=''
 for word in text.split():
  candidate=(cur+' '+word).strip()
  if cur and face.getlength(candidate)>width:lines.append(cur);cur=''
  if face.getlength(word)>width:
   if cur:lines.append(cur);cur=''
   for char in word:
    if cur and face.getlength(cur+char)>width:lines.append(cur);cur=''
    cur+=char
  else:cur=(cur+' '+word).strip()
 if cur:lines.append(cur)
 return lines
def make_card(raw,caption,dest,credit=None,position=None):
 credit=credit or {}
 with Image.open(raw) as src:
  im=ImageOps.exif_transpose(src).convert('RGB')
 if min(im.size)<320:raise ValueError('photo resolution too small')
 bg=Image.new('RGB',(1080,1920),'#080e19')
 d=ImageDraw.Draw(bg)
 for size in range(60,25,-2):
  face=font(size,True);lines=wrap(caption,face,906);line_height=size+13
  if len(lines)*line_height<=336:break
 else:raise ValueError('complete caption cannot fit in the readable caption area')
 caption_top=1540-len(lines)*line_height//2
 bottom=min(1360,caption_top-52)
 top=168
 fg=ImageOps.contain(im,(1080,bottom-top),method=Image.Resampling.LANCZOS)
 bg.paste(fg,((1080-fg.width)//2,top+(bottom-top-fg.height)//2))
 if position:
  index,count=position
  d.text((1014,103),f'{index:02} / {count:02}',font=font(29,True),anchor='rm',fill='#a5b4c8')
  for i in range(count):
   start=65+i*950/count
   d.rectangle((start,49,start+950/count-7,54),fill='#82e2d4' if i<index else '#273748')
 title=credit.get('context_label') or credit.get('article_title','').removesuffix(' — Wikidata')
 if title:
  title=' '.join(title.replace(chr(0x301),'').split())
  head=font(30,True)
  if head.getlength(title)>790:
   while title and head.getlength(title+'…')>790:title=title[:-1]
   title=title.rstrip()+'…'
  d.text((65,103),title,font=head,anchor='lm',fill='#82e2d4')
 for i,line in enumerate(lines):
  d.text((540,caption_top+line_height*(i+.5)),line,anchor='mm',font=face,fill='#f7f9ff')
 # Compact on-frame credit. Full author strings, source URLs, licenses and
 # modification notices are preserved verbatim in MP4 and companion credits.
 if credit.get('provider') in {'pexels','pixabay'}:
  attribution=credit['creator']+'   /   '+credit['provider'].title()
 elif credit.get('provider')=='commons':
  author=' '.join(credit['creator'].split())
  if font(21).getlength(author)>620:author='Wikimedia Commons · #'+credit.get('id','')
  attribution=author+'   /   '+credit['license']
 else:attribution='Universal Video Factory   /   CC BY-SA 4.0'
 for i,line in enumerate(wrap(attribution,font(21),940)):
  d.text((540,1768+i*26),line,font=font(21),anchor='mm',fill='#b1c0d0')
 d.text((540,1842),'Studio · CC BY-SA 4.0    ·    Photo licenses in MP4 metadata',font=font(20),fill='#8b9eb6',anchor='mm')
 bg.save(dest,'JPEG',quality=92,optimize=True,subsampling=0)

class ImageServiceError(RuntimeError):
 def __init__(self,status,url=''):
  host=urllib.parse.urlparse(url or '').hostname
  description='Image service'+(' ('+host+')' if host else '')+' returned HTTP '+str(status)
  super().__init__(description)
  self.status=status

IMAGE_SERVICE_RETRIES=0
def download_photo(c,dest):
 def fetch(url):
  parsed=urllib.parse.urlparse(url);host=(parsed.hostname or '').lower()
  if parsed.scheme!='https' or not(host in {'images.pexels.com','pixabay.com'} or host.endswith('.pixabay.com') or host in {'upload.wikimedia.org','thumb.wikimedia.org'}):raise ValueError('photo host not allowed')
  pace_wikimedia_request(host)
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'UniversalShortFactory/1.0 (https://studio.hodor.com.pl/; educational video research)'}),timeout=25) as response:
   data=response.read(20_000_001);content_type=response.headers.get('Content-Type','').split(';')[0].lower()
  if len(data)>20_000_000 or content_type not in {'image/jpeg','image/png','image/webp'}:raise ValueError('photo payload invalid')
  return data
 try:data=fetch(c['url'])
 except urllib.error.HTTPError as error:
  # The original is the same licensed Commons file, not a replacement image.
  original=c.get('original_url')
  usable=original and original!=c['url'] and 0<c.get('original_size',0)<=8_000_000 and 0<c.get('original_pixels',0)<=20_000_000
  if error.code==503 and usable:
   error.close()
   try:data=fetch(original)
   except urllib.error.HTTPError as second:
    if second.code in {429,503}:raise ImageServiceError(second.code,second.url) from second
    raise
  elif error.code in {429,503}:raise ImageServiceError(error.code,error.url) from error
  else:raise
 Path(dest).write_bytes(data)
 with Image.open(dest) as image:image.verify()

SELECTED_VOICES={'en':('en-US','en-US-Chirp3-HD-Algenib'),'pl':('pl-PL','pl-PL-Chirp3-HD-Enceladus'),'ru':('ru-RU','ru-RU-Wavenet-D'),'uk':('uk-UA','uk-UA-Chirp3-HD-Enceladus')}
def selected_voice_request(lang,text):
 locale,voice=SELECTED_VOICES[lang]
 text=spoken_form(text,lang)
 return {'input':{'text':text},'voice':{'languageCode':locale,'name':voice},'audioConfig':{'audioEncoding':'MP3'}}
GOOGLE_STATUS_LOCK=threading.Lock()
def google_connection_status(force=False):
 path=ROOT/'google-connection-status.json'
 with GOOGLE_STATUS_LOCK:
  try:
   saved=json.loads(path.read_text())
   if time.time()-saved.get('checked_at',0)<(5 if force else 60):return saved
  except (OSError,ValueError,TypeError):pass
  result={'ready':False,'code':'GOOGLE_UNAVAILABLE','message':'The Google voice connection is unavailable. Check the connection again.','reconnect_url':'https://publisher.hodor.com.pl/home/credentials'}
  project=(SETTINGS.get('free_tier_proof') or {}).get('project_id')
  try:
   payload={'provider':'google_metadata','request':{'operation':'billing','body':{'project_id':project}}}
   request=urllib.request.Request('http://ai-short-form-n8n:5678/webhook/factory-v3-internal-provider',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','X-Factory-V3-Broker':SETTINGS['broker_token']})
   with urllib.request.urlopen(request,timeout=8) as response:receipt=json.loads(response.read(1000000))
   result['gateway_execution_id']=receipt.get('gateway_execution_id')
   if receipt.get('error_reason')=='OAUTH_GRANT_REJECTED':
    result.update(code='GOOGLE_RECONNECT_REQUIRED',message='Reconnect Google account to restore narration.')
   elif receipt.get('error_reason')=='ACCESS_TOKEN_SCOPE_INSUFFICIENT':
    result.update(code='GOOGLE_RECONNECT_REQUIRED',message='Reconnect Google account with the required Cloud access.')
   elif isinstance(receipt.get('status'),int) and 200<=receipt['status']<300:
    result.update(ready=True,code='READY',message='')
  except (OSError,ValueError,TypeError):pass
  result['checked_at']=time.time()
  draft=path.with_suffix('.tmp');draft.write_text(json.dumps(result));draft.replace(path)
  return result

def voice_cache_path(voice,digest):
 return ROOT/'cache'/(hashlib.sha256(('selected-voice-audio-v1|'+voice+'|'+digest).encode()).hexdigest()+'.json')

def cached_native_voice(voice,digest):
 cache=voice_cache_path(voice,digest)
 try:
  stat=cache.stat()
  if time.time()-stat.st_mtime>=86400 or stat.st_size>=10_000_000:return None
  saved=json.loads(cache.read_text());audit=saved.get('audit',{});audio=base64.b64decode(saved.get('audio_base64',''),validate=True)
  if audio and audit.get('voice')==voice and audit.get('text_sha256')==digest and audit.get('audio_sha256')==hashlib.sha256(audio).hexdigest():
   return audio,audit
 except (OSError,ValueError,TypeError,AttributeError):pass
 return None

# Local ceiling remains below the Google free allowance even if a ledger
# setting is raised accidentally. Both checks use the same locked SQL row.
VOICE_CEILINGS={'chirp3_hd':900_000,'wavenet':3_600_000}

def check_voice_allowance(cur,sku,quantity):
 if sku not in VOICE_CEILINGS or quantity<=0:raise ValueError('Unknown free voice allowance')
 cur.execute("""SELECT enabled,free_limit,internal_limit FROM factory.provider_budget_limits
                WHERE provider='google_cloud_tts' AND sku_family=%s AND usage_unit='characters' FOR UPDATE""",(sku,))
 row=cur.fetchone()
 if not row or not row[0] or not row[1] or not row[2]:
  raise ValueError('Free voice allowance unavailable. No synthesis request sent.')
 cap=min(VOICE_CEILINGS[sku],row[1]*9//10,row[2])
 cur.execute("""SELECT coalesce(sum(amount),0) FROM factory.provider_usage_ledger
                WHERE provider='google_cloud_tts' AND sku_family=%s AND usage_unit='characters'
                AND state IN ('reserved','committed') AND period_start=date_trunc('month',CURRENT_DATE)::date""",(sku,))
 if cur.fetchone()[0]+quantity>cap:raise ValueError('Free monthly voice limit reached. No synthesis request sent.')

def google_voice_once(lang,text,jid,attempt):
 import psycopg
 body=selected_voice_request(lang,text);spoken=body['input']['text'];voice=body['voice']['name']
 if not spoken.strip() or len(spoken.encode())>4800:raise ValueError('narration exceeds the selected voice request size')
 key='universal:'+jid+':voice:'+str(attempt);digest=hashlib.sha256(spoken.encode()).hexdigest()
 # A durable claim precedes quota accounting and the uncertain send; an interrupted attempt cannot replay.
 with connect() as c:
  c.execute('INSERT INTO voice_attempts(job_id,attempt,text_sha256,voice,state) VALUES(?,?,?,?,?)',(jid,attempt,digest,voice,'claimed'))
 cache=voice_cache_path(voice,digest)
 saved=cached_native_voice(voice,digest)
 if saved:
  audio,audit=saved
  folder=ROOT/'tmp'/jid;folder.mkdir(parents=True,exist_ok=True);path=folder/('voice-attempt-'+str(attempt)+'.mp3')
  with path.open('xb') as stream:stream.write(audio)
  audit={**audit,'attempt':attempt,'reused_completed_audio':True,'provider_send':False}
  with connect() as c:c.execute("UPDATE voice_attempts SET state='measured',receipt=? WHERE job_id=? AND attempt=?",(json.dumps(audit),jid,attempt))
  return path,audit
 sku='wavenet' if lang=='ru' else 'chirp3_hd'
 try:
  with psycopg.connect(SETTINGS['database_url'],connect_timeout=5,options='-c statement_timeout=5000') as pg:
   with pg.cursor() as cur:
    check_voice_allowance(cur,sku,len(spoken))
    cur.execute("SELECT factory.reserve_provider_usage(%s,'google_cloud_tts',%s,'characters',date_trunc('month',CURRENT_DATE)::date,%s,%s,%s::jsonb)",(key,sku,len(spoken),jid,json.dumps({'stage':'universal_selected_voice','attempt':attempt,'voice':voice})))
    cur.execute('SELECT factory.commit_provider_usage(%s,NULL)',(key,))
  with connect() as c:c.execute("UPDATE voice_attempts SET state='sent' WHERE job_id=? AND attempt=?",(jid,attempt))
  request=urllib.request.Request('http://ai-short-form-n8n:5678/webhook/factory-v3-internal-provider',data=json.dumps({'provider':'google_tts','request':{'query':{},'body':body}},ensure_ascii=False).encode(),headers={'Content-Type':'application/json','X-Factory-V3-Broker':SETTINGS['broker_token']})
  with urllib.request.urlopen(request,timeout=180) as response:raw=response.read(10_000_001)
  if not raw or len(raw)>10_000_000:raise ValueError('selected voice gateway returned no bounded audio response')
  receipt=json.loads(raw)
  if receipt.get('status')!=200:
   failure={'attempt':attempt,'voice':voice,'characters':len(spoken),'text_sha256':digest,'upstream_status':receipt.get('status'),'error_status':receipt.get('error_status'),'error_reason':receipt.get('error_reason'),'gateway_execution_id':receipt.get('gateway_execution_id'),'quota_key':key}
   with connect() as c:c.execute("UPDATE voice_attempts SET state='stopped',receipt=? WHERE job_id=? AND attempt=?",(json.dumps(failure),jid,attempt))
   reason=receipt.get('error_reason') or receipt.get('error_status') or 'UNKNOWN_PROVIDER_RESULT'
   raise ValueError('selected Google voice unavailable: '+str(reason)+'; no fallback or resend')
  audio=base64.b64decode(receipt['body']['audioContent'],validate=True)
  folder=ROOT/'tmp'/jid;folder.mkdir(parents=True,exist_ok=True);path=folder/('voice-attempt-'+str(attempt)+'.mp3')
  with path.open('xb') as stream:stream.write(audio)
  duration_ms=round(float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(path)],text=True,timeout=10))*1000)
  audit={'attempt':attempt,'voice':voice,'characters':len(spoken),'text_sha256':digest,'audio_sha256':hashlib.sha256(audio).hexdigest(),'duration_ms':duration_ms,'quota_key':key}
  with connect() as c:c.execute("UPDATE voice_attempts SET state='measured',receipt=? WHERE job_id=? AND attempt=?",(json.dumps(audit),jid,attempt))
  try:
   cache.parent.mkdir(exist_ok=True);draft=folder/'cached-voice.json';draft.write_text(json.dumps({'audit':{**audit,'provider_send':True},'audio_base64':base64.b64encode(audio).decode()}));draft.replace(cache)
  except OSError:pass
  return path,audit
 except Exception:
  with connect() as c:c.execute("UPDATE voice_attempts SET state='stopped' WHERE job_id=? AND attempt=? AND state!='measured'",(jid,attempt))
  raise

def natural_voice_window(duration):
 from renderer import natural_audio_window
 return natural_audio_window(duration*1000)

def out_of_window_narrations(topic,lang,duration):
 voice=SELECTED_VOICES[lang][1];low,high=natural_voice_window(duration)
 with connect() as db:
  rows=db.execute("SELECT v.text_sha256,v.receipt,MAX(v.rowid) FROM voice_attempts v JOIN jobs j ON j.id=v.job_id WHERE j.topic=? AND j.language=? AND j.duration_s=? AND v.voice=? AND v.state='measured' GROUP BY v.text_sha256 ORDER BY MAX(v.rowid) DESC LIMIT 12",(topic,lang,duration,voice)).fetchall()
 excluded=set()
 for row in rows:
  digest=row['text_sha256']
  try:receipt=json.loads(row['receipt'] or '{}')
  except (TypeError,ValueError):receipt={}
  if not isinstance(receipt,dict) or receipt.get('voice')!=voice or receipt.get('text_sha256')!=digest or not re.fullmatch(r'[a-f0-9]{64}',str(receipt.get('audio_sha256',''))):
   cached=cached_native_voice(voice,digest)
   receipt=cached[1] if cached else {}
  milliseconds=receipt.get('duration_ms')
  if isinstance(milliseconds,int) and 0<milliseconds and not low<=milliseconds<=high:excluded.add(digest)
 return excluded

def initial_natural_budget(sources,topic,lang,duration):
 if source_overview_mode(sources):return duration
 from statistics import median
 with connect() as c:
  rows=c.execute("SELECT receipt FROM voice_attempts WHERE voice=? AND state='measured' AND receipt IS NOT NULL ORDER BY rowid DESC LIMIT 12",(SELECTED_VOICES[lang][1],)).fetchall()
 measures=[json.loads(row['receipt']) for row in rows]
 if not measures:return duration
 rate=median(item['duration_ms']/item['characters'] for item in measures if item.get('characters'))
 low,high=natural_voice_window(duration);target=high-500;budget=duration;seen=set();options=[]
 for _ in range(4):
  if budget in seen:break
  seen.add(budget);slots=plan_script(sources,topic,lang,budget,max_beats=duration//5)
  if not slots:break
  text=selected_voice_request(lang,' '.join(slot['text'] for slot in slots))['input']['text']
  predicted=len(text)*rate;options.append((abs(predicted-target),budget,predicted))
  if low<=predicted<=high:return budget
  budget=max(10,min(90,round(budget*target/max(predicted,1))))
 return min(options)[1] if options else duration

def source_verified_native_plan(evidence,receipt,sources,topic,lang,duration):
 low,high=natural_voice_window(duration);voice=SELECTED_VOICES[lang][1]
 if receipt.get('voice')!=voice or evidence.get('voice')!=voice or not low<=receipt.get('duration_ms',0)<=high:return None
 slots=[]
 for beat in evidence.get('beats',[]):
  if sources and sources[0].get('occupational_duties_only') and occupational_requirements(beat['text']):return None
  old_index=beat.get('source_index',-1)
  if not 0<=old_index<len(evidence.get('sources',[])):return None
  url=evidence['sources'][old_index]['url'];index=next((i for i,source in enumerate(sources) if source['url']==url),None)
  span=beat.get('source_sentence','');start=beat.get('source_position',-1)
  if index is None or start<0 or not span or sources[index]['text'][start:start+len(span)]!=span:return None
  if truncated_dependent_clause(beat['text'],span,lang) or context_dependent_sentence(beat['text']) or incidental_place_event(beat['text'],topic,sources[0].get('entity_profile',{})) or incidental_manufacturing_history(beat['text'],topic) or incidental_material_behavior(beat['text'],topic):return None
  slots.append({'text':beat['text'],'language':lang,'source_index':index,'source_sentence':span,'source_position':start,'process_intent':manufacturing_intent(topic)})
 if not slots or len(slots)>duration//5 or not script_covers_identifier_scope(sources,topic,lang,slots):return None
 spoken=selected_voice_request(lang,' '.join(slot['text'] for slot in slots))['input']['text']
 if spoken!=evidence.get('spoken_text') or hashlib.sha256(spoken.encode()).hexdigest()!=receipt.get('text_sha256'):return None
 return slots

def completed_narration_plan(sources,topic,lang,duration,excluded=()):
 if any(source.get('translation_model') or source.get('operational_steps') for source in sources):return None
 entity=sources[0].get('entity_profile',{}).get('id') if sources else None
 if not entity:return None
 try:
  rows=prior_ready_jobs(topic,lang,duration,entity)
 except sqlite3.OperationalError:return None
 low,high=natural_voice_window(duration)
 updated_pronunciation=None
 for row in rows:
  if row['review_status']=='changes_requested' and (row['topic']!=topic or not (row['review_note'] or '').casefold().startswith('assistant frame')):continue
  previous=json.loads(row['manifest']);voice=previous.get('narration',{})
  if previous.get('resolved_entity_id')!=entity or voice.get('voice')!=SELECTED_VOICES[lang][1] or not low<=voice.get('audio_duration_ms',0)<=high or voice.get('audio_tempo_factor')!=1.0:continue
  slots=[];valid=True
  for beat in previous.get('beats',[]):
   if sources[0].get('occupational_duties_only') and occupational_requirements(beat['caption']):valid=False;break
   index=next((i for i,source in enumerate(sources) if source['url']==beat['source_url']),None)
   span=beat.get('source_span','');start=beat.get('source_start',-1)
   if index is None or start<0 or not span or sources[index]['text'][start:start+len(span)]!=span:valid=False;break
   if truncated_dependent_clause(beat['caption'],span,lang) or context_dependent_sentence(beat['caption']) or incidental_place_event(beat['caption'],topic,sources[0].get('entity_profile',{})) or incidental_manufacturing_history(beat['caption'],topic) or incidental_material_behavior(beat['caption'],topic):valid=False;break
   slots.append({'text':beat['caption'],'language':lang,'source_index':index,'source_sentence':span,'source_position':start,'process_intent':manufacturing_intent(topic)})
  if not valid or not slots or len(slots)>duration//5 or not script_covers_identifier_scope(sources,topic,lang,slots):continue
  if explain.active(sources,topic,sys.modules[__name__]) and duration>=35 and not any(
     'capture' in dict(explain.views(slot['text'],slot['source_sentence'],lang)) for slot in slots):continue
  # A previously measured, source-verified script remains useful after its
  # audio cache expires. The normal worker still rechecks images before
  # synthesizing and validates the new recording against the natural window.
  spoken=selected_voice_request(lang,' '.join(slot['text'] for slot in slots))['input']['text']
  digest=hashlib.sha256(spoken.encode()).hexdigest()
  if digest in excluded:continue
  if any(item.get('text_sha256')==digest and item.get('audio_sha256')==voice.get('sha256') for item in voice.get('attempts',[])):
   return slots
  # The same cited sentences can remain useful after a pronunciation fix.
  # Prefer any exact recording first. A changed reading has no measured
  # duration, and must be planned, budgeted and synthesized as new audio.
  if updated_pronunciation is None and row['topic']==topic and row['review_status']!='changes_requested':
   display=' '.join(slot['text'] for slot in slots)
   original=hashlib.sha256(display.encode()).hexdigest()
   if spoken!=display and any(item.get('text_sha256')==original and item.get('audio_sha256')==voice.get('sha256') for item in voice.get('attempts',[])):
    updated_pronunciation=[dict(slot,unmeasured_pronunciation=True) for slot in slots]
 # A later alignment/render failure does not invalidate a completed native recording.
 # Reuse it only in a fresh job, with exact source spans and all downstream gates rerun.
 with connect() as db:rows=db.execute("SELECT v.job_id,v.receipt FROM voice_attempts v JOIN jobs j ON j.id=v.job_id WHERE j.topic=? AND j.language=? AND j.duration_s=? AND j.status='failed' AND COALESCE(j.review_status,'pending')!='changes_requested' AND v.voice=? AND v.state='measured' ORDER BY j.created_at DESC,v.attempt DESC LIMIT 12",(topic,lang,duration,SELECTED_VOICES[lang][1])).fetchall()
 for row in rows:
  try:
   receipt=json.loads(row['receipt']);digest=receipt.get('text_sha256','')
   if digest in excluded or not safe_id(row['job_id']) or not re.fullmatch('[a-f0-9]{64}',digest):continue
   evidence=json.loads((RENDER/row['job_id']/('verified-input-'+digest[:16]+'.json')).read_text())
   slots=source_verified_native_plan(evidence,receipt,sources,topic,lang,duration)
   if slots and cached_native_voice(SELECTED_VOICES[lang][1],digest):return slots
  except (OSError,ValueError,KeyError,TypeError):continue
 return updated_pronunciation

def narration_digest(lang,slots):
 spoken=selected_voice_request(lang,' '.join(slot.get('spoken_text',slot['text']) for slot in slots))['input']['text']
 return hashlib.sha256(spoken.encode()).hexdigest()

def schematic_narration_target(topic,lang,duration):
 target=duration*950
 with connect() as db:
  recorded=db.execute("""SELECT v.job_id,v.receipt FROM voice_attempts v JOIN jobs j ON j.id=v.job_id
      WHERE j.topic=? AND j.language=? AND j.duration_s=? AND v.voice=? AND v.state='measured'
      ORDER BY v.rowid DESC LIMIT 4""",(topic,lang,duration,SELECTED_VOICES[lang][1])).fetchall()
 for row in recorded:
  try:
   receipt=json.loads(row['receipt']);digest=receipt['text_sha256']
   if not safe_id(row['job_id']) or not re.fullmatch('[a-f0-9]{64}',digest) or not receipt['duration_ms']:continue
   evidence=json.loads((RENDER/row['job_id']/('verified-input-'+digest[:16]+'.json')).read_text())
   text=evidence['spoken_text']
   if evidence['voice']!=SELECTED_VOICES[lang][1] or hashlib.sha256(text.encode()).hexdigest()!=digest:continue
   if not any(item.get('media_type')=='diagram' for item in evidence['visuals']):continue
   return target*natural_duration_ms(text,lang)/receipt['duration_ms']
  except (OSError,ValueError,TypeError,KeyError):continue
 return target

def distinct_narration_plan(sources,topic,lang,duration,planning_seconds,seen,direction,minimum_estimate=0):
 if source_overview_mode(sources):
  schematic=bool(sources and sources[0].get('schematic_plan'))
  target=schematic_narration_target(topic,lang,duration) if schematic else duration*950
  budgets=[planning_seconds]
  if schematic:budgets.insert(0,target/950)
  best=None;probed=set();digests=set()
  views=[sources]
  if sources and lang=='en' and sources[0].get('source_type')=='government occupation':
   first_line=sources[0]['text'].splitlines()[0]
   intro=sentences(first_line)[0]
   if shorter_occupation_intro(intro)!=intro:
    views.append([{**sources[0],'short_occupation_intro':True},*sources[1:]])
  for view_index,source_view in enumerate(views):
   for base,offset in ((base,offset) for base in budgets for offset in (0,.5,-.5,1.5,-1.5,3,-3,5,-5)):
    budget=max(5,min(90,round(base+direction*offset,2)))
    key=(view_index,budget)
    if key in probed:continue
    probed.add(key)
    candidate=plan_script(source_view,topic,lang,budget,max_beats=duration//5,excluded_narrations=seen)
    if not candidate:continue
    digest=narration_digest(lang,candidate)
    if digest in seen or digest in digests:continue
    digests.add(digest)
    predicted=natural_duration_ms(' '.join(slot.get('spoken_text',slot['text']) for slot in candidate),lang)
    if predicted<minimum_estimate:continue
    error=abs(predicted-target)
    if error<=duration*15:return candidate,budget
    if best is None or error<best[0]:best=(error,candidate,budget)
  if best is not None:return best[1],best[2]
  if minimum_estimate:return [],planning_seconds
 for step in [*range(17),*range(-1,-17,-1)]:
  budget=max(5,min(90,planning_seconds+direction*step*.25))
  candidate=plan_script(sources,topic,lang,budget,max_beats=duration//5,excluded_narrations=seen)
  if candidate and narration_digest(lang,candidate) not in seen and (
      not minimum_estimate or natural_duration_ms(' '.join(slot['text'] for slot in candidate),lang)>=minimum_estimate):
   return candidate,budget
 return [],planning_seconds

def scene_narration_floor(sources,topic,duration):
 if source_overview_mode(sources) or manufacturing_intent(topic) or (sources and (sources[0].get('source_type')=='government occupation' or sources[0].get('occupational_duties_only'))):
  return duration*750
 return 0

def prepare_illustrated_slots(sources,topic,lang,duration,planning_seconds,slots,before_send,seen=(),direction=1):
 from storyboard import SceneUnavailable,phrase_in
 tried=set()
 for planning_attempt in range(20):
  if not slots:
   if sources and sources[0].get('search_unavailable'):raise WikiServiceError({'code':'search-unavailable'})
   raise IllustratedNarrationUnavailable('No complete source narration with enough scene-matched media')
  try:
   before_send(slots)
   return slots
  except SchematicPlanRequired:
   slots,planning_seconds=distinct_narration_plan(sources,topic,lang,duration,planning_seconds,seen,direction)
  except ImageServiceError as error:
   global IMAGE_SERVICE_RETRIES
   if error.status!=503 or IMAGE_SERVICE_RETRIES>=2:raise
   IMAGE_SERVICE_RETRIES+=1
   jid=getattr(before_send,'job_id',None)
   if jid:update(jid,stage='visuals',message='Image service temporarily unavailable; delayed retry '+str(IMAGE_SERVICE_RETRIES)+' of 2')
   time.sleep(5*IMAGE_SERVICE_RETRIES)
  except SceneUnavailable as error:
   # No repeat of an identical failed layout once image discovery has
   # stopped growing. Transient transport failures have their own policy.
   key=(narration_digest(lang,slots),len(DISCOVERED_PHOTOS),len(SEARCH_QUERIES['commons']),bool(sources[0].get('schematic_plan')))
   if key in tried:raise IllustratedNarrationUnavailable('The available photos cannot cover this script. Try a shorter duration.') from error
   tried.add(key)
   source=sources[error.source_index]
   excluded=source.setdefault('excluded_visual_sentences',[])
   source.setdefault('visual_planning_rejections',[]).append({'source_sentence':error.source_sentence,'reason':str(error),'visual_target':error.visual_target})
   jid=getattr(before_send,'job_id',None)
   if jid:
    folder=RENDER/jid;folder.mkdir(parents=True,exist_ok=True)
    draft=folder/'planning-rejections.tmp';draft.write_text(json.dumps({'implementation_hashes':implementation_hashes(),'rejections':[row for item in sources for row in item.get('visual_planning_rejections',[])]},ensure_ascii=False));draft.replace(folder/'planning-rejections.json')
   if source.get('search_unavailable') and not DISCOVERED_PHOTOS:
    raise WikiServiceError({'code':'search-unavailable'})
   if error.source_sentence in excluded:raise
   excluded.append(error.source_sentence)
   # If a linked subject has no suitable media, do not repeatedly choose
   # equivalent facts about the same unavailable subject.
   if error.visual_target and error.visual_target.get('intent',{}).get('name')!='person event':
    target=error.visual_target
    names=[target.get(key,'') for key in ('name','native_name','anchor')]
    for paragraph in source['text'].splitlines():
     for sentence in sentences(paragraph):
      if any(len(name)>=3 and phrase_in(name,sentence) for name in names) and sentence not in excluded:excluded.append(sentence)
   minimum=scene_narration_floor(sources,topic,duration)
   slots=[] if seen else plan_script(sources,topic,lang,planning_seconds,max_beats=duration//5)
   if seen or (not slots and source_overview_mode(sources)) or (minimum and (not slots or natural_duration_ms(' '.join(slot['text'] for slot in slots),lang)<minimum)):
    slots,planning_seconds=distinct_narration_plan(sources,topic,lang,duration,planning_seconds,seen,direction,minimum_estimate=minimum)
 raise IllustratedNarrationUnavailable('Scene planning exhausted its bounded source alternatives before synthesis')

def reuse_alignment(jid,lang,script,scene_inputs,measured,source):
 """Recompute all timings for the current beats using the same recording.
 Only a previous successful job with matching audio and ASR receipt qualifies.
 """
 if not measured.get('reused_completed_audio') or measured.get('provider_send') is not False:return None
 sha=measured['audio_sha256']
 if not re.fullmatch('[a-f0-9]{64}',sha):return None
 with connect() as db:
  rows=db.execute("""SELECT j.id FROM voice_attempts v JOIN jobs j ON v.job_id=j.id
   WHERE j.language=? AND j.status='ready' AND j.review_status!='changes_requested'
    AND v.voice=? AND v.text_sha256=? AND v.state='measured'
    AND json_extract(j.manifest,'$.narration.sha256')=?
    AND json_extract(v.receipt,'$.audio_sha256')=? ORDER BY j.rowid DESC LIMIT 5""",
   (lang,SELECTED_VOICES[lang][1],measured['text_sha256'],sha,sha)).fetchall()
 from alignment_core import _build_scene_timings
 from schematics import transcript_aliases
 aliases=transcript_aliases(source,lang,script) if source.get('schematic_plan') else source.get('promo_aliases',{})
 for row in rows:
  prior=safe_id(row['id'])
  if not prior or prior==jid:continue
  folder=DATA/'alignments'/prior
  try:
   receipt=json.loads((folder/'final.json').read_text())
   if any(receipt.get(k)!=v for k,v in {'status':'ready','job_id':prior,'language_code':lang,
          'audio_sha256':sha,'audio_duration_ms':measured['duration_ms']}.items()):continue
   path=folder/'whisper.json'
   if not 0<path.stat().st_size<=2_000_000:continue
   raw=path.read_bytes()
   timings=_build_scene_timings(script,scene_inputs,json.loads(raw),measured['duration_ms'],observed_aliases=aliases)
  except (OSError,ValueError,TypeError,KeyError):continue
  here=DATA/'alignments'/jid;here.mkdir(parents=True,exist_ok=True)
  result={**timings,'status':'ready','job_id':jid,'language_code':lang,'audio_sha256':sha,
          'audio_duration_ms':measured['duration_ms'],'reused_whisper_tokens':True}
  (here/'whisper.json').write_bytes(raw)
  (here/'final.json').write_text(json.dumps(result,ensure_ascii=False))
  return result
 return None

def prepare_selected_narration(sources,topic,lang,jid,duration,before_send=None):
 # Change complete source sentences after a measured miss, never the voice or playback rate.
 planning_seconds=initial_natural_budget(sources,topic,lang,duration);seen=out_of_window_narrations(topic,lang,duration);attempts=[];slots=[];completed_plan=completed_narration_plan(sources,topic,lang,duration,excluded=seen)
 for attempt in (1,2,3):
  direction=-1 if attempts and attempts[-1]['duration_ms']>duration*1000 else 1
  if attempt==1 and completed_plan:
   slots=completed_plan
  elif seen and source_overview_mode(sources):
   slots,planning_seconds=distinct_narration_plan(sources,topic,lang,duration,planning_seconds,seen,direction)
   if not slots:raise IllustratedNarrationUnavailable('no different complete text fits the correction range; no duplicate synthesis')
  else:
   slots=plan_script(sources,topic,lang,planning_seconds,max_beats=duration//5)
   if slots and narration_digest(lang,slots) in seen:
    slots,planning_seconds=distinct_narration_plan(sources,topic,lang,duration,planning_seconds,seen,direction)
    if not slots:raise IllustratedNarrationUnavailable('no different complete text fits the correction range; no duplicate synthesis')
  if not slots or len(slots)>duration//5:raise IllustratedNarrationUnavailable('no complete source narration fits the natural speaking budget')
  if before_send is not None:
   slots=prepare_illustrated_slots(sources,topic,lang,duration,planning_seconds,slots,before_send,seen,direction)
  script=' '.join(spoken_form(slot.get('spoken_text',slot['text']),lang) for slot in slots)
  identity=hashlib.sha256(script.encode()).hexdigest()
  measured_plan=completed_plan and not completed_plan[0].get('unmeasured_pronunciation') and identity==narration_digest(lang,completed_plan)
  minimum=scene_narration_floor(sources,topic,duration)
  if minimum and not measured_plan and natural_duration_ms(script,lang)<minimum:
   raise IllustratedNarrationUnavailable('Source-backed and illustrated narration is too short for the requested duration')
  if attempts and attempts[-1].get('characters') and source_overview_mode(sources):
   low,high=natural_voice_window(duration)
   prior=attempts[-1]
   projected=len(script)*prior['duration_ms']/prior['characters']
   if abs(projected-(low+high)/2)>=abs(prior['duration_ms']-(low+high)/2) and not low<=projected<=high:
    raise IllustratedNarrationUnavailable('The illustrated script could not get closer to the requested narration duration')
  if identity in seen:raise ValueError('Duplicate narration prevented before synthesis')
  seen.add(identity)
  update(jid,stage='voice',progress=50,message='Creating narration with your selected '+lang.upper()+' voice; attempt '+str(attempt))
  path,measured=google_voice_once(lang,script,jid,attempt);measured={**measured,'internal_duration_estimate_ms':measured_sentence_ms(script,lang)};attempts.append(measured);actual=measured['duration_ms']
  low,high=natural_voice_window(duration)
  if low<=actual<=high:break
  if source_overview_mode(sources):
   from statistics import median
   # Recalibrate the estimator using this job's completed native recordings.
   NATURAL_RATE_CACHE[lang]=median(item['duration_ms']/item['characters'] for item in attempts if item.get('characters'))
   NATURAL_INTERNAL_RATE_CACHE[lang]=median(item['duration_ms']/item['internal_duration_estimate_ms'] for item in attempts if item.get('internal_duration_estimate_ms'))
   # Visual replanning can leave only much shorter or longer scripts. Move the
   # search budget after calibration, while still ranking against the original
   # delivery window in distinct_narration_plan.
   target_ms=(low+high)/2
   shift=max(-8,min(8,(target_ms-actual)/1000))
   planning_seconds=max(5,min(90,duration+shift))
  else:planning_seconds=max(10,min(90,round(planning_seconds*(duration*1000-500)/max(actual,1))))
 else:raise ValueError('three distinct natural narration texts did not fit; no speed change or voice substitution')
 return align_recording(jid,lang,duration,slots,path,measured,attempts,script,sources)

def align_recording(jid,lang,duration,slots,path,measured,attempts,script,sources):
 actual=measured['duration_ms']
 # Align the exact, unmodified natural audio through the existing media worker.
 release_pixel_verifier()
 final=VOICE/jid/'final.mp3';final.parent.mkdir(parents=True,exist_ok=True)
 with final.open('xb') as output:output.write(path.read_bytes())
 scene_inputs=[{'scene_uuid':str(uuid.uuid5(uuid.UUID(jid),'spoken:'+str(i))),'scene_key':str(i),'narration':spoken_form(slot.get('spoken_text',slot['text']),lang)} for i,slot in enumerate(slots)]
 payload={'language_code':lang,'narration':script,'audio_sha256':measured['audio_sha256'],'audio_duration_ms':actual,'scenes':scene_inputs}
 update(jid,stage='alignment',progress=55,message='Aligning captions to the exact selected voice recording')
 alignment=reuse_alignment(jid,lang,script,scene_inputs,measured,sources[0] if sources else {})
 if not alignment:
  request=urllib.request.Request(WORKER+'/alignments/'+jid,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'},method='POST')
  try:
   with urllib.request.urlopen(request,timeout=240) as response:alignment=json.loads(response.read(2_000_000))
  except urllib.error.HTTPError as error:
   try:failure=json.loads(error.read(4000))
   except (ValueError,AttributeError):failure={}
   message=failure.get('message','')
   raw_alignment=DATA/'alignments'/jid/'whisper.json'
   from schematics import transcript_aliases
   aliases=transcript_aliases(sources[0],lang,script) if sources[0].get('schematic_plan') else sources[0].get('promo_aliases',{})
   tokenizer_issue='lexical tokens do not reconstruct' in message
   alias_issue=bool(aliases and ('lexical coverage below' in message or 'lexical alignment coverage below' in message))
   if error.code!=422 or not (tokenizer_issue or alias_issue) or not raw_alignment.is_file():raise ValueError('Narration alignment failed: '+(message or 'HTTP '+str(error.code))) from error
   from alignment_core import _build_scene_timings
   recovered=_build_scene_timings(script,scene_inputs,json.loads(raw_alignment.read_text()),actual,observed_aliases=aliases)
   alignment={'status':'ready','audio_sha256':measured['audio_sha256'],**recovered,'tokenizer_recovery':'strict local lexical alignment; no provider resend','transcript_aliases':aliases}
   (raw_alignment.parent/'factory-recovered.json').write_text(json.dumps(alignment,ensure_ascii=False,indent=2))
 timings=alignment.get('scene_timings',[])
 if alignment.get('status')!='ready' or alignment.get('audio_sha256')!=measured['audio_sha256'] or alignment.get('global_coverage',0)<.95 or len(timings)!=len(slots):raise ValueError('selected voice alignment did not cover the complete narration')
 targets=[];speech=[];start=0
 for i,(slot,timing) in enumerate(zip(slots,timings)):
  if timing['scene_uuid']!=scene_inputs[i]['scene_uuid'] or timing['scene_key']!=str(i):raise ValueError('narration alignment identity changed')
  end=duration*1000 if i==len(slots)-1 else round((timing['end_ms']+timings[i+1]['start_ms'])/200)*100
  slot['speech_start_ms']=timing['start_ms'];slot['speech_end_ms']=timing['end_ms']
  targets.append(end-start);speech.append(timing['end_ms']-timing['start_ms']);start=end
 audit={'engine':'Google Cloud Text-to-Speech','voice':SELECTED_VOICES[lang][1],'audio_duration_ms':actual,'speech_duration_ms':speech,'beat_duration_ms':targets,'sha256':measured['audio_sha256'],'audio_tempo_factor':1.0,'attempts':attempts,'alignment_coverage':alignment['global_coverage'],'reused_whisper_tokens':bool(alignment.get('reused_whisper_tokens'))}
 return slots,final,actual,speech,targets,audit

def post_render(jid,payload):
 from renderer import render
 return render(jid,payload,DATA)
def scrub_error(e):
 if hasattr(e,'code'):return 'provider returned HTTP '+str(e.code)
 s=str(e)
 for group in PROVIDERS.values():
  if isinstance(group,dict):
   for v in group.values():
    if isinstance(v,str) and len(v)>6:s=s.replace(v,'[redacted]')
 return s[:500]
JOB_TIMEOUT_SECONDS=900
def execute_job(jid):
 process=None
 try:
  process=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--run-job',jid],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True,start_new_session=True)
  try:_,error=process.communicate(timeout=JOB_TIMEOUT_SECONDS)
  except subprocess.TimeoutExpired:
   os.killpg(process.pid,signal.SIGKILL);process.communicate()
   raise TimeoutError('job exceeded the '+str(JOB_TIMEOUT_SECONDS)+' second runtime limit')
  job=get_job(jid) or {}
  if job.get('status') in {'queued','running'} or (process.returncode and job.get('status')!='ready'):
   raise RuntimeError((error or 'worker exited before producing a final job state')[-500:])
 except Exception as error:
  if process is not None and process.poll() is None:
   os.killpg(process.pid,signal.SIGKILL);process.communicate()
  for folder in (VISUAL/jid,VOICE/jid,ROOT/'tmp'/jid):shutil.rmtree(folder,ignore_errors=True)
  job=get_job(jid) or {}
  if job.get('status')!='ready':update(jid,status='failed',stage='failed',progress=100,message='Worker stopped',error=scrub_error(error))

def prepare_visuals(jid,sources,topic,lang,duration,slots):
 from storyboard import SceneUnavailable,query_plan
 def supplement(beat=None,allow_index=True):
  if not sources:return False
  try:
   source=sources[0]
   if source_photo_supplement(source):return True
   if source.get('indexed_photos_attempted') or not allow_index or not (slots[0].get('process_intent') or source.get('entity_profile',{}).get('id')):return False
   scene_slots=slots if beat is None else [slots[beat]]
   subject=(slots[0].get('topic_aliases') or [topic])[0]
   if compact_object(source.get('entity_profile',{})):
    queries=[subject+' Chandra X-ray image',subject+' pulsar observatory']
   else:queries=list(dict.fromkeys(query_plan(scene_slots)+visual_queries(subject,'en',scene_slots)))
   queries=[query for query in queries if ':' not in query][:2]
   if not queries:return False
   source['indexed_photos_attempted']=True
   added=False
   for photo in indexed_commons_photos(queries):
    key=(photo['provider'],photo['id'])
    if key not in DISCOVERED_PHOTOS:
     DISCOVERED_PHOTOS[key]=photo;added=True
   return added
  except urllib.error.HTTPError as error:
   if error.code in {429,503}:raise ImageServiceError(error.code,error.url) from error
  except WikiServiceError as error:
   if getattr(error,'code',None)==429:raise
  except (OSError,ValueError):pass
  return False
 minimum=max(duration//5,len(slots)*2)
 preferred=minimum if any(slot.get('operation') for slot in slots) else duration*2//5
 shot_count=preferred
 last_unavailable=None
 for _ in range(preferred+2):
  try:return _prepare_visuals(jid,sources,topic,lang,duration,slots,shot_count,minimum)
  except PhotoPoolTooSmall as error:
   if supplement():continue
   if error.available<minimum:raise
   shot_count=error.available
  except ShotCapacityError:
   if supplement(allow_index=shot_count<=minimum):continue
   if shot_count<=minimum:
    if last_unavailable is not None:raise last_unavailable
    raise
   shot_count=minimum
  except SceneUnavailable as error:
   available=getattr(error,'verified_in_beat',0);beat=getattr(error,'beat_index',None)
   if supplement(beat):continue
   if available<2 or beat is None:
    # A shortage at the preferred density is not proof that this fact
    # cannot be illustrated. Try the complete lower-density layout first.
    if shot_count<=minimum:raise
    last_unavailable=error;shot_count=minimum
    shutil.rmtree(VISUAL/jid,ignore_errors=True)
    continue
   old_cap=slots[beat].get('visual_shot_cap',duration*2//5)
   if available>=old_cap:raise
   slots[beat]['visual_shot_cap']=available;last_unavailable=error
   # Preserve the facts and total image count. Other beats may supply surplus
   # shots while this beat retains at least two independently verified photos.
   shutil.rmtree(VISUAL/jid,ignore_errors=True)
  except urllib.error.HTTPError as error:
   if error.code in {429,503}:raise ImageServiceError(error.code,error.url) from error
   raise
 if last_unavailable is not None:raise last_unavailable
 raise ValueError('Bounded scene layout did not complete')

def photo_selection_order(beat_for_shot,scene_slots,eligible_by_shot):
 ordinals=[];seen={}
 for beat in beat_for_shot:
  ordinals.append(seen.get(beat,0));seen[beat]=seen.get(beat,0)+1
 def priority(index):
  slot=scene_slots[index]
  specific=bool(slot.get('visual_target') or slot.get('detail')) or (slot.get('process_intent') and scene_actions(slot['text'])!={'production'})
  return (ordinals[index]>=2,not specific,len(eligible_by_shot[index]),ordinals[index],index)
 return sorted(range(len(beat_for_shot)),key=priority)

def reserved_photo_indexes(future_shots,assigned_indexes,eligible_by_shot,current_options):
 return {assigned_indexes[index] for index in future_shots
         if eligible_by_shot[index]<current_options}

def _prepare_visuals(jid,sources,topic,lang,duration,slots,visual_count,minimum,fill_missing=None):
 beat_count=len(slots)
 beat_for_shot=shot_beats(visual_count,beat_count);shots_per_beat=[beat_for_shot.count(index) for index in range(beat_count)];first_shot=[beat_for_shot.index(index) for index in range(beat_count)]
 general_process=slots[0].get('process_intent') and len(set(topic_terms(topic,lang)))==1 and not re.search(r'\d',topic)
 material=''
 if general_process and any(scene_actions(slot['text'])&{'fire','decorate'} for slot in slots):
  from source_translation import QUERY_MODEL,english_query,query_configured_for
  query=topic if lang=='en' else cache_fetch('search-query-en-v2|'+QUERY_MODEL+'|'+lang+'|'+topic,lambda:translated_search_query(topic,lang,english_query)) if query_configured_for(lang) else ''
  terms=set(topic_terms(query,'en'))
  if len(terms)==1:material=next(iter(terms))
 for slot in slots:
  slot['language']=lang;slot['entity_profile']=sources[0].get('entity_profile',{});slot['source_driven']=source_overview_mode(sources);slot['requested_shots']=duration*2//5
  if sources[0].get('occupational_duties_only') or sources[slot['source_index']].get('source_type')=='government occupation':
   slot['occupation_scene']=True
  if slot.get('process_intent'):
   slot['general_process_subject']=general_process
   slot['general_process_material']=material
  if named_place_subject(slot['entity_profile']):
   slot['place_features']=place_scene_features(slot['text'],lang)
   slot['place_detail_query']=place_detail_query(slot,slot['entity_profile'])
  if insect_subject(slot['entity_profile']):slot['insect_features']=insect_scene_features(slot['text'])
  if volcanic_subject(slot['entity_profile']):slot['volcanic_features']=volcanic_scene_features(slot['text'])
  source=sources[slot['source_index']]
  if sources[0].get('stellar_travel_question'):slot['stellar_scene']=stellar_travel_scene(slot,source)
  if black_hole_subject(slot['entity_profile']) and formation_request(sources,topic):
   slot['stellar_black_hole']=collapse_mechanism(slot['text']) or formation_explanation(slot['text'])
  if sources[0].get('primary_question_source'):
   from cosmology import scene_kind
   slot['cosmology']=scene_kind(slot['text'])
  if causal_question_body(topic):slot['causal_question']=True
  slot['previous_scene_key']=(slot['text'],source['url'],source.get('revision_url'))
  if sources[0].get('english_search_topic'):slot['english_search_topic']=sources[0]['english_search_topic']
  slot['visual_title']=source.get('visual_title') or (source['title'] if lang=='en' else '')
  if not slot.get('process_intent'):
   primary_context=slot.get('source_driven') and slot['entity_profile'].get('kind')!='human'
   slot['visual_title']=(sources[0].get('visual_title') or sources[0]['title']) if primary_context else scoped_visual_title(slot,sources,lang) if slot.get('source_driven') else visual_context_title(slot,sources,lang)
 media_topic=media_search_topic(topic,lang,sources)
 update(jid,stage='visuals',progress=max(20,(get_job(jid) or {}).get('progress',0)),message='Searching a bounded photo pool; requiring unique relevant assets')
 aliases=[media_topic] if slots[0].get('process_intent') else media_aliases(media_topic)
 for slot in slots:slot['topic_aliases']=aliases
 from storyboard import build,shot_slots
 build(slots,sources,lang,sys.modules[__name__])
 if slots[0].get('process_intent'):
  previous_scene_photos({'topic':topic,'language':lang,'duration_s':duration},slots,sources)
 beat_for_shot=storyboard_beats(visual_count,slots)
 shots_per_beat=[beat_for_shot.count(index) for index in range(beat_count)];first_shot=[beat_for_shot.index(index) for index in range(beat_count)]
 scene_slots=shot_slots(slots,beat_for_shot)
 if not sources[0].get('history_media_checked') and slots[0]['source_driven']:
  sources[0]['history_media_checked']=True
  api=sys.modules[__name__]
  for photo in photo_index.optional(api,lambda:photo_index.previous_photos(api,slots[0]['entity_profile'].get('id'))):
   DISCOVERED_PHOTOS.setdefault((photo['provider'],photo['id']),photo)
 if duration>=45 and slots[0]['source_driven'] and slots[0]['entity_profile'].get('kind')=='concept' and not slots[0].get('process_intent') and not sources[0].get('article_media_loaded'):
  try:
   for photo in article_photo_candidates(sources[0]):DISCOVERED_PHOTOS.setdefault((photo['provider'],photo['id']),photo)
  except urllib.error.HTTPError as error:
   if error.code in {429,503}:raise
  except WikiServiceError as error:
   if getattr(error,'code',None)==429:raise
  except (OSError,ValueError):pass
  sources[0]['article_media_loaded']=True
 visual_rejections=sum(len(source.get('visual_planning_rejections',[])) for source in sources)
 if sources[0].get('search_unavailable'):
  for slot in slots:slot['search_unavailable']=True
 try:
  try:candidates=discover_photos(media_topic,'en',slots,visual_rejections=visual_rejections)
  except ShotCapacityError:
   if not source_photo_supplement(sources[0]) or not DISCOVERED_PHOTOS:raise
   candidates=list(DISCOVERED_PHOTOS.values())
  if slots[0].get('search_unavailable') and not sources[0].get('photo_supplement_loaded'):
   source_photo_supplement(sources[0]);candidates=list(DISCOVERED_PHOTOS.values())
 finally:
  if slots[0].get('search_unavailable'):sources[0]['search_unavailable']=True
 if fill_missing and compact_object(slots[0]['entity_profile']) and not sources[0].get('photo_supplement_loaded'):
  if sum(compact_object_observation(p,slots[0]) for p in candidates)<visual_count:
   source_photo_supplement(sources[0]);candidates=list(DISCOVERED_PHOTOS.values())
 if sources[0].get('entity_profile',{}).get('kind')=='human':
  profile=sources[0]['entity_profile']
  portrait_queries={'haswbstatement:P180='+profile['id'],profile['name']+' incategory:"CC-BY-2.0" -intitle:Caricature -intitle:graph','intitle:"'+profile['name']+'" incategory:"CC-BY-4.0" -intitle:Caricature -intitle:graph'}
  from storyboard import query_plan
  event_queries=set(query_plan([{**slot,'visual_targets':[target for target in slot.get('visual_targets',[]) if target.get('intent',{}).get('name')=='person event']} for slot in slots]))
  bind_human_images([candidate for candidate in candidates if candidate.get('query') in portrait_queries|event_queries],profile)
 if named_place_subject(sources[0].get('entity_profile',{})) or slots[0].get('process_intent'):candidates=bind_place_images(candidates,sources[0]['entity_profile'])
 photo_index.bind_details(sys.modules[__name__],scene_slots,beat_for_shot,candidates)
 if not candidates or (fill_missing is None and len(candidates)<visual_count):raise PhotoPoolTooSmall(len(candidates),minimum)
 competitors=[] if slots[0].get('process_intent') else visual_competitors(media_topic,candidates)
 for slot in slots:slot['visual_competitors']=competitors
 get_pixel_verifier()
 shot_options,edges=rank_storyboard_photos(candidates,scene_slots,beat_for_shot,media_topic)
 # Some processes (e.g. electron capture) are not telescope photographs.
 # Reserve their exact explanatory diagrams before spending scarce photos.
 if fill_missing:
  for i,beat in enumerate(beat_for_shot):
   if i>0 and i-first_shot[beat] >= shots_per_beat[beat]-slots[beat].get('illustrate',0):
    shot_options[i]=[(scene_slots[i],[])];edges[i]=[]
 from storyboard import SceneUnavailable
 try:allocated=allocate_photos(candidates,slots,media_topic,visual_count,scene_slots=scene_slots,edges=edges,allow_partial=fill_missing is not None)
 except SceneUnavailable as error:
  if visual_count==minimum:raise
  raise ShotCapacityError('Not enough distinct source-matched candidates for the preferred layout') from error
 candidate_indexes={id(candidate):index for index,candidate in enumerate(candidates)}
 assigned_indexes=[candidate_indexes.get(id(candidate)) for candidate in allocated]
 eligible_by_shot=[set(edge) for edge in edges]
 selected=[];used_ids=set();hashes=[];rejected_contexts=set();used_origins=set()
 bad_pixels=sources[0].setdefault('_rejected_photo_checks',set())
 raw_cache=ROOT/'tmp'/jid/'scene-photo-cache';raw_cache.mkdir(parents=True,exist_ok=True)
 from photo_duplicates import fingerprint,duplicate
 fingerprints=[];selected_positions={}
 selection_order=photo_selection_order(beat_for_shot,scene_slots,eligible_by_shot)
 if fill_missing is not None:
  selection_order.sort(key=lambda i:(i!=0,scene_slots[i].get('diagram_capacity',0)))
 for position,i in enumerate(selection_order):
  for slot,ranked_options in shot_options[i]:
   # Reserve scarce images only for a stricter future constraint. Equal
   # subject constraints share a pool; reserving their unverified assignments
   # can falsely exhaust today's scene despite usable images in that pool.
   current_eligible=set(ranked_options)
   reserved=reserved_photo_indexes(selection_order[position+1:],assigned_indexes,eligible_by_shot,current_eligible)
   assigned=assigned_indexes[i]
   ranked=([assigned] if assigned in current_eligible else [])+[index for index in ranked_options if index!=assigned and index not in reserved]
   context_key=photo_audit_context(media_topic,slot)
   found=None;attempts=0;rejection_reasons=[]
   for index in ranked:
    p=candidates[index]
    key=(p['provider'],p['id'])
    context=(key,(slot.get('visual_target') or {}).get('id'),beat_for_shot[i])
    check_key=(key,p['url'],context_key)
    if check_key in bad_pixels or (key,p['url'],'genre') in bad_pixels:continue
    if key in used_ids or bool(photo_origins(p)&used_origins) or context in rejected_contexts:continue
    meta=set(tokens(p['alt']))
    if not meta:continue
    if attempts>=24:break
    attempts+=1
    shot=str(uuid.uuid4());folder=VISUAL/jid/shot;folder.mkdir(parents=True,exist_ok=False)
    cache_key=hashlib.sha256(json.dumps([p['provider'],p['id'],p['url']]).encode()).hexdigest()
    raw=raw_cache/(cache_key+'.source');final=folder/'selected.jpg'
    try:
     if not raw.exists():
      partial=raw.with_suffix('.part')
      try:download_photo(p,partial);partial.replace(raw)
      finally:partial.unlink(missing_ok=True)
     cache_files=sorted(raw_cache.glob('*.source'),key=lambda path:path.stat().st_mtime)
     cached_bytes=sum(path.stat().st_size for path in cache_files)
     for old_path in cache_files:
      if cached_bytes<=64*1024*1024:break
      if old_path!=raw:cached_bytes-=old_path.stat().st_size;old_path.unlink()
     hashes_by_file=sources[0].setdefault('_photo_hashes',{})
     stat=raw.stat();file_key=(cache_key,stat.st_ino,stat.st_size,stat.st_mtime_ns)
     if file_key not in hashes_by_file:
      with Image.open(raw) as im:ph=dhash(im.convert('RGB'))
      hashes_by_file[file_key]=(ph,hashlib.sha256(raw.read_bytes()).hexdigest())
     ph,raw_sha=hashes_by_file[file_key]
     if any((ph^old).bit_count()<=4 for old in hashes):shutil.rmtree(folder);continue
     target=slot.get('visual_target') or {}
     audit_path=raw_cache/(cache_key+'-'+context_key+'.json')
     genre_path=raw_cache/(cache_key+'.photograph.json')
     genre_saved=json.loads(genre_path.read_text()) if genre_path.exists() else {}
     if genre_saved.get('raw_sha256')==raw_sha:photographic_audit=genre_saved['audit']
     else:
      photographic_audit=get_pixel_verifier().check_photograph(raw)
      genre_path.write_text(json.dumps({'raw_sha256':raw_sha,'audit':photographic_audit},ensure_ascii=False))
     if not photographic_audit['passed']:
      bad_pixels.add((key,p['url'],'genre'))
      raise ValueError('Asset is not a verified photograph: score='+str(photographic_audit['positive_score'])+' margin='+str(photographic_audit['margin']))
     saved=json.loads(audit_path.read_text()) if audit_path.exists() else {}
     if saved.get('raw_sha256')==raw_sha:pixel_audit=saved['audit']
     else:
      pixel_audit=pixel_check(raw,media_topic,slot,p)
      audit_path.write_text(json.dumps({'raw_sha256':raw_sha,'audit':pixel_audit},ensure_ascii=False))
     if target:pixel_audit['scene_target']=target
     pixel_audit['photographic_screen']=photographic_audit
     if not pixel_audit['passed']:
      bad_pixels.add(check_key)
      raise ValueError('pixel comparison rejected candidate: score='+str(pixel_audit['positive_score'])+' margin='+str(pixel_audit['margin']))
     # Replanning may revisit a large file many times. Key on the
     # verified original bytes, never on a mutable provider URL.
     cache=sources[0].setdefault('_fingerprints',{})
     if raw_sha not in cache:
      if len(cache)>=32:cache.pop(next(iter(cache)))
      cache[raw_sha]=fingerprint(raw)
     source_fingerprint=cache[raw_sha]
     if any(duplicate(source_fingerprint,previous)['duplicate'] for previous in fingerprints):raise ValueError('Repeated source photograph after crop or resize')
     is_context=hosting_photo_context(p,slot)
     is_observation=not is_context and (
      compact_object_observation(p,slot) or black_hole_subject(slot['entity_profile']) and black_hole_observation(p))
     if is_context:
      pixel_audit['scope']='Illustrative server infrastructure; no relationship to the named provider is claimed'
     if is_observation:
      pixel_audit['scope']='Telescope observation; the compact object is identified in the archive description'
     credit={**p,'context_label':HOSTING_PHOTO_LABELS[lang]} if is_context else {**p,'context_label':OBSERVATION_LABELS[lang]} if is_observation else p
     if slot.get('cosmology'):
      from cosmology import OBSERVATION
      credit={**p,'context_label':OBSERVATION[lang]}
      pixel_audit['scope']='Telescope observation of distant galaxies used as context for cosmic evolution'
     if slot.get('operation'):
      from operational_examples import LABELS
      credit={**p,'context_label':LABELS[lang]}
     if slot.get('stellar_scene'):
      kind=slot['stellar_scene']['kind']
      label=OBSERVATION_LABELS[lang] if kind in {'star observation','star field'} else {
       'en':'Example · spacecraft hardware','pl':'Przykład · sprzęt kosmiczny',
       'ru':'Пример · космический аппарат','uk':'Приклад · космічний апарат',
      }[lang]
      credit={**p,'context_label':label}
      pixel_audit['stellar_scene']=slot['stellar_scene']
     # Avoid repeated JPEG encoding of unchanged shot proposals.
     card_key=hashlib.sha256(json.dumps([raw_sha,slot['text'],credit.get('context_label'),credit.get('creator'),credit.get('license'),credit.get('id')],ensure_ascii=False).encode()).hexdigest()
     preview=raw_cache/(card_key+'.preview')
     if not preview.is_file():
      make_card(raw,slot['text'],final,credit)
      if len(list(raw_cache.glob('*.preview')))<32:shutil.copyfile(final,preview)
     else:shutil.copyfile(preview,final)
     # Keep the original file until the exact speech boundaries are available,
     # even when the small per-job download cache rotates.
     os.link(raw,folder/'frame.source')
    except ImageServiceError:
     shutil.rmtree(folder,ignore_errors=True);raise
    except Exception as e:
     rejected_contexts.add(context);rejection_reasons.append(scrub_error(e));shutil.rmtree(folder,ignore_errors=True);continue
    row=dict(credit);row.update({'visual_target':None if is_context else slot.get('visual_target'),'visual_role':'hosting context' if is_context else 'telescope observation' if is_observation else slot.get('visual_role'),'pixel_verification':pixel_audit,'caption':slot['text'],'article_title':sources[slot['source_index']]['title'],'article_url':sources[slot['source_index']]['url'],'asset_sha256':hashlib.sha256(final.read_bytes()).hexdigest()})
    if slot.get('detail'):row['detail']=slot['detail'];row['visual_role']=photo_index.DETAILS[slot['detail']]['subject']
    found={'provider':p,'shot':shot,'path':final,'hash':row['asset_sha256'],'phash':ph,'fingerprint':source_fingerprint,'row':row};break
   if found is not None:break
  if found is None:
   if fill_missing is not None:continue
   from storyboard import SceneUnavailable
   error=SceneUnavailable(slot,'no verified scene-matched image for shot '+str(i+1)+' after '+str(attempts)+' candidates; '+ '; '.join(rejection_reasons[-3:]))
   error.beat_index=beat_for_shot[i];error.verified_in_beat=sum(beat_for_shot[j]==error.beat_index for j in selected_positions)
   raise error
  used_origins.update(photo_origins(found['provider']));hashes.append(found['phash']);fingerprints.append(found['fingerprint']);used_ids.add((found['provider']['provider'],found['provider']['id']));selected.append(found);selected_positions[i]=found
  update(jid,progress=max(20+int(len(selected)*25/visual_count),(get_job(jid) or {}).get('progress',0)),message='Prepared '+str(len(selected))+' of '+str(visual_count)+' unique photos')
 if fill_missing is not None:
  from storyboard import SceneUnavailable
  opening=next((index for index in selected_positions if beat_for_shot[index]==0),None)
  if opening is None:raise SceneUnavailable(slots[0],'The opening has no verified photograph supporting its caption')
  if len(selected_positions)<2:raise SceneUnavailable(slots[0],'There are fewer than two verified photographs for this storyboard')
  if opening and 0 not in selected_positions:selected_positions[0]=selected_positions.pop(opening)
  missing=[(i,beat) for i,beat in enumerate(beat_for_shot) if i not in selected_positions]
  selected_positions.update(fill_missing(missing))
 selected=[selected_positions[index] for index in range(visual_count)]
 visual_rows=[item['row'] for item in selected]
 return {'selected':selected,'visual_rows':visual_rows,'media_topic':media_topic,'beat_count':beat_count,'beat_for_shot':beat_for_shot,'shots_per_beat':shots_per_beat,'first_shot':first_shot,'script':' '.join(slot['text'] for slot in slots)}

def beat_source(slot,source):
 span=slot['source_sentence'];start=slot['source_position']
 if not source.get('translation_model'):
  proof={'source_span':span,'source_start':start}
  if source.get('operational_steps'):
   if start<0 or source['text'][start:start+len(span)]!=span:raise ValueError('Example lost its cited source passage')
   proof.update(source_language=source['source_language'],source_revision_url=source['revision_url'])
  if source.get('source_sha256'):
   if start<0 or source['text'][start:start+len(span)]!=span:raise ValueError('Narration lost its occupational source passage')
   proof['source_sha256']=source['source_sha256']
  return proof
 evidence=source['translated_spans'].get(str(start))
 if not evidence or evidence['translated_span']!=span:
  raise ValueError('Translated narration lost its original source sentence')
 return {**evidence,'source_language':source['source_language'],
         'source_revision_url':source['revision_url'],'translation_model':source['translation_model']}

def assign_diagrams(views,missing,slots):
 # A shared view may be the only option for a later scene.
 from storyboard import SceneUnavailable
 choices=list(dict.fromkeys(view for items in views for view in items))
 edges=[[choices.index(view) for view in views[beat]] for _,beat in missing]
 assigned=allocate_photos(choices,slots,'',edges=edges,allow_partial=True)
 for (_,beat),view in zip(missing,assigned,strict=True):
  if view is None:raise SceneUnavailable(slots[beat],'No verified photograph or distinct cited diagram for this scene')
 return assigned

def prepare_mixed_visuals(jid,sources,topic,lang,duration,slots,provenance):
 from schematics import diagram_views,draw_diagram,relation,stellar_collapse_views,LABELS
 from storyboard import SceneUnavailable
 collapse=black_hole_subject(sources[0].get('entity_profile',{})) and formation_request(sources,topic)
 science=explain.active(sources,topic,sys.modules[__name__])
 views=[]
 for slot,proof in zip(slots,provenance,strict=True):
  source=sources[slot['source_index']]
  citation=source.get('revision_url')
  supported=[]
  if source.get('revision_id') and citation:
   if sources[0].get('primary_question_source'):
    from cosmology import views as cosmology_graphics
    supported=cosmology_graphics(slot['text'],proof['source_span'])
   elif science:
    supported=explain.views(slot['text'],proof['source_span'],lang)
    slot['illustrate']=len(supported) if 'capture' in dict(supported) else min(1,len(supported))
    if supported:slot['visual_shot_cap']=2
   elif collapse:supported=stellar_collapse_views(slot['text'],proof['source_span'],lang)
   else:supported=diagram_views(sources[0]['entity_profile'],slot['text'],proof['source_span'],lang)
  views.append(supported)
  slot['diagram_capacity']=len(supported)
  slot['hosting_photo']=bool(supported and relation(slot['text'])=='hosting')
 count=max(duration//5,2*len(slots))
 # A long caption can attract more shots than its source supports. Reserve
 # the verified diagram capacity when it can cover a complete layout.
 if all(len(items)>=2 for items in views) and sum(map(len,views))>=count:
  for slot,items in zip(slots,views,strict=True):
   slot['visual_shot_cap']=len(items)
 if sources[0].get('primary_question_source'):
  for slot,items in zip(slots,views,strict=True):
   if items:slot['visual_shot_cap']=max(2,len(items))
 if collapse:
  for slot,items in zip(slots,views,strict=True):
   if items:slot['visual_shot_cap']=len(items)
 def fill_missing(missing):
  assignment=assign_diagrams(views,missing,slots)
  return {i:render_diagram(slots[beat],view) for (i,beat),view in zip(missing,assignment,strict=True)}
 def render_diagram(slot,view):
  source=sources[slot['source_index']]
  style,labels=view
  shot=str(uuid.uuid4());folder=VISUAL/jid/shot;folder.mkdir(parents=True,exist_ok=False)
  raw=folder/'diagram.png';final=folder/'selected.jpg'
  citation=source['revision_url'];draw_diagram(raw,style,labels,citation,lang,font,wrap)
  label=LABELS[lang][0]+' · '+' / '.join(labels)
  row={'provider':'studio schematic','id':hashlib.sha256(raw.read_bytes()).hexdigest(),
       'media_type':'diagram','alt':label,'creator':'Universal Video Factory','creator_url':'https://studio.hodor.com.pl/',
       'source_url':citation,'license':OUTPUT_LICENSE['name'],'license_url':OUTPUT_LICENSE['url'],
       'changes':'Original diagram based on the cited text; source is not an image.',
       'caption':slot['text'],'article_title':source['title'],'article_url':source['url'],
       'schematic_verification':{'passed':True,'revision_url':citation,'labels':list(labels),'layout':style}}
  make_card(raw,slot['text'],final)
  sha=hashlib.sha256(final.read_bytes()).hexdigest();row['asset_sha256']=sha
  return {'shot':shot,'path':final,'hash':sha,'row':row}
 return _prepare_visuals(jid,sources,topic,lang,duration,slots,count,count,fill_missing=fill_missing)

def operational_example(sources,topic,lang,duration):
 from operational_examples import cited_steps
 from storyboard import ensure_source
 primary=sources[0]
 if source_title_key(primary['title'])!='business process automation':return []
 if primary.get('business_audience_scope'):
  if identifier_scope(sources,topic,lang)!=identifier_scope_terms({'uk':'автоматизація бізнесу','ru':'автоматизация бизнеса','pl':'automatyzacja biznesu','en':'business automation'}[lang],lang):return []
 elif not exact_source_title(topic,primary['title']):return []
 source={'title':'Point of sale','visual_title':'Point of sale','url':'https://en.wikipedia.org/wiki/Point_of_sale',
         'source_language':'en','retrieval_note':'Concrete example of business automation at a retail checkout'}
 ensure_source([source],'en',sys.modules[__name__])
 source['entity_profile']=entity_profile([source],'en')
 source['operational_steps']=cited_steps(source,sentences)
 return [source] if source['operational_steps'] and plan_script([source],topic,lang,duration) else []

def render_and_verify(jid,payload,cuts):
  from captions import write_srt
  update(jid,stage='render',progress=80,message='Rendering 1080×1920 MP4 and decoding the complete file')
  rendered=post_render(jid,payload)
  video=Path(rendered['storage_path'])
  subtitle_count=write_srt(video.parent/'captions.srt',cuts)
  full=subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(video),'-f','null','-'],capture_output=True,text=True,timeout=150)
  if full.returncode:raise ValueError('full MP4 decode failed')
  if not rendered.get('qa_passed'):raise ValueError('media-worker render QA failed')
  return rendered,subtitle_count

def publish_result(jid,manifest):
  (RENDER/jid/'universal-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
  shutil.rmtree(VISUAL/jid,ignore_errors=True);shutil.rmtree(VOICE/jid,ignore_errors=True);shutil.rmtree(ROOT/'tmp'/jid,ignore_errors=True)
  update(jid,status='ready',stage='review',progress=100,message='MP4 ready for review; listening approval pending',manifest=json.dumps(manifest,ensure_ascii=False),error=None)

def run_job(jid):
 j=get_job(jid);topic=j['topic'];lang=j['language'];duration=j['duration_s']
 try:
  connection=google_connection_status()
  if not connection['ready']:
   update(jid,status='needs_connection',stage='connection',progress=0,message=connection['message'],error=None);return
  # A business brief is the source. Never feed an advertising directive to full-text search.
  brief=promo_copy.parse(topic)
  if brief:
   import promotion
   publish_result(jid,promotion.make(sys.modules[__name__],jid,topic,lang,duration,brief))
   return
  update(jid,status='running',stage='research',progress=5,message='Finding cited facts in the selected language')
  sources=relevant_sources(load_sources(topic,lang,duration),topic,lang)
  if not sources:
   identifier=topic_identifier(topic)
   reference=identifier_article(identifier,lang) if identifier else {}
   if reference:
    language={'en':'English','pl':'Polish','ru':'Russian','uk':'Ukrainian'}[lang]
    message='Found '+reference['title']+', but no usable Wikipedia article for it in '+language+'.'
    partial={'sources':[reference],'resolved_topic':reference['title'],'input_reason':'source_language_unavailable'}
    update(jid,status='needs_input',stage='research',progress=0,message=message,error=None,manifest=json.dumps(partial,ensure_ascii=False));return
   partial={'input_reason':'source_not_found'}
   update(jid,status='needs_input',stage='research',progress=0,message='No usable Wikipedia source was found for this topic in the selected language.',error=None,manifest=json.dumps(partial,ensure_ascii=False));return
  if subject_rejected(topic,lang,sources[0].get('entity_profile',{}).get('id')):
   partial={'sources':[{'title':source['title'],'url':source['url']} for source in sources[:3]],'resolved_topic':sources[0]['title'],'resolved_entity_id':sources[0].get('entity_profile',{}).get('id'),'input_needed':'This source interpretation was rejected. Add context to specify the subject you mean.'}
   update(jid,status='needs_input',stage='research',progress=0,message=partial['input_needed'],error=None,manifest=json.dumps(partial,ensure_ascii=False));return
  example=operational_example(sources,topic,lang,duration)
  if example and not subject_rejected(topic,lang,example[0]['entity_profile'].get('id')):sources=example
  slots=plan_script(sources,topic,lang,duration)
  if not slots and not sources[0].get('translation_model') and not sources[0].get('question_topic'):
   translated=translated_research_sources(topic,lang,duration)
   if translated and not subject_rejected(topic,lang,translated[0].get('entity_profile',{}).get('id')):
    translated_slots=plan_script(translated,topic,lang,duration)
    if translated_slots:sources,slots=translated,translated_slots
  if not slots:
   partial={'input_reason':'source_scope_unavailable'}
   update(jid,status='needs_input',stage='research',progress=0,message='The sources could not support a complete script covering the requested focus and duration.',error=None,manifest=json.dumps(partial,ensure_ascii=False));return
  visual_state={}
  def before_send(planned_slots):
   from schematics import workflow_profile
   from storyboard import SceneUnavailable
   provenance=[beat_source(slot,sources[slot['source_index']]) for slot in planned_slots]
   shutil.rmtree(VISUAL/jid,ignore_errors=True)
   if sources[0].get('schematic_plan') or sources[0].get('primary_question_source') or explain.active(sources,topic,sys.modules[__name__]):
    prepared=prepare_mixed_visuals(jid,sources,topic,lang,duration,planned_slots,provenance)
   else:
    try:prepared=prepare_visuals(jid,sources,topic,lang,duration,planned_slots)
    except (ShotCapacityError,SceneUnavailable):
     if sources[0].get('operational_steps'):raise
     if black_hole_subject(sources[0].get('entity_profile',{})) and formation_request(sources,topic):
      shutil.rmtree(VISUAL/jid,ignore_errors=True)
      prepared=prepare_mixed_visuals(jid,sources,topic,lang,duration,planned_slots,provenance)
     else:
      if not workflow_profile(sources[0].get('entity_profile',{})):raise
      sources[0]['schematic_plan']=True
      raise SchematicPlanRequired('Plan distinct source-linked diagram scenes') from None
   visual_state.clear();visual_state.update(prepared)
   spoken=selected_voice_request(lang,' '.join(slot.get('spoken_text',slot['text']) for slot in planned_slots))['input']['text'];text_hash=hashlib.sha256(spoken.encode()).hexdigest()
   evidence={'phase':'images verified before synthesis','job_id':jid,'voice':SELECTED_VOICES[lang][1],'spoken_text':spoken,'text_sha256':text_hash,'beats':[{**{key:slot.get(key) for key in ('text','source_index','source_sentence','source_position','visual_targets')},**source_proof} for slot,source_proof in zip(planned_slots,provenance,strict=True)],'visuals':prepared['visual_rows'],'sources':[{'title':source['title'],'url':source['url'],'revision_url':source.get('revision_url')} for source in sources],'implementation_hashes':implementation_hashes()}
   evidence_dir=RENDER/jid;evidence_dir.mkdir(parents=True,exist_ok=True)
   evidence_path=evidence_dir/('verified-input-'+text_hash[:16]+'.json')
   temporary=evidence_path.with_suffix('.tmp');temporary.write_text(json.dumps(evidence,ensure_ascii=False,indent=2));temporary.replace(evidence_path)
  before_send.job_id=jid
  from storyboard import SceneUnavailable
  try:
   narration=prepare_selected_narration(sources,topic,lang,jid,duration,before_send=before_send)
  except (IllustratedNarrationUnavailable,ShotCapacityError,SceneUnavailable):
   with connect() as db:
    if db.execute('SELECT 1 FROM voice_attempts WHERE job_id=? LIMIT 1',(jid,)).fetchone():raise
   if sources[0].get('source_type')=='government occupation':
    alternatives=relevant_sources(load_wikipedia_sources(topic,lang,duration),topic,lang)
    if not alternatives or subject_rejected(topic,lang,alternatives[0].get('entity_profile',{}).get('id')):raise
    from occupational_sources import subject
    primary=alternatives[0]
    identity=[primary['title'],primary.get('visual_title',''),*primary.get('native_aliases',[])]
    if not any(grounding_terms(subject(topic),lang)<=grounding_terms(name,lang) for name in identity):raise
    primary['occupational_duties_only']=True
   else:
    alternatives=alternate_process_sources(topic,lang,duration,sources[0])
    if not alternatives or subject_rejected(topic,lang,alternatives[0].get('entity_profile',{}).get('id')):raise
   sources=alternatives
   SEARCH_QUERIES['commons'].clear()
   update(jid,message='Checking another cited source for a complete illustrated scenario')
   narration=prepare_selected_narration(sources,topic,lang,jid,duration,before_send=before_send)
  sources[0].pop('_fingerprints',None)
  slots,mp3,audio_ms,speech_ms,slot_targets,voice_audit=narration
  if visual_state.get('script')!=' '.join(slot['text'] for slot in slots):raise ValueError('prepared storyboard does not match the final narration')
  selected=visual_state['selected'];visual_rows=visual_state['visual_rows'];media_topic=visual_state['media_topic']
  visual_count=len(selected)
  beat_count=visual_state['beat_count'];beat_for_shot=visual_state['beat_for_shot'];shots_per_beat=visual_state['shots_per_beat'];first_shot=visual_state['first_shot']
  audio_sha=hashlib.sha256(mp3.read_bytes()).hexdigest();target=duration*1000;beat_starts=[sum(slot_targets[:i]) for i in range(beat_count)];cursor=0;scenes=[]
  from captions import aligned_cuts
  from schematics import transcript_aliases
  aliases=transcript_aliases(sources[0],lang,visual_state['script']) if sources[0].get('schematic_plan') else {}
  groups=aligned_cuts(jid,slots,shots_per_beat,beat_starts[1:]+[target],audio_ms,DATA/'alignments'/jid/'whisper.json',aliases)
  photo_index.align_details(selected,groups)
  visual_rows=[item['row'] for item in selected]
  cuts=[cue for group in groups for cue in group]
  for i,(item,(caption,end)) in enumerate(zip(selected,cuts,strict=True)):
   beat=beat_for_shot[i];spoken_end=min(target,slots[beat]['speech_end_ms']);speech_start=max(cursor,slots[beat]['speech_start_ms']);speech_end=min(end,spoken_end,audio_ms)
   original=item['path'].with_name('diagram.png' if item['row'].get('media_type')=='diagram' else 'frame.source')
   make_card(original,caption,item['path'],item['row'],position=(i+1,visual_count))
   item['row']['display_caption']=caption
   item['hash']=item['row']['asset_sha256']=hashlib.sha256(item['path'].read_bytes()).hexdigest()
   if speech_end<=speech_start:speech_start=cursor;speech_end=min(end,cursor+1)
   scenes.append({'scene_uuid':str(uuid.uuid4()),'shot_uuid':item['shot'],'visual_asset_id':str(uuid.uuid4()), 'media_type':item['row'].get('media_type','photo'),'asset_sha256':item['hash'],'asset_path':str(item['path']),'asset_width':1080,'asset_height':1920,'scene_order':i+1,'segment_start_ms':cursor,'segment_end_ms':end,'speech_start_ms':speech_start,'speech_end_ms':speech_end})
   cursor=end
  attribution=output_credits([sources[index] for index in sorted({slot['source_index'] for slot in slots})],visual_rows)
  rendered,subtitle_count=render_and_verify(jid,{'attribution':attribution,'input_audio_sha256':audio_sha,'audio_duration_ms':audio_ms,'target_duration_ms':target,'requested_duration_ms':duration*1000,'scenes':scenes},cuts)
  manifest={'version':'universal-2','subtitle_count':subtitle_count,'output_license':OUTPUT_LICENSE,'attribution':attribution,'implementation_hashes':implementation_hashes(),'job_id':jid,'topic':topic,'language':lang,'requested_duration_s':duration,'visual_search_topic':media_topic,'created_at':now(),'script':' '.join(x['text'] for x in slots),'resolved_topic':slots[0].get('resolved_topic',topic),'resolved_entity_id':sources[0].get('entity_profile',{}).get('id'),'script_mode':'source-grounded overview','llm_calls':0,'sources':[{'title':x['title'],'url':x['url'],'retrieval_note':x.get('retrieval_note'),'source_type':x.get('source_type','article'),'revision_id':x.get('revision_id'),'revision_url':x.get('revision_url'),'label':x.get('label'),'description':x.get('description')} for x in sources],'beats':[{'order':i+1,'caption':s['text'],**beat_source(s,sources[s['source_index']]),'source_title':sources[s['source_index']]['title'],'source_url':sources[s['source_index']]['url']} for i,s in enumerate(slots)],'visuals':[{'order':i+1,'provider':x['provider'],'provider_id':x['id'],'alt':x['alt'],'creator':x['creator'],'creator_url':x['creator_url'],'width':x.get('width'),'height':x.get('height'),'provider_page':x['source_url'],'license':x.get('license'),'license_url':x.get('license_url'),'changes':x.get('changes'),'search_query':x.get('query',topic),'caption':x['caption'],'display_caption':x['display_caption'],'source_article':x['article_url'],'source_title':x['article_title'],'asset_sha256':x['asset_sha256'],'media_type':x.get('media_type','photo'),'pixel_verification':x.get('pixel_verification'),'schematic_verification':x.get('schematic_verification'),'visual_target':x.get('visual_target'),'visual_role':x.get('visual_role')} for i,x in enumerate(visual_rows)],'narration':voice_audit,'render':rendered,'audit':{'shots_required':visual_count,'narration_beats':beat_count,'unique_assets':len({x['asset_sha256'] for x in visual_rows}),'images_per_narration_beat':shots_per_beat,'minimum_two_images_per_beat':all(count>=2 for count in shots_per_beat),'average_shot_duration_ms':target/visual_count,'source_count':len(sources),'all_visuals_have_provenance':all(x['source_url'] and x['article_url'] for x in visual_rows),'images_verified_before_voice':True, 'all_images_pixel_checked':all(x.get('pixel_verification',{}).get('passed') for x in visual_rows),'all_images_photographically_screened':all(x.get('pixel_verification',{}).get('photographic_screen',{}).get('passed') for x in visual_rows),'all_visuals_verified':all(x.get('schematic_verification',{}).get('passed') if x.get('media_type')=='diagram' else x['pixel_verification']['passed'] and x['pixel_verification'].get('photographic_screen',{}).get('passed') for x in visual_rows),'schematic_shots':sum(x.get('media_type')=='diagram' for x in visual_rows),'scene_plan_version':'source-linked-v3','source_linked_shots':sum(bool(x.get('visual_target')) for x in visual_rows),'establishing_shots':sum(x.get('visual_role')=='establishing' for x in visual_rows),'full_decode':True,'renderer_gates':rendered.get('qa_gates',{})},'retention_days':30}
  publish_result(jid,manifest)
 except promo_copy.Incomplete:
  partial={'input_reason':'promo_brief','script_mode':'user brief advertisement'}
  update(jid,status='needs_input',stage='brief',progress=0,message='Enter the product name and description in the narration language.',error=None,manifest=json.dumps(partial))
 except Exception as e:
  for p in (VISUAL/jid,VOICE/jid,ROOT/'tmp'/jid):shutil.rmtree(p,ignore_errors=True)
  stage=(get_job(jid) or {}).get('stage','unknown')
  problem=scrub_error(e)
  if 'OAUTH_GRANT_REJECTED' in problem or 'ACCESS_TOKEN_SCOPE_INSUFFICIENT' in problem:
   update(jid,status='needs_connection',stage='connection',progress=0,message='Reconnect the selected Google voice account before creating a new video.',error=None)
  else:update(jid,status='failed',stage=stage,progress=100,message='Stopped at '+stage,error=problem)
RENDER_MAX_BYTES=2*1024*1024*1024
CACHE_MAX_BYTES=512*1024*1024
DISK_RESERVE_BYTES=2*1024*1024*1024
def directory_bytes(path):
 total=0
 if not path.exists() or path.is_symlink():return 0
 for item in path.rglob('*'):
  try:
   if item.is_file() and not item.is_symlink():total+=item.stat().st_size
  except OSError:pass
 return total
def cleanup():
 cutoff=time.time()-30*86400;finished=[]
 with connect() as c:rows=c.execute("SELECT id,status,created_at,updated_at,review_status,manifest IS NOT NULL AS has_manifest FROM jobs WHERE status IN ('ready','failed','preflight_passed','expired')").fetchall()
 for row in rows:
  jid=safe_id(row['id'])
  if not jid or jid!=row['id']:continue
  try:created=datetime.fromisoformat(row['created_at']).timestamp();updated=datetime.fromisoformat(row['updated_at']).timestamp()
  except (TypeError,ValueError):continue
  path=RENDER/jid;alignment=DATA/'alignments'/jid
  if row['status']=='expired':
   if row['has_manifest']:update(jid,manifest=None)
   for target in (path,alignment):
    if target.exists() and not target.is_symlink():shutil.rmtree(target,ignore_errors=True)
   continue
  if row['status']=='failed':
   if updated<time.time()-86400:
    for target in (path,alignment,VISUAL/jid,VOICE/jid,ROOT/'tmp'/jid):
     if target.exists() and not target.is_symlink():shutil.rmtree(target,ignore_errors=True)
   continue
  if created<cutoff:
   try:
    for target in (path,alignment):
     if target.exists() and not target.is_symlink():shutil.rmtree(target)
    update(jid,status='expired',stage='expired',progress=100,message='MP4 expired after 30 days',manifest=None)
   except OSError:pass
   continue
  finished.append({'id':jid,'path':path,'created':created,'review':row['review_status'],'bytes':directory_bytes(path)+directory_bytes(alignment)})
 total=sum(item['bytes'] for item in finished)
 priority={'changes_requested':0,'pending':1,'approved':2}
 for item in sorted(finished,key=lambda x:(priority.get(x['review'],1),x['created'])):
  if total<=RENDER_MAX_BYTES:break
  try:
   for target in (item['path'],DATA/'alignments'/item['id']):
    if target.exists() and not target.is_symlink():shutil.rmtree(target)
   total-=item['bytes'];update(item['id'],status='expired',stage='expired',progress=100,message='MP4 removed under the 2 GB output retention limit',manifest=None)
  except OSError:pass
 cache=ROOT/'cache'
 if cache.exists():
  for path in cache.glob('*.json'):
   try:
    if not path.is_symlink() and time.time()-path.stat().st_mtime>86400:path.unlink()
   except OSError:pass
  files=[path for path in cache.glob('*.json') if not path.is_symlink()];total=sum(path.stat().st_size for path in files if path.exists())
  for path in sorted(files,key=lambda item:item.stat().st_mtime):
   if total<=CACHE_MAX_BYTES:break
   try:total-=path.stat().st_size;path.unlink()
   except OSError:pass
HTML=Path(__file__).with_name('index.html').read_text()
class Handler(BaseHTTPRequestHandler):
 def auth(self):
  return True
 def route(self):
  p=urllib.parse.urlsplit(self.path).path
  return (p[len(BASE_PATH):] or '/') if BASE_PATH and p.startswith(BASE_PATH) else p
 def json_out(self,status,obj):
  b=json.dumps(obj,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def body(self):
  n=int(self.headers.get('Content-Length','0'))
  if n<=0 or n>32768:raise ValueError('invalid request size')
  x=json.loads(self.rfile.read(n))
  if not isinstance(x,dict):raise ValueError('JSON object required')
  return x
 def do_GET(self):
  if self.route()=='/healthz':return self.json_out(200,{'status':'ok','service':'factory-universal','llm_calls':0})
  if not self.auth():return
  p=self.route()
  if p in ('/','/index.html'):
   b=HTML.encode();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-cache');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
  if p=='/api/provider-status':
   force=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('refresh',['0'])[0]=='1'
   return self.json_out(200,google_connection_status(force=force))
  api=sys.modules[__name__]
  if p=='/api/batches':
   with connect() as db:items=production.summaries(db)
   return self.json_out(200,{'batches':items})
  match=re.fullmatch(r'/api/batches/([0-9a-fA-F-]{36})(/archive)?',p)
  if match:
   bid=safe_id(match[1])
   if not bid:return self.json_out(404,{'error':'Batch not found'})
   try:
    info=production.detail(api,bid)
    if match[2]:return production.archive(api,self,info)
    return self.json_out(200,info)
   except production.Problem as error:return self.json_out(error.http,{'error':error.reason,'code':error.code})
  if p=='/api/jobs':
   view=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('view',['user'])[0]
   filters={'user':"origin='user' AND status!='expired'",'examples':"origin='test' AND status='ready' AND review_status!='changes_requested' AND json_extract(manifest,'$.narration.engine')='Google Cloud Text-to-Speech'",'tests':"origin='test'"}
   if view not in filters:return self.json_out(400,{'error':'unknown job view'})
   with connect() as c:
    c.execute('BEGIN')
    positions=production.queue_positions(c)
    rows=c.execute('SELECT * FROM jobs WHERE '+filters[view]+' ORDER BY created_at DESC,rowid DESC LIMIT 50')
    jobs=[production.compact(api,row,positions) for row in rows]
   return self.json_out(200,{'jobs':jobs,'view':view})
  m=re.fullmatch(r'/api/jobs/([0-9a-fA-F-]{36})(?:/(video|manifest|credits|captions))?',p)
  if m:
   jid=safe_id(m.group(1));j=get_job(jid) if jid else None
   if not j:return self.json_out(404,{'error':'job_not_found'})
   if m.group(2)=='video':
    f=RENDER/jid/'final.mp4'
    if not f.is_file():return self.json_out(404,{'error':'video_not_found'})
    size=f.stat().st_size;rg=self.headers.get('Range','');start=0;end=size-1;status=200
    if rg.startswith('bytes='):
     try:
      a,b=rg[6:].split('-',1);start=int(a or 0);end=min(int(b),size-1) if b else size-1
      if start<0 or start>=size or end<start:raise ValueError()
      status=206
     except Exception:self.send_response(416);self.send_header('Content-Range','bytes */'+str(size));self.end_headers();return
    self.send_response(status);self.send_header('Content-Type','video/mp4');self.send_header('Accept-Ranges','bytes');self.send_header('Content-Length',str(end-start+1));self.send_header('Content-Disposition','inline; filename="'+jid+'.mp4"')
    if status==206:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
    self.end_headers()
    with f.open('rb') as src:
     src.seek(start);remaining=end-start+1
     while remaining:
      b=src.read(min(1024*1024,remaining))
      if not b:break
      self.wfile.write(b);remaining-=len(b)
    return
   if m.group(2)=='captions':
    path=RENDER/jid/'captions.srt'
    if j['status']!='ready' or not path.is_file():return self.json_out(404,{'error':'captions_not_found'})
    data=path.read_bytes()
    self.send_response(200);self.send_header('Content-Type','application/x-subrip; charset=utf-8')
    self.send_header('Content-Disposition','attachment; filename="'+jid+'.srt"')
    self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
   if m.group(2) in {'manifest','credits'}:
    f=RENDER/jid/('credits.txt' if m.group(2)=='credits' else 'universal-manifest.json')
    if not f.is_file():return self.json_out(404,{'error':'manifest_not_found'})
    b=f.read_bytes();self.send_response(200);self.send_header('Content-Type','text/plain; charset=utf-8' if m.group(2)=='credits' else 'application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
   return self.json_out(200,public_job(j))
  return self.json_out(404,{'error':'not_found'})
 def do_POST(self):
  if not self.auth():return
  p=self.route()
  try:b=self.body()
  except Exception as e:return self.json_out(400,{'error':str(e)})
  if p in {'/api/jobs','/api/batches'}:
   try:result=production.enqueue(sys.modules[__name__],b,p=='/api/batches')
   except production.Problem as error:return self.json_out(error.http,{'error':error.reason,'code':error.code})
   except sqlite3.Error:return self.json_out(503,{'error':'Queue temporarily unavailable'})
   return self.json_out(202,result)
  m=re.fullmatch(r'/api/jobs/([0-9a-fA-F-]{36})/subject',p)
  if m:
   jid=safe_id(m.group(1));j=get_job(jid) if jid else None
   if not j:return self.json_out(404,{'error':'job_not_found'})
   entity_id=(j.get('manifest') or {}).get('resolved_entity_id')
   try:reject_subject(j['topic'],j['language'],entity_id)
   except ValueError as error:return self.json_out(400,{'error':str(error)})
   update(jid,review_status='changes_requested',review_note='Wrong source subject')
   return self.json_out(200,{'ok':True})
  m=re.fullmatch(r'/api/jobs/([0-9a-fA-F-]{36})/review',p)
  if m:
   jid=safe_id(m.group(1));j=get_job(jid) if jid else None
   if not j:return self.json_out(404,{'error':'job_not_found'})
   state=str(b.get('status') or '')
   if state not in {'approved','changes_requested'}:return self.json_out(400,{'error':'review status must be approved or changes_requested'})
   update(jid,review_status=state,review_note=str(b.get('note') or '')[:500]);return self.json_out(200,{'ok':True})
  return self.json_out(404,{'error':'not_found'})
 def log_message(self,*args):return
if __name__=='__main__':
 if len(sys.argv)==3 and sys.argv[1]=='--run-job':
  jid=safe_id(sys.argv[2])
  if not jid:raise SystemExit('invalid job id')
  run_job(jid)
 else:
  init_db();cleanup()
  threading.Thread(target=production.consume,args=(sys.modules[__name__],),daemon=True,name="studio-worker").start()
  ThreadingHTTPServer(('0.0.0.0',3000),Handler).serve_forever()
