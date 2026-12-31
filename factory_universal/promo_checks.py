"""Offline checks for advertising intent, copy selection, budget safety and local artwork."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import app
import promo_copy
import promotion

BRIEF='Сделай рекламу приложения pass polish, приложение это симулятор экзамена по польскому для иностранцов'
SAMPLES = {
    'uk':'Реклама: Пан Ранок — доставка свіжої випічки в офіси',
    'ru':'Реклама: Верба — доставка свежего хлеба в офис',
    'en':'Ad: Sun Book — an app for organizing reading lists',
    'pl':'Reklama: Bukiet — dostawa kwiatów do biur',
}


class PromoTests(unittest.TestCase):
    def test_command_is_a_brief(self):
        for command in [BRIEF,'Реклама: Pass Polish — симулятор экзамена по польскому для иностранцев',
                      'Створи рекламу застосунку Pass Polish, симулятор іспиту з польської для іноземців',
                      'Make an ad for the app Pass Polish, a Polish language exam simulator for foreigners',
                      'Stwórz reklamę aplikacji Pass Polish, symulator egzaminu z języka polskiego dla cudzoziemców']:
            with self.subTest(command=command):
                parsed=promo_copy.parse(command)
                self.assertEqual((parsed.brand,parsed.kind,parsed.foreigners),('Pass Polish','exam',True))
                lines,_=promo_copy.sentences(parsed,'uk')
                self.assertIn('іноземців',lines[1]['text'])
                self.assertNotIn('іноземців',promo_copy.sentences(promo_copy.parse('Реклама: Test — симулятор іспиту з польської мови'),'uk')[0][1]['text'])
        self.assertEqual(promo_copy.parse('Ad: n8n — business process automation').brand,'n8n')
        self.assertTrue(promo_copy.parse('Реклама: n8n — автоматизация вашей фирмы').automation)
        self.assertEqual(promo_copy.parse('Ad: Go — exam preparation').kind,'product')

    def test_typography_and_short_brief(self):
        from promo_art import _fit
        title='Автоматизація для бізнесу'
        rows,font,leading=_fit(title,935,346,142,38,3)
        self.assertEqual(' '.join(rows),title)
        self.assertLessEqual(len(rows)*leading,346)
        self.assertTrue(all(font.getlength(line)<=935 for line in rows))
        self.assertEqual(promo_copy.parse('Сделай рекламу приложения Bright Day для планирования встреч').brand,'Bright Day')

    def test_regular_topic(self):
        for topic in ('Реклама в Древнем Риме','Как работает реклама', 'Ad hoc networking','Advertising in history',
                      'История польского языка','Польська мова','Как образуются нейтронные звезды'):
            self.assertIsNone(promo_copy.parse(topic),topic)

    def test_no_research_or_media_search_even_on_missing_details(self):
        with patch.object(app,'google_connection_status',return_value={'ready':True}), \
             patch.object(app,'load_sources',side_effect=AssertionError('unexpected research')) as research, \
             patch.object(app,'discover_photos',side_effect=AssertionError('unexpected search')) as stock, \
             patch.object(app,'get_job') as get, patch.object(app,'update') as update, \
             patch.object(promotion,'make',return_value={'script_mode':'user brief advertisement'}) as make, \
             patch.object(app,'publish_result') as publish:
            get.return_value=dict(topic=BRIEF,language='uk',duration_s=45)
            jid=str(uuid4())
            app.run_job(jid)
            make.assert_called_once()
            publish.assert_called_once_with(jid,make.return_value)
            get.return_value=dict(topic='Сделай рекламу приложения',language='uk',duration_s=45)
            app.run_job(jid)
            self.assertEqual(update.call_args.kwargs['status'],'needs_input')
            self.assertEqual(json.loads(update.call_args.kwargs['manifest'])['input_reason'],'promo_brief')
            self.assertEqual(make.call_count,1)
            research.assert_not_called()
            stock.assert_not_called()

    def test_planner_tracks_language_duration_and_product(self):
        rates={'uk':68,'ru':76,'en':61,'pl':75}
        for lang in app.LANGS:
            for topic in (SAMPLES[lang], BRIEF, 'Реклама: n8n — автоматизация вашей фирмы'):
                brief=promo_copy.parse(topic)
                rows,aliases=promo_copy.sentences(brief,lang)
                self.assertEqual(len(rows),20)
                for seconds in sorted(app.DURATIONS):
                    with self.subTest(topic=topic,lang=lang,seconds=seconds), patch.object(app,'natural_char_rate',return_value=rates[lang]):
                        result,text,digest=promotion.choose(app,brief,rows,lang,seconds,set(),[])
                        self.assertTrue(seconds//5<=len(result)<=seconds*2//5)
                        self.assertEqual(len(result),len(set(r['text'] for r in result)))
                        self.assertIn(brief.brand,result[1]['text'])
                        self.assertIn(brief.brand,result[-1]['text'])
                        self.assertEqual(digest,hashlib.sha256(text.encode()).hexdigest())
                        self.assertFalse(any('Pass Polish' in r['text'] for r in result) and 'Pass Polish'!=brief.brand)

    def test_local_artwork_and_measured_adjustment(self):
        brief=promo_copy.parse(BRIEF)
        rows,_=promo_copy.sentences(brief,'uk')
        with patch.object(app,'natural_char_rate',return_value=68):
            a,text,digest=promotion.choose(app,brief,rows,'uk',45,set(),[])
            b,shorter,new=promotion.choose(app,brief,rows,'uk',45,{digest},[(text,46900)])
            self.assertNotEqual(digest,new)
            self.assertLess(len(shorter),len(text))
            self.assertIn('Пас Поліш',shorter)
        with tempfile.TemporaryDirectory() as temp, patch.object(app,'VISUAL',Path(temp)),patch.object(app,'update'):
            cards=promotion.art(app,str(uuid4()),brief,'uk',b[:3],'local')
            self.assertEqual(len(set(c['asset_sha256'] for c in cards)),3)
            self.assertTrue(all(c['artwork_verification']['passed'] for c in cards))
            self.assertEqual([c['caption'] for c in cards],[s['text'] for s in b[:3]])


if __name__=='__main__':
    unittest.main()
