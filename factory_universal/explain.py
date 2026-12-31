"""Cited physical processes and mixed photo/diagram planning."""
from itertools import combinations
import re

# Both the exact passage and the display sentence must support the drawing.
# Each rule is independent of the language in which the user typed a question.
CORE = r"(?:cores?|ядер|ядр\w*|jądr\w*)"
STAR = r"(?:stars?|stellar|зор\w*|зір\w*|зв[её]зд\w*|gwiazd\w*)"
NEUTRON = r"(?:neutrons?|нейтрон\w*|neutron\w*)"
SUPERNOVA = r"(?:supernov\w*|наднов\w*|сверхнов\w*|supernow\w*)"
COLLAPSE = r"(?:collaps\w*|колапс\w*|коллапс\w*|zapad\w*)"
FUEL = r"(?:nuclear fuel|ядерн\w* палив\w*|ядерн\w* топлив\w*|paliw\w* jądrow\w*)"
NEUTRINO = r"(?:neutrinos?|нейтрино|neutrin\w*)"
RULES = {
    'iron_core': (STAR, CORE, r"iron|заліз\w*|желез\w*|żelaz\w*", r"rich|багат\w*|богат\w*|bogat\w*"),
    'fuel': (CORE, FUEL, r"exhaust\w*|runs? out|вичерпу\w*|исчерп\w*|wyczerp\w*",
             r"pressure|тиск\w*|давлен\w*|ciśnieni\w*", r"support\w*|підтрим\w*|поддерж\w*|podtrzym\w*"),
    'capture': (r"electrons?|електрон\w*|электрон\w*|elektron\w*", r"protons?|протон\w*|proton\w*",
                r"capture|захоплен\w*|захват\w*|wychwyt\w*", NEUTRON, NEUTRINO),
    'neutrinos': (NEUTRON, NEUTRINO, r"burst|flux|stream|потік|поток\w*|strumie\w*"),
    'ejecta': (STAR, SUPERNOVA, r"envelope|shell|оболон\w*|оболоч\w*|powłok\w*",
               r"eject\w*|expel\w*|blow\w*|викида\w*|выбрасыва\w*|wyrz\w*"),
}
LABELS = {
    'uk': (('Зоря','Ядро, багате на залізо'),('Ядерне паливо вичерпується','Тиск підтримує ядро'),
           ('Електрон + протон','Нейтрон + нейтрино'),('Нейтрони','Потік нейтрино'),
           ('Вибух наднової','Викид оболонки'),('Нейтронна зоря','Зовнішня оболонка')),
    'ru': (('Звезда','Богатое железом ядро'),('Ядерное топливо исчерпано','Давление поддерживает ядро'),
           ('Электрон + протон','Нейтрон + нейтрино'),('Нейтроны','Поток нейтрино'),
           ('Взрыв сверхновой','Выброс оболочки'),('Нейтронная звезда','Внешняя оболочка')),
    'pl': (('Gwiazda','Jądro bogate w żelazo'),('Paliwo jądrowe wyczerpane','Ciśnienie podtrzymuje jądro'),
           ('Elektron + proton','Neutron + neutrino'),('Neutrony','Strumień neutrin'),
           ('Wybuch supernowej','Wyrzut otoczki'),('Gwiazda neutronowa','Zewnętrzna otoczka')),
    'en': (('Star','Iron-rich core'),('Nuclear fuel exhausted','Pressure supports the core'),
           ('Electron + proton','Neutron + neutrino'),('Neutrons','Neutrino outflow'),
           ('Supernova explosion','Envelope ejected'),('Neutron star','Outer envelope')),
}
LAYOUTS = (*RULES, 'remnant')


def matches(text, *patterns):
    return all(re.search(r'\b(?:'+p+r')\b', text, re.I) for p in patterns)


def views(text, span, lang):
    labels = dict(zip(LAYOUTS, LABELS[lang], strict=True))
    for value in (text, span):
        if re.search(r"\b(?:not|never|не|ні|без|nie|without|merger\w*|зіткнен\w*|злиття|слияни\w*)\b", value, re.I):
            return []
    kinds = [key for key, patterns in RULES.items() if all(matches(s,*patterns) for s in (text,span))]
    if 'ejecta' in kinds and all(matches(s, r'neutron star|нейтрон\w* (?:зор\w*|зв[её]зд\w*)|gwiazd\w* neutron\w*',
                                          r'leav\w*|залишаючи|оставляя|pozostaw\w*') for s in (text,span)):
        kinds.append('remnant')
    # A neutrino burst during ejection is not an electron-capture diagram.
    if 'capture' not in kinds and 'neutrinos' in kinds:
        kinds.remove('neutrinos')
    return [(kind, labels[kind]) for kind in kinds]


def active(sources, topic, api):
    profile = sources[0].get('entity_profile', {}) if sources else {}
    return (profile.get('name','').casefold() == 'neutron star' and api.formation_request(sources, topic)
            and not sources[0].get('translation_model') and bool(sources[0].get('revision_id')))


def formation_plan(source, lang, duration, max_beats, excluded, api):
    """Choose chronologically distinct steps from the actual article, not the lead alone."""
    rows = {}
    for paragraph in source['text'].splitlines():
        for span in api.sentences(paragraph):
            if span in source.get('excluded_visual_sentences', []):
                continue
            start = source['text'].find(span)
            text = ' '.join(api.omit_parenthetical_asides(span).split())
            text = re.sub(r'\s+([,.;:!?])', r'\1', text)
            if matches(text,CORE,COLLAPSE) and lang=='uk' and '×' in text and ', через що ' in text:
                text = text.split(', через що ',1)[0].rstrip('.')+'.'
            if (start<0 or not text.endswith('.') or len(text)>330 or api.context_dependent_sentence(text)
                    or api.formation_off_topic(text) or re.search(r'\^|×|_\w|[=☉]|(?:19|20)\d{2}',text)):
                continue
            drawings = dict(views(text, span, lang))
            if 'remnant' in drawings:
                stage = 5
            elif 'capture' in drawings:
                stage = 4
            elif 'fuel' in drawings:
                stage = 2
            elif 'iron_core' in drawings:
                stage = 1
            elif matches(text, CORE, COLLAPSE) and len(text.split())<=26:
                stage = 3
            elif start<1800 and api.formation_explanation(text) and matches(text, NEUTRON, STAR):
                stage = 0
            elif matches(text, STAR, NEUTRON, r'rotat\w*|обертан\w*|вращ\w*|obr[oó]t\w*', r'radius|радіус\w*|радиус\w*|promie\w*'):
                stage = 6
            else:
                continue
            if len(rows.get(stage, []))<2:
                rows.setdefault(stage, []).append(dict(text=text, language=lang, process_intent=False,
                    source_index=0, source_sentence=span, source_position=start, resolved_topic=source['title']))
    if not rows.get(0) or not rows.get(5):
        return []
    from itertools import product
    options = []
    order = sorted(rows)
    for count in range(2, min(len(order),max_beats)+1):
        for stages in combinations(order,count):
            if 0 not in stages or 5 not in stages or (duration>=35 and 4 not in stages):
                continue
            for slots in product(*(rows[k] for k in stages)):
                if api.narration_digest(lang,slots) in excluded:
                    continue
                text = ' '.join(s['text'] for s in slots)
                if not duration*620 <= len(text)*api.natural_char_rate(lang) <= duration*1200:
                    continue
                estimated = api.natural_duration_ms(text, lang)
                if duration*855 <= estimated <= duration*1070:
                    cost = abs(estimated-duration*950) + 600*(2 not in stages) + 1200*(6 in stages)
                    options.append((cost, slots))
    return list(min(options,key=lambda pair:pair[0])[1]) if options else []
