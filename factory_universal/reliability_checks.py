"""Offline regression checks for the Studio worker. Never sends TTS or creates live jobs."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import uuid

import app
import stock
import explain
import photo_index
import sqlite3
import captions
import cosmology
from storyboard import SceneUnavailable


class Reliability(unittest.TestCase):
    def test_recover_by_entity_across_languages(self):
        db=sqlite3.connect(':memory:')
        db.execute('create table jobs (status, review_status, manifest)')
        def insert(entity,files,review='pending'):
            data={'resolved_entity_id':entity,'visuals':files}
            db.execute("insert into jobs values ('ready',?,?)",(review,json.dumps(data)))
        photo={'provider':'commons','provider_id':'53','pixel_verification':{'passed':True,'photographic_screen':{'passed':True}}}
        insert("Q123",[photo,photo,dict(photo,provider_id='8',provider='pexels'),dict(photo,provider_id='2',pixel_verification={})])
        insert("Q123",[dict(photo,provider_id='9')],"changes_requested")
        insert("Q124",[dict(photo,provider_id='21')])
        self.assertEqual(photo_index.previous_ids(db,"Q123"),['53'])
        self.assertEqual(photo_index.previous_ids(db,None),[])
        db.close()

    def test_linked_source_requires_same_entity(self):
        src={'entity_profile':{'id':'Q2'},'url':'https://uk.wikipedia.org/wiki/Test','visual_title':'Earth'}
        def query(entity):
            return {'query':{'pages':[{'lastrevid':123,'pageprops':{'wikibase_item':entity}}]}}
        with patch.object(app,'cache_fetch',side_effect=lambda key,f:f()), patch.object(app,'http_json',side_effect=[query('Q4'),query('Q2')]), patch.object(app,'article_photo_candidates',return_value=['pass']) as files:
            self.assertEqual(photo_index.linked_photos(app,src),[])
            self.assertEqual(photo_index.linked_photos(app,src),['pass'])
            files.assert_called_once()
            self.assertEqual(files.call_args.args[0]['revision_id'],123)

    def test_science_requires_matching_process(self):
        text="Коли температура ядра зростає, електрони й протони через електронне захоплення об’єднуються в нейтрони, вивільняючи потік нейтрино."
        self.assertEqual(list(dict(explain.views(text,text,'uk'))),['capture','neutrinos'])
        self.assertFalse(explain.views(text,'The core is dense.','uk'))
        self.assertFalse(explain.views(text,text.replace('об’єднуються','не об’єднуються'),'uk'))
        self.assertFalse(explain.views("Зоря обертається.",text,'uk'))

    def test_stock_license_and_identity(self):
        item={'id':123,'type':'photo','user':'Photo Author','user_id':432,'tags':'waterfall, nature',
              'pageURL':'https://pixabay.com/photos/waterfall-123/','imageWidth':1600,'imageHeight':1200,
              'largeImageURL':'https://cdn.pixabay.com/photo/waterfall.jpg'}
        records=stock.candidates('pixabay',{'hits':[item,item,dict(item,id=234,isAiGenerated=True),
                  dict(item,id=321,tags='AI generated'),dict(item,id=345,user=''),
                  dict(item,id=432,largeImageURL='https://invalid.test/a.jpg')]},'waterfall')
        self.assertEqual([r['id'] for r in records],['123'])
        self.assertEqual(records[0]['license'],'Pixabay Content License')
        self.assertTrue(records[0]['creator_url'].endswith('-432/'))
        self.assertNotEqual(app.output_credits([],records)['media'][0]['license'],app.OUTPUT_LICENSE['name'])
        for profile in ({'id':'Q42','name':'Example','kind':'human'},{'id':'Q4202','kind':'concept','name':'neutron star'},
                        {'id':'Q1','kind':'entity','name':'Example','visual_description':'a spiral galaxy'}):
            self.assertFalse(photo_index.supports_stock(app,profile,[{'text':'An example.'}]))

    def test_stock_wallpaper_is_not_a_photo(self):
        for provider in ('pixabay','pexels'):
            self.assertFalse(app.photographic_metadata(dict(provider=provider,alt='abstract, free background, rainbow, pattern, lines, wallpaper')))
            self.assertFalse(app.photographic_metadata(dict(provider=provider,alt='geometric patterns in rainbow colours')))
            self.assertTrue(app.photographic_metadata(dict(provider=provider,alt='A rainbow over a beach, cliffs in the background.')))

    def test_symbols_do_not_depict_natural_phenomena(self):
        for alt in ('Flying rainbow flag at Taiwan Pride', 'File:Inca rainbow flags.jpg Wiphala', 'Прапор веселки'):
            self.assertTrue(photo_index.metaphorical_use({'name':'rainbow'}, {'alt':alt}))
            self.assertFalse(photo_index.metaphorical_use({'name':'rainbow flag'}, {'alt':alt}))
        self.assertFalse(photo_index.metaphorical_use({'name':'rainbow'}, {'alt':'A double rainbow in Seattle'}))

    def test_detail_matches_actual_subtitle(self):
        daylight = dict(provider='pexels',id='41',alt='A rainbow in a bright sky',height=1000,width=800)
        night = dict(provider='commons',id='43',alt='Moonbow over castle',height=800,width=900)
        slots=[dict(text='Зір людини. Місячна веселка виглядає білястою.',entity_profile={'name':'rainbow'}) for _ in range(3)]
        candidates=[daylight]
        with patch.object(app,'category_photos',return_value=[night]):
            photo_index.bind_details(app,slots,[0,0,0],candidates)
        self.assertEqual(len(candidates),2)
        self.assertEqual(app.photo_score(daylight,slots[0],'rainbow'),-1)
        self.assertGreater(app.photo_score(night,slots[0],'rainbow'),0)
        self.assertNotIn('detail',slots[1])
        selected=[{'row':{'detail':'rainbow'}},{'row':{}},{'row':{}},{'row':{'next':1}}]
        groups=[[('Зір людини.',1000),('Місячна',2000),('веселка виглядає білястою.',3000)],[('Інша тема.',4000)]]
        photo_index.align_details(selected,groups)
        self.assertEqual(selected[2]['row']['detail'],'rainbow')
        self.assertEqual(selected[3]['row'],{'next':1})

    def test_stock_backoff(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app,'ROOT',Path(tmp)), patch.object(app,'SETTINGS',{'broker_token':'fixture'}), patch.object(stock.urllib.request,'urlopen') as remote:
            remote.return_value.__enter__.return_value.read.return_value=b'{"status":429,"headers":{"x-ratelimit-reset":"90"}}'
            for topic in ('waterfall','rain'):
                with self.assertRaises(app.ImageServiceError) as caught:stock.search(app,topic)
                self.assertEqual(caught.exception.status,429)
            self.assertEqual(stock.search(app,'fog'),[])
            self.assertEqual(remote.call_count,2)
            self.assertEqual([json.loads(call.args[0].data)['provider'] for call in remote.call_args_list],
                             ['pexels','pixabay'])

    def test_stock_fallback_and_cache(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app,'ROOT',Path(tmp)), patch.object(app,'SETTINGS',{'broker_token':'fixture'}), patch.object(stock.urllib.request,'urlopen') as remote:
            remote.return_value.__enter__.return_value.read.side_effect=[
                b'{"status":403}', b'{"status":200,"body":{"hits":[]},"headers":{"x-ratelimit-remaining":"80"}}',b'{"status":403}']
            for topic in ('waterfall','Waterfall'):
                self.assertEqual(stock.search(app,topic),[])
            self.assertEqual(remote.call_count,3)
            cached=json.loads(next((Path(tmp)/'cache').glob('*.json')).read_text())
            self.assertEqual(cached['headers']['x-ratelimit-remaining'],'80')

    def test_parenthetical_lead(self):
        for note in ("англ. Big Bang", "лат. A. test", "fr. essai", "e.g. 3.14"):
            lead = f"An example ({note}) describes the subject."
            self.assertEqual(app.sentences(lead+" Another fact."), [lead, "Another fact."])

    def test_subject(self):
        for topic in ("Як виник Всесвіт?", "как появилась наша Вселенная", "How did our universe begin?", "Wielki Wybuch"):
            self.assertTrue(cosmology.origin_question(topic))
        self.assertFalse(cosmology.origin_question("Как образовалась Вселенная Толкина?"))
        self.assertFalse(cosmology.origin_question("Big Bang Theory cast"))
        with patch.object(app, "load_wikipedia_sources", return_value=[
            {"title":"Великий вибух","entity_profile":{"id":"Q42"}}]):
            self.assertEqual(app.load_sources("как возникла вселенная","uk",45),[])
        source = [{"primary_question_source":True}]
        self.assertFalse(app.script_covers_identifier_scope(source,"Big Bang","en",[{"text":"An explosion releases energy."}]))

    def test_reject_omitted_comparisons(self):
        self.assertTrue(app.context_dependent_sentence("Some organisms employ even more radical variants of photosynthesis."))
        self.assertTrue(app.context_dependent_sentence("The reaction is discussed below."))
        self.assertFalse(app.context_dependent_sentence("In plants, algae, and cyanobacteria, photosynthesis releases oxygen."))

    def test_numeric_graphics(self):
        caption = "Приблизно через 380 тисяч років після Великого Вибуху температура знизилася до 3000 Кельвінів."
        self.assertEqual(len(cosmology.views(caption,caption)), 2)
        self.assertFalse(cosmology.views(caption, caption.replace("380","390")))
        self.assertFalse(cosmology.views(caption, caption.replace("знизилася","зросла")))
        self.assertFalse(cosmology.views("Gravity was important.", caption))

    def test_lower_density_before_dropping_a_fact(self):
        slots=[{"text":"Opening sentence.","source_index":0,"source_sentence":"Opening sentence."},
               {"text":"Second sentence.","source_index":0,"source_sentence":"Second sentence."}]
        error=SceneUnavailable(slots[1],"Too few preferred shots")
        error.beat_index=1
        error.verified_in_beat=1
        with patch.object(app,"_prepare_visuals",side_effect=[error,{"selected":"ok"}]) as draw, patch.object(app.shutil,"rmtree"):
            self.assertEqual(app.prepare_visuals("test",[{}],"Test","en",30,slots),{"selected":"ok"})
            self.assertEqual([attempt.args[6] for attempt in draw.call_args_list],[12,6])

    def test_city_context(self):
        profile={"kind":"entity","name":"Example","visual_description":"capital city"}
        self.assertTrue(app.incidental_place_event("Po II wojnie światowej odbudowano centrum.","Example",profile))
        scene={"text":"Example is a capital city.","entity_profile":profile}
        media={"provider":"commons","alt":"Example","depiction":"File:Example 1945.jpg",
               "categories":["Category:Example"],"width":900,"height":1200}
        self.assertLess(app.photo_score(media,scene,"Example"),0)
        self.assertGreaterEqual(app.photo_score({**media,"depiction":"File:Example 2025.jpg"},scene,"Example"),0)

    def test_planet_file_identity(self):
        profile={"name":"Mars","visual_description":"fourth planet from the Sun","kind":"entity","commons_category":"Mars (planet)"}
        media={"depiction":"File:PIA12345.jpg","creator":"NASA/JPL","alt":"Crater rim seen from orbit",
               "categories":["Category:Mars landscapes"],"provider":"commons","width":900,"height":1200}
        slot={"entity_profile":profile,"text":"The rocky surface of Mars.","source_driven":True}
        self.assertGreaterEqual(app.photo_score(media,slot,"Mars"),0)
        self.assertLess(app.photo_score({**media,"categories":["Category:Venus landscapes"]},slot,"Mars"),0)
        self.assertLess(app.photo_score({**media,"alt":"A simulated landscape."},slot,"Mars"),0)
        self.assertFalse(app.institutional_gallery_photo({**media,"creator":"Private"},profile))

    def test_sequence_and_still(self):
        title="Dust Storm on Mars, Amazonis Planitia - ESA Mars Express"
        def origins(name):
            return app.photo_origins({"provider":"commons","depiction":"File:"+name,"creator":"A"})
        still=origins(title+" (54564338572).jpg")
        self.assertTrue(still & origins("Video - "+title+" (54565399164).jpg"))
        self.assertFalse(still & origins(title.replace("Amazonis Planitia","Olympus Mons")+" (54565399164).jpg"))
        self.assertFalse(origins("Mars (54565399164).jpg") & origins("Mars (54564338572).jpg"))

    def test_asset_metadata(self):
        image = {"depiction":"File:Galaxy field.jpg","alt":"Hubble Deep Field galaxies observed by NASA."}
        self.assertGreater(cosmology.observation_score(image),0)
        self.assertLess(cosmology.observation_score({**image,"alt":image["alt"]+" The arrow points to a source."}),0)
        self.assertFalse(app.photographic_metadata({"alt":"A simulated view of a galaxy"}))
        self.assertLess(app.photo_score(image,{"cosmology":"cooling"},"Big Bang"),0)

    def test_matching(self):
        a,b,c = (("pair",(i,"Test")) for i in "ABC")
        slots=[{"source_index":0,"source_sentence":"Test sentence","text":"Test sentence"}]*3
        self.assertEqual(app.assign_diagrams([[a,b],[a,c],[a,c]],list(enumerate(range(3))),slots),[b,c,a])
        with self.assertRaises(SceneUnavailable):
            app.assign_diagrams([[a],[a]],[(0,0),(1,1)],slots)

    def test_api_error_does_not_poison_cache(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app,"ROOT",Path(tmp)):
            key="commons-v4|20|test"
            path=Path(tmp)/"cache"/(hashlib.sha256(key.encode()).hexdigest()+".json")
            problem={"error":{"code":"cirrussearch-too-busy-error"}}
            with patch.object(app,"http_json",side_effect=[problem,{"query":{"pages":{}}}]) as remote:
                with self.assertRaises(app.WikiServiceError):
                    app.commons_search("test")
                self.assertFalse(path.exists())
                path.write_text(json.dumps(problem))
                self.assertEqual(app.commons_search("test"),[])
                self.assertIn("query",json.loads(path.read_text()))
                self.assertEqual(app.commons_search("test"),[])
                self.assertEqual(remote.call_count,2)

    def test_search_failure_uses_direct_access(self):
        article = "<p>" + "Earth is a planet with oceans and continents. "*8 + "</p>"
        replies = [app.WikiServiceError({"code":"cirrussearch-too-busy-error"}),
                   {"query":{"pages":[{"pageid":1,"title":"Earth"}]}},
                   {"parse":{"title":"Earth","text":{"*":article}}}]
        with patch.object(app,"http_json",side_effect=replies) as remote:
            self.assertEqual(app.wikipedia("Earth","en")[0]["title"],"Earth")
            self.assertIn("titles=Earth",remote.call_args_list[1].args[0])
        with patch.object(app,"http_json",side_effect=app.WikiServiceError({"code":"ratelimited"})) as remote:
            with self.assertRaises(app.WikiServiceError):
                app.wikipedia("Earth","en")
            self.assertEqual(remote.call_count,1)

    def test_free_ledger(self):
        for sku,ceiling in app.VOICE_CEILINGS.items():
            for used in (ceiling-10,ceiling-9):
                cursor=Mock()
                cursor.fetchone.side_effect=[(True,ceiling*2,ceiling*2),(used,)]
                if used==ceiling-10:
                    app.check_voice_allowance(cursor,sku,10)
                else:
                    with self.assertRaisesRegex(ValueError,"Free monthly"):
                        app.check_voice_allowance(cursor,sku,10)
                self.assertIn("FOR UPDATE",cursor.execute.call_args_list[0].args[0])
        for settings in (None,(False,1000,900),(True,1000,0),(True,1000,2000)):
            cursor=Mock()
            cursor.fetchone.side_effect=[settings,(895,)]
            with self.assertRaises(ValueError):
                app.check_voice_allowance(cursor,"chirp3_hd",10)

    def test_short_overview_no_tts(self):
        src=[{"entity_profile":{"id":"Q2"}}]
        with patch.object(app,"out_of_window_narrations",return_value=set()), \
             patch.object(app,"completed_narration_plan",return_value=None), \
             patch.object(app,"plan_script",return_value=[{"text":"Far too short."}]), \
             patch.object(app,"natural_duration_ms",return_value=9000), \
             patch.object(app,"google_voice_once") as voice:
            with self.assertRaisesRegex(ValueError,"too short"):
                app.prepare_selected_narration(src,"Test","uk","no-job",45)
            voice.assert_not_called()

    def test_comparisons_and_centuries(self):
        for source, spoken in (("В 160 раз меньше.", "В сто шестьдесят раз меньше."),
                               ("в 23 раза", "в двадцать три раза"),
                               ("в 915 раз", "в девятьсот пятнадцать раз"),
                               ("конец XIX — середину XX века", "конец девятнадцатого — середину двадцатого века")):
            self.assertEqual(captions.spoken_form(source,"ru"),spoken)
            self.assertEqual(captions.spoken_form(spoken,"ru"),spoken)
        for text in ("В 160 году", "в 1,5 раза", "XX век", "Генрих XV", "в 143 разделах"):
            self.assertEqual(captions.spoken_form(text,"ru"),text)

    def test_changed_reading_has_a_new_identity(self):
        title="Марс"
        display="Давление на Марсе в 160 раз меньше земного."
        src=[{"url":"article","text":display,"entity_profile":{"id":"Q111"}}]
        original=hashlib.sha256(display.encode()).hexdigest()
        voice={"voice":app.SELECTED_VOICES["ru"][1],"audio_duration_ms":14500,"audio_tempo_factor":1.0,
               "sha256":"a"*64,"attempts":[{"text_sha256":original,"audio_sha256":"a"*64}]}
        beat={"source_url":"article","caption":display,"source_span":display,"source_start":0}
        def row():
            previous={"resolved_entity_id":"Q111","beats":[beat],"narration":voice}
            return {"topic":title,"manifest":json.dumps(previous),"review_status":"pending"}
        with patch.object(app,"prior_ready_jobs",return_value=[row()]) as prior, patch.object(app,"connect") as db:
            db.return_value.__enter__.return_value.execute.return_value.fetchall.return_value=[]
            slots=app.completed_narration_plan(src,title,"ru",15)
            self.assertTrue(slots[0]["unmeasured_pronunciation"])
            changed=app.narration_digest("ru",slots)
            self.assertNotEqual(changed,original)
            self.assertIsNone(app.completed_narration_plan(src,title,"ru",15,excluded={changed}))
            voice["attempts"][0]["text_sha256"]=changed
            prior.return_value.append(row())
            matched=app.completed_narration_plan(src,title,"ru",15)
            self.assertNotIn("unmeasured_pronunciation",matched[0])

    def test_spoken_tenths(self):
        text = "Це сталося на ранній стадії розширення Всесвіту приблизно 13,8 мільярда років тому."
        speech = text.replace("13,8","13 цілих 8 десятих")
        self.assertEqual(app.selected_voice_request("uk",text)["input"]["text"],speech)
        self.assertEqual(captions.spoken_form(speech,"uk"),speech)
        self.assertEqual(captions.spoken_form(text,"ru"),text)
        self.assertEqual(captions.spoken_form("1,2 мільйона","uk"),"одна ціла дві десятих мільйона")
        self.assertEqual(captions.spoken_form("22,5 мільйона","uk"),"двадцять дві цілих 5 десятих мільйона")
        for value in ("13,81 мільярда","13,8 тисячі", "122,5 мільйона"):
            self.assertEqual(captions.spoken_form(value,"uk"),value)
        slots=[{"language":"uk","text":text}]
        self.assertEqual(app.narration_digest("uk", slots),hashlib.sha256(speech.encode()).hexdigest())
        with tempfile.TemporaryDirectory() as tmp:
            raw=Path(tmp)/"whisper.json"
            raw.write_text("{}")
            with patch.object(captions,"_build_scene_timings",return_value={"scene_timings":[{"end_ms":4100},{"start_ms":4300}]}) as align:
                cuts=captions.aligned_cuts(str(uuid.uuid4()),slots,[2],[9000],8600,raw)[0]
                self.assertEqual(" ".join(line for line,end in cuts),text)
                self.assertEqual(align.call_args.args[0],speech)
                self.assertEqual(" ".join(row["narration"] for row in align.call_args.args[1]),speech)

    def test_caption_timing(self):
        text = "Приблизно через 380 тисяч років після Великого Вибуху температура знизилася до 3000 Кельвінів."
        parts = captions.phrases(text,2)
        self.assertEqual(" ".join(parts),text)
        self.assertTrue(any("Великого Вибуху" in part for part in parts))
        jid=str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as tmp:
            raw=Path(tmp)/"whisper.json"
            raw.write_text("{}")
            slots=[{"text":text}]
            self.assertEqual(captions.aligned_cuts(jid,slots,[2],[9000],8600,raw),[[(text,4500),(text,9000)]])
            with patch.object(captions,"_build_scene_timings",return_value={"scene_timings":[{"end_ms":4750},{"start_ms":4850}]}):
                cuts=captions.aligned_cuts(jid,slots,[2],[9000],8600,raw)[0]
                self.assertEqual(cuts,[(parts[0],4800),(parts[1],9000)])
            srt=Path(tmp)/"captions.srt"
            self.assertEqual(captions.write_srt(srt,cuts),2)
            self.assertIn("00:00:04,800 --> 00:00:09,000",srt.read_text())
            self.assertEqual(captions.write_srt(srt,[("Same",1500),("Same",60000)]),1)
            self.assertIn("00:01:00,000",srt.read_text())

    def test_new_recording_cannot_reuse_timestamps(self):
        with patch.object(app,"connect") as db:
            self.assertIsNone(app.reuse_alignment("no-job","en","Test",[],{"provider_send":True},{}))
            db.assert_not_called()


if __name__=="__main__":
    unittest.main()
