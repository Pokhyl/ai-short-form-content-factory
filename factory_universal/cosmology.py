"""Plan a chronological, cited explanation for origin questions.

Galaxy surveys show what telescopes observe today. The video must label this
as context, never represent a galaxy survey as a photograph of the Big Bang.
"""
from itertools import combinations
import re

DEEP_FIELDS = ("Hubble Ultra Deep Field", "Hubble Deep Field", "Webb's First Deep Field", "Hubble Legacy Field", "Hubble eXtreme Deep Field")
OBSERVATION = {
    "en": "Telescope view  ·  Distant galaxies",
    "pl": "Obserwacja teleskopowa  ·  Odległe galaktyki",
    "ru": "Снимок телескопа  ·  Далёкие галактики",
    "uk": "Знімок телескопа  ·  Далекі галактики",
}
TITLES = {"en": "Big Bang", "pl": "Wielki Wybuch", "uk": "Великий вибух", "ru": "Большой взрыв"}


def origin_question(topic):
    topic = " ".join(topic.split()).strip(" ?!.").casefold()
    return topic in {s.casefold() for s in TITLES.values()} or bool(re.fullmatch(
        r"(?:как (?:образовалась|возникла|появилась|зародилась) (?:наша )?вселенная|"
        r"як (?:утворився|виник|з'явився|з’явився|зародився) (?:наш )?всесвіт|"
        r"how did (?:the|our) universe (?:form|begin|start|originate)|"
        r"jak powstał (?:nasz )?wszechświat|(?:origin of the universe|происхождение вселенной|"
        r"походження всесвіту|powstanie wszechświata))", topic))


def observation_score(photo):
    title = photo.get("depiction", "")
    text = photo.get("alt", "")[:700]
    if not re.search(r"\b(?:galax(?:y|ies)|deep field|HUDF|HDF[- ]?[NS])\b", text, re.I):
        return -1
    if re.search(r"\b(?:sampling|detail|detail[s]? of|candidate[s]?|supernova\w*|scale|zoom|"
                 r"arrows?|annotat\w*|compass|compar\w*|panels?|positions?|location|parallel field|"
                 r"side by side|close.up|overlay|superimposed|insets?|marked|ground.based|sky survey|simulation)\b", title, re.I):
        return -1
    if re.search(r"\b(?:marked (?:by|with)|insets?|indicated by|overlaid|panels?|circled|"
                 r"artist.s|simulat\w*|arrows?|objects are identified|labels? show|boxes|side.by.side|graphic shows)\b", text, re.I):
        return -1
    return (5 + 8 * bool(re.search(r"\b(?:clean image|first deep field|legacy field|classic deep field)\b", title, re.I))
            - 5 * bool(re.search(r"\b(?:adjusted|scale|crop|mosaic|part of|small portion|tiled?|[a-z]df[- ]?[NS])\b", title, re.I))
            + 6 * bool(re.search(r"\b(?:galaxies|deep field|hu[df]+|HDF[- ]?[NS])\b", title, re.I))
            + 3 * bool(re.search(r"\b(?:galaxies|cluster)\b", text, re.I))
            + 2 * bool(re.search(r"\.jpe?g$", title, re.I)))


AGE = r"\b\d+(?:[,.]\d+)?\s+(?:мільярд\w*|миллиард\w*|billion|miliard\w*)\s+(?:років|лет|years|lat)\b"
TIME = r"\b\d+\s+(?:тисяч\w*|тысяч\w*|thousand|tysięcy)\s+(?:років|лет|years|lat)\b"
TEMP = r"\b\d+\s+(?:Кельвін\w*|кельвин\w*|kelvin\w*|kelwin\w*|[КK])\b"
COOL = r"(?:знизил\w*|снизил\w*|fell|dropped|spadł\w*|охол\w*|остыл\w*|cool\w*)"
PLASMA = r"\b(?:плазм\w*|plasm\w*|plazm\w*)\b"
GAS = r"\b(?:нейтральн\w* газ\w*|neutral gas|neutraln\w* gaz\w*)\b"
TRANSPARENT = r"\b(?:прозор\w*|прозрач\w*|transparent|przezroczyst\w*)\b"
RADIATION = r"\b(?:випромінювання|излучени\w*|radiation|promieniowani\w*)\b"
UNIVERSE = r"(?:всесвіт\w*|вселенн\w*|universe|wszechświ\w*)"
EXPAND = r"(?:розшир\w*|расшир\w*|expan\w*|rozszerz\w*)"
GALAXY = r"(?:галактик\w*|galax\w*|galakty\w*)"
STARS = r"\b(?:зорі|зір\w*|зв[её]зд\w*|stars|gwiazd\w*)\b"
DENSE = r"(?:щільн\w*|густин\w*|плотн\w*|dens\w*|gęst\w*)"
HOT = r"(?:гаряч\w*|горяч\w*|hot|gorąc\w*|температур\w*|temperatur\w*)"


def matches(text, *patterns):
    return all(re.search(pattern, text, re.I) for pattern in patterns)


def scene_kind(text):
    if matches(text, TIME, TEMP, COOL):
        return "cooling"
    if matches(text, PLASMA, GAS, TRANSPARENT, RADIATION):
        return "gas"
    return "galaxies"


def views(text, span):
    # Keep the actual numerical values, qualifiers and units in the caption.
    kind = scene_kind(text)
    if kind == "cooling":
        pairs = (("epoch", (TIME,)), ("temperature", (TEMP,)))
    elif kind == "gas":
        pairs = (("recombination", (PLASMA, GAS)), ("transmission", (GAS, RADIATION)))
    else:
        return []
    if scene_kind(span) != kind:
        return []
    result = []
    for layout, patterns in pairs:
        labels = tuple(re.search(term, text, re.I)[0] for term in patterns)
        if all(" ".join(label.casefold().split()) in " ".join(span.casefold().split()) for label in labels):
            result.append((layout, labels))
    return result if len(result) == len(pairs) else []


def event(text):
    if matches(text, GALAXY, STARS, r"утвор\w*|образов\w*|form\w*|powst\w*"):
        return 7 if re.search(r"реіонізаці|реионизаци|reioniz|rejoniz", text, re.I) else 6
    if scene_kind(text) == "gas":
        return 5
    if scene_kind(text) == "cooling":
        return 4
    if matches(text, EXPAND, UNIVERSE, DENSE, HOT):
        return 2
    if matches(text, EXPAND, UNIVERSE, r"(?:Габбл\w*|Хаббл\w*|Hubbl\w*|galax\w*|галактик\w*)"):
        return 3
    return 0


def origin_plan(source, lang, duration, max_beats, excluded, api):
    """Select whole source facts in event order, even when the title is absent
    from later sentences. Require expansion in longer explanations."""
    if not source.get("revision_id") or source.get("entity_profile", {}).get("id") != "Q323":
        return []
    candidates = []
    for paragraph in source["text"].splitlines():
        for span in api.sentences(paragraph):
            if span in source.get("excluded_visual_sentences", ()):
                continue
            text = re.sub(r"\s+([,.;!?])", r"\1", api.omit_parenthetical_asides(span)).replace("\u0301", "")
            if not text.endswith(".") or not 5 <= len(text.split()) <= 45 or re.search(r"[\^=_⁇]", text):
                continue
            position = source["text"].find(span)
            if position < 0 or api.context_dependent_sentence(text):
                continue
            lead = position < 5 and matches(text, UNIVERSE) and (matches(text, HOT, DENSE) or matches(text, EXPAND))
            stage = 1 if lead else event(text)
            if not stage or re.search(r"\b(?:майбут\w*|будущ\w*|future|przyszł\w*|ніколи|никогда|never|nigdy)\b", text, re.I):
                continue
            if stage in (4, 5) and len(views(text, span)) != 2:
                continue
            if stage == 3 and not re.search(r"\b(?:параметр|параметр\w*|constant|parameter|stała)\b", text, re.I):
                continue
            # An introductory subordinate clause can be dropped only when
            # the remaining source clause is an independent sentence.
            if stage == 2 and text.startswith("Екстраполяція астрономічних спостережень у минуле вказує на те, що Всесвіт "):
                short = text[text.index("Всесвіт "):]
                candidates.append((stage, dict(text=short, source_sentence=span, source_position=position,
                                    source_index=0, language=lang, process_intent=False, resolved_topic=source["title"])))
            candidates.append((stage, dict(text=text, source_sentence=span, source_position=position,
                                source_index=0, language=lang, process_intent=False, resolved_topic=source["title"])))
    candidates.sort(key=lambda pair: pair[0])
    candidates = candidates[:16]
    if not candidates or candidates[0][0] != 1:
        return []
    options = []
    for count in range(1, min(len(candidates), max_beats, 6)+1):
        for rest in combinations(candidates[1:], count-1):
            order, slots = zip(candidates[0], *rest)
            if len(set(order)) != count or duration >= 27 and not any(matches(slot["text"], EXPAND) for slot in slots):
                continue
            if (5 in order and 4 not in order) or (7 in order and 6 not in order):
                continue
            if api.narration_digest(lang, slots) in excluded:
                continue
            text = " ".join(slot["text"] for slot in slots)
            if not duration * 620 <= len(text) * api.natural_char_rate(lang) <= duration * 1250:
                continue
            projected = api.natural_duration_ms(text, lang)
            if not duration * 835 <= projected <= duration * 1090:
                continue
            cost = abs(projected - duration * 950) + 1500 * (6 not in order) + 1200 * (4 not in order) + 800 * (2 not in order) + 400 * (3 in order)
            options.append((cost, list(slots)))
    return min(options, key=lambda pair: pair[0])[1] if options else []


def draw_event(image, layout, labels, lang, font):
    """Two independent views of each event. No invented measurements or plots."""
    import math
    from PIL import ImageDraw
    draw = ImageDraw.Draw(image)
    blue, amber, white = "#74e4f2", "#ffba6b", "#f2f6fa"

    def label(x, y, text, size, color, width=880):
        while size > 26 and font(size, True).getlength(text) > width:
            size -= 2
        draw.text((x, y), text, anchor="mm", font=font(size, True), fill=color)

    def disc(x, y, radius, color, fill=True):
        draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=color if fill else None, outline=color, width=3)

    def atom(x, y, radius):
        disc(x, y, radius, "#385b74", False)
        disc(x, y, int(radius*.24), amber)
        disc(x + int(.8*radius), y - int(.6*radius), 7, blue)

    if layout == "epoch":
        for radius in range(60, 330, 32):
            disc(520, 525, radius, "#23435b", False)
        for i in range(60):
            a = math.tau*i/60
            length = 28 if i % 5 == 0 else 10
            draw.line([(520+r*math.cos(a),525+r*math.sin(a)) for r in (335-length,335)], width=5, fill=blue)
        number, units = labels[0].split(maxsplit=1)
        disc(520,525,213,"#0d1828")
        label(520, 467, "≈ " + number, 114, white, 398)
        label(520, 587, units, 52, blue, 398)
        label(520, 975, {"uk":"після Великого вибуху","ru":"после Большого взрыва",
                          "pl":"po Wielkim Wybuchu","en":"after the Big Bang"}[lang], 47, white)
    elif layout == "temperature":
        for i in range(9):
            c = i/8
            x, y = 191+i*82, 360+38*i
            color = "#%02x%02x%02x" % tuple(round(a+c*(b-a)) for a,b in ((255,116),(151,228),(64,242)))
            disc(x,y,52-i*3,color)
            draw.line((x,y+90,x,764),fill="#2e4357",width=3)
        label(520, 870, labels[0], 91, white)
        label(520, 211, {"uk":"Охолодження","ru":"Охлаждение","en":"Cooling","pl":"Ochładzanie"}[lang], 48, blue)
    elif layout == "recombination":
        for col in range(3):
            for row in range(4):
                x,y = 150+col*111, 338+row*130
                disc(x+22*math.sin(row+col),y,13,amber)
                disc(x-21*math.cos(row-col),y+46,7,blue)
                atom(x+512,y+18,43)
        draw.line((440,552,579,552),fill=white,width=6)
        draw.polygon(((590,552),(558,536),(558,568)),fill=white)
        for i,text in enumerate(labels):
            label(257+518*i, 917, text, 46, [amber,blue][i], 444)
    elif layout == "transmission":
        for x in range(200, 841, 160):
            for y in (347, 532, 717):
                atom(x,y,64)
        for y in (440,624):
            draw.line([(x,y+14*math.sin(x/11)) for x in range(72,944)],fill=blue,width=6)
            draw.polygon(((973,y),(932,y-18),(932,y+18)),fill=blue)
        for i,text in enumerate(labels):
            draw.line((140,902+80*i,205,902+80*i),fill=[amber,blue][i],width=8)
            draw.text((248,902+80*i),text,font=font(45,True),anchor="lm",fill=white)
    else:
        raise ValueError("Unsupported scientific diagram")
