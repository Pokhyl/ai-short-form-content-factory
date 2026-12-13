"""Build original still diagrams from explicit relations in cited captions."""

import re

from PIL import Image, ImageDraw


WORKFLOW = r"\b(?:workflows?|робоч\w* процес\w*|рабоч\w* процесс\w*|przepływ\w* pracy)\b"
AUTOMATION = r"\b(?:automat\w*|автомат\w*)\b"
NODES = r"\b(?:nodes?|вузл\w*|узл\w*|węzł\w*)\b"
SERVICES = r"\b(?:apps?|applications?|services?|аплікац\w*|програм\w*|служб\w*|сервіс\w*|сервис\w*|приложен\w*|aplikac\w*|usług\w*)\b"
SELF_HOSTED = r"\b(?:self.hosted|self.hosting|самостійн\w*|самостоятельн\w*|własnym serwer\w*)\b"
CLOUD = r"\b(?:cloud|хмар\w*|облач\w*|chmur\w*)\b"
SOFTWARE_PROCESS = r"\b(?:workflow automation|process automation|automation platform|integration platform|automation tool)\b"
CODE = r"\b(?:code|код\w*|kod\w*)\b"
LANGUAGES = ("JavaScript", "Python")
CODE_LABELS = {"en": "Code node", "pl": "Węzeł kodu", "ru": "Узел кода", "uk": "Вузол коду"}
BUSINESS_PROCESS = r"\b(?:business process\w*|бізнес.процес\w*|бизнес.процесс\w*|proces\w* biznesow\w*)\b"
REPETITIVE = r"\b(?:repetitive|повторюван\w*|повторяющ\w*|powtarzaln\w*)\b"
TASKS = r"\b(?:tasks?|завдан\w*|задач\w*|zadań|zadani\w*)\b"
SOFTWARE_AGENTS = r"\b(?:software agents?|програмн\w* агент\w*|agent\w* programow\w*)\b"

LABELS = {
    "en": ("Diagram", "Source", "Automation", "Workflow", "Nodes", "Applications and services", "Self-hosted", "Cloud"),
    "pl": ("Schemat", "Źródło", "Automatyzacja", "Przepływ pracy", "Węzły", "Aplikacje i usługi", "Własny serwer", "Chmura"),
    "ru": ("Схема", "Источник", "Автоматизация", "Рабочий процесс", "Узлы", "Приложения и сервисы", "Свой сервер", "Облако"),
    "uk": ("Схема", "Джерело", "Автоматизація", "Робочий процес", "Вузли", "Програми й сервіси", "Власний сервер", "Хмара"),
}


def relation(text):
    def contains(pattern):
        return bool(re.search(pattern, text, re.I))

    if contains(SELF_HOSTED) and contains(CLOUD):
        return "hosting"
    if contains(NODES) and contains(SERVICES) and contains(WORKFLOW + "|" + AUTOMATION):
        return "connections"
    if contains(NODES) and contains(CODE) and all(contains(r"\b" + name + r"\b") for name in LANGUAGES):
        return "extension"
    if contains(REPETITIVE) and contains(TASKS) and contains(SOFTWARE_AGENTS):
        return "delegation"
    if contains(CODE) and contains(r"\b(?:speciali[sz](?:ed|t) (?:BPA )?tools?|спеціалізован\w* інструмент\w*|специализирован\w* инструмент\w*|specjalistyczn\w* narzędz\w*)\b") and (contains(r"\bBPA\b") or contains(BUSINESS_PROCESS) and contains(AUTOMATION)):
        return "business tools"
    if contains(BUSINESS_PROCESS) and contains(AUTOMATION):
        return "business process"
    if contains(WORKFLOW) and contains(AUTOMATION):
        return "automation"
    return ""


def workflow_profile(profile):
    return bool(profile.get("id") and re.search(SOFTWARE_PROCESS, profile.get("visual_description", ""), re.I))


def cited_pronunciation(source, lang):
    profile = source.get("entity_profile", {})
    name = profile.get("native_name") or profile.get("name", "")
    cue = {"en": "pronounced", "pl": r"wymawian\w*", "ru": "произносится", "uk": "вимовляється"}[lang]
    if not name or not re.fullmatch(r"[a-zA-Z0-9]{2,20}", name) or not any(c.isdigit() for c in name):
        return None
    pattern = r"(?<!\w)" + re.escape(name) + r"\s*\(\s*" + cue + r'\s+[«“"]([^»”"]{1,40})[»”"]'
    match = re.search(pattern, source["text"].split("\n", 1)[0], re.I)
    if not match:
        return None
    letters = {
        "uk": "ей бі сі ді і еф джі ейч ай джей кей ел ем ен оу пі кю ар ес ті ю ві дабл-ю ікс вай зед",
        "ru": "эй би си ди и эф джи эйч ай джей кей эл эм эн оу пи кью ар эс ти ю ви дабл-ю икс вай зэд",
        "pl": "ej bi si di i ef dżi ejcz aj dżej kej el em en ou pi kju ar es ti ju wi dablju iks łaj zed",
        "en": "ay bee see dee ee ef gee aitch eye jay kay el em en oh pee cue ar ess tee you vee double-u ex why zed",
    }
    sounds = dict(zip("abcdefghijklmnopqrstuvwxyz", letters[lang].split(), strict=True))
    parts = re.split(r"[\s\-–]+", match[1].casefold())
    if not parts or any(not re.fullmatch(r"[^\W\d_]+", part) for part in parts):
        return None
    return name, " ".join(sounds.get(part, part) for part in parts)


def apply_pronunciation(text, pronunciation):
    name, sounds = pronunciation
    return re.sub(r"(?<!\w)" + re.escape(name) + r"(?!\w)(?:\s+GmbH\b)?", lambda _: sounds, text, flags=re.I)


def transcript_aliases(source, language, spoken):
    pairs = {}
    pronunciation = cited_pronunciation(source, language)
    if pronunciation and pronunciation[1] in spoken:
        pairs[pronunciation[0]] = pronunciation[1]
    terms = {
        "uk": {"джава-скрипт": "JavaScript", "пайтон": "Python", "пітон": "Python"},
        "ru": {"джава-скрипт": "JavaScript", "пайтон": "Python", "питон": "Python"},
    }
    return pairs | {form: text for form, text in terms.get(language, {}).items()
                    if re.search(r"(?<!\w)" + text + r"(?!\w)", spoken, re.I)}


def explicit_hosting_subject(text, previous, profile, lang):
    """Resolve a leading hosting pronoun from the immediately preceding paragraph."""
    pronoun = {"en": r"It runs\b", "pl": r"(?:On|Ona|Ono) działa\b", "ru": r"(?:Он|Она|Оно) работает\b", "uk": r"(?:Він|Вона|Воно) працює\b"}
    name = profile.get("native_name") or profile.get("name", "")
    if not name or relation(text) != "hosting" or not re.match(pronoun[lang], text, re.I):
        return text
    if not re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", previous, re.I):
        return text
    return name + " " + text.split(None, 1)[1]


def concise_workflow_variants(text, original, profile):
    """Keep complete capability clauses and their full cited source passage."""
    meaning = relation(text)
    if not meaning or meaning != relation(original):
        return []
    variants = []
    if meaning == "business process":
        alias = r",\s*(?:also known as|також відом\w* як|также извест\w* как|znan\w* również jako)\s+[^,]{1,70},"
        simpler = re.sub(alias, "", text, count=1, flags=re.I)
        if simpler != text:
            variants.append(simpler)
    if meaning == "business tools":
        # The sentence names BPA tools explicitly. Resolve its introductory
        # reference using that name so the excerpt can stand on its own.
        methods = {
            "The methods to achieve this vary,": "Methods for business process automation vary,",
            "Методи для досягнення цього варіюються,": "Методи автоматизації бізнес-процесів різняться,",
        }
        for prefix, replacement in methods.items():
            if text.startswith(prefix):
                variants.append(replacement + text[len(prefix):])
        options = {
            ", from writing custom application code to using specialist BPA tools.": " from custom application code to specialized tools.",
            ", від написання користувацького коду програми до використання спеціалізованих інструментів BPA.": " від власного коду до спеціалізованих інструментів.",
        }
        for candidate in list(variants):
            for ending, shorter in options.items():
                if candidate.endswith(ending):
                    variants.append(candidate[:-len(ending)] + shorter)
    if meaning == "hosting":
        aside = r",\s+(?:and has been described|і був описаний|и был описан|i został opisany)\b"
        lead = re.split(aside, text, maxsplit=1, flags=re.I)[0]
        if lead != text:
            variants.append(lead.rstrip(".") + ".")
    if meaning == "connections":
        name = profile.get("native_name") or profile.get("name", "")
        intro = r"^(?:founded by|заснован\w*|основан\w*|założon\w*)\b"
        if name and re.match(intro, text, re.I):
            anchor = re.search(r",\s+(" + re.escape(name) + r")(?!\w)", text, re.I)
            if anchor:
                variants.append(text[anchor.start(1):])
                release = r"\s+(?:and first released publicly in|і вперше випущен\w* публічно в|и впервые публично выпущен\w* в|i po raz pierwszy publicznie wydan\w* w)\s+\d{4}(?:\s+(?:році|году|roku))?$"
                prefix = text[:anchor.start()]
                shorter = re.sub(release, "", prefix, flags=re.I)
                if shorter != prefix:
                    variants.append(shorter + text[anchor.start():])
                    released = re.sub(r"^\s+(?:and|і|и|i)\s+", "", prefix[len(shorter):], flags=re.I)
                    variants.append(released[:1].upper() + released[1:] + text[anchor.start():])
        aside = r",\s+(?:with the option (?:to|of)|з можливістю|с возможностью|z możliwością)\b"
        for candidate in [text, *variants]:
            lead = re.split(aside, candidate, maxsplit=1, flags=re.I)[0]
            if lead != candidate:
                variants.append(lead.rstrip(".") + ".")
    return list(dict.fromkeys(candidate for candidate in variants if relation(candidate) == meaning))


def diagram_views(profile, caption, original, lang):
    if not workflow_profile(profile):
        return []
    topic = profile.get("native_name") or profile["name"]
    _, _, automation, workflow, nodes, services, hosted, cloud = LABELS[lang]
    meaning = relation(caption)
    if not meaning or meaning != relation(original):
        return []
    if meaning == "hosting":
        return [("branches", (topic, hosted, cloud)), ("pair", (hosted, topic)), ("pair", (cloud, topic))]
    if meaning == "connections":
        return [("chain", (workflow, nodes, services)), ("pair", (nodes, services)), ("pair", (workflow, nodes))]
    if meaning == "extension":
        code = CODE_LABELS[lang]
        first, second = LANGUAGES
        return [("branches", (code, first, second)), ("pair", (code, first)), ("pair", (code, second))]
    if meaning == "business process":
        processes, _, _ = BUSINESS_LABELS[lang]
        technology = {"en": "Technology", "pl": "Technologia", "ru": "Технологии", "uk": "Технології"}[lang]
        if not all(re.search(r"\btechnolog\w*|\bтехнолог\w*", text, re.I) for text in (original, caption)):
            return [("pair", (automation, processes))]
        return [("chain", (technology, automation, processes)), ("pair", (automation, processes)), ("pair", (technology, automation))]
    if meaning == "delegation":
        _, tasks, agents = BUSINESS_LABELS[lang]
        views = [("pair", (agents, tasks))]
        employee = r"\b(?:employees?|workers?|працівник\w*|сотрудник\w*|pracowni\w*)\b"
        complex_work = r"\b(?:complex|складн\w*|сложн\w*|złożon\w*)\b"
        if all(re.search(employee, text, re.I) and re.search(complex_work, text, re.I) for text in (original, caption)):
            people, work = WORK_LABELS[lang]
            views.append(("pair", (people, work)))
        if all(re.search(AUTOMATION, text, re.I) for text in (original, caption)):
            views.append(("chain", (automation, agents, tasks)))
        return views
    if meaning == "business tools":
        code, tools = BUSINESS_TOOL_LABELS[lang]
        return [("branches", (automation, code, tools)), ("pair", (code, tools))]
    return [("chain", (topic, automation, workflow)), ("pair", (automation, workflow)), ("pair", (topic, workflow))]


def cosmology_views(caption, original, lang):
    # Each label is copied from the spoken sentence and its cited passage.
    concepts = (
        r'(?:теорі[яюї]|теори[яию]|theory of the|teori[ęa]) (?:Великого вибуху|Большого взрыва|Big Bang|Wielkiego Wybuchu)',
        r'(?:модель|теорією|теорией|model of the) (?:гарячого Всесвіту|горячей Вселенной|hot universe)',
        r'(?:реліктового випромінювання|реликтового излучения|cosmic microwave background|promieniowania tła)',
        r'\d+[,.]?\d* (?:тисяч|тысяч|мільйонів|миллионов|thousand|million) (?:років|лет|years)',
        r'\d+ (?:Кельвінів|кельвинов|kelvin)',
        r'(?:температура знизилася|температура снизилась|temperature fell)',
        r'(?:гарячого|холодний) (?:стану|початок Всесвіту)',
    )
    labels = []
    for pattern in concepts:
        match = re.search(pattern, caption, re.I)
        if match and match[0].casefold() in original.casefold():
            labels.append(match[0])
    if len(labels) < 2:
        return []
    if len(labels) == 2:
        return [('pair', tuple(labels))]
    return [('chain', tuple(labels[:3])), ('pair', tuple(labels[:2])), ('pair', tuple(labels[1:3]))]


def stellar_collapse_views(caption, original, lang):
    labels = {
        "en": ("Massive star", "Gravitational collapse", "Black hole", "Nuclear fuel runs out", "Pressure drops", "Gravity compresses the star"),
        "pl": ("Masywna gwiazda", "Kolaps grawitacyjny", "Czarna dziura", "Kończy się paliwo jądrowe", "Ciśnienie spada", "Grawitacja ściska gwiazdę"),
        "ru": ("Массивная звезда", "Гравитационный коллапс", "Чёрная дыра", "Ядерное топливо заканчивается", "Давление падает", "Гравитация сжимает звезду"),
        "uk": ("Масивна зоря", "Гравітаційний колапс", "Чорна діра", "Ядерне паливо вичерпується", "Тиск падає", "Гравітація стискає зорю"),
    }
    terms = (
        r"\b(?:nuclear fuel|ядерн\w* палив\w*|термоядер\w* палив\w*|ядерн\w* топлив\w*|paliw\w* jądrow\w*)\b",
        r"\b(?:pressure|тиск\w*|давлен\w*|ciśnieni\w*)\b",
        r"\b(?:compress\w*|стиснен\w*|сжат\w*|ścisk\w*|zapad\w*)\b",
    )
    star, collapse, black_hole, fuel, pressure, compression = labels[lang]
    if all(re.search(term, text, re.I) for term in terms for text in (caption, original)):
        return [("chain", (fuel, pressure, compression)), ("pair", (fuel, pressure)), ("pair", (pressure, compression))]
    terms = (r"\b(?:massive stars?|масивн\w* зір\w*|массивн\w* зв[её]зд\w*|masywn\w* gwiazd\w*)\b",
             r"\b(?:collaps\w*|колапс\w*|коллапс\w*|zapad\w*)\b",
             r"\b(?:black holes?|чорн\w* дір\w*|ч[её]рн\w* дыр\w*|czarn\w* dziur\w*)\b")
    if all(re.search(term, text, re.I) for term in terms for text in (caption, original)):
        return [("chain", (star, collapse, black_hole)), ("pair", (star, collapse)), ("pair", (collapse, black_hole))]
    return []


BUSINESS_LABELS = {
    "en": ("Business processes", "Repetitive tasks", "Software agents"),
    "pl": ("Procesy biznesowe", "Powtarzalne zadania", "Agenci programowi"),
    "ru": ("Бизнес-процессы", "Повторяющиеся задачи", "Программные агенты"),
    "uk": ("Бізнес-процеси", "Повторювані завдання", "Програмні агенти"),
}
BUSINESS_TOOL_LABELS = {
    "en": ("Custom code", "Specialized tools"),
    "pl": ("Własny kod", "Specjalistyczne narzędzia"),
    "ru": ("Собственный код", "Специализированные инструменты"),
    "uk": ("Власний код", "Спеціалізовані інструменти"),
}
WORK_LABELS = {
    "en": ("Employees", "Complex work"),
    "pl": ("Pracownicy", "Złożona praca"),
    "ru": ("Сотрудники", "Сложная работа"),
    "uk": ("Працівники", "Складна робота"),
}


def draw_diagram(path, layout, labels, citation, lang, font, wrap):
    diagram, source, *_ = LABELS[lang]
    image = Image.new("RGB", (1040, 1240), "#0d1828")
    draw = ImageDraw.Draw(image)
    draw.text((64, 64), diagram.upper(), font=font(31, True), fill="#a9d8ee")
    centers = [(520, 325, 426), (520, 595, 426), (520, 865, 426)] if layout == "chain" else [(520, 450, 426), (520, 750, 426)]
    if layout == "branches":
        centers = [(520, 375, 370), (286, 745, 205), (754, 745, 205)]
        draw.line((286, 560, 754, 560), fill="#7dafc8", width=6)
        for x, y, _ in centers:
            draw.line((x, y, x, 560), fill="#7dafc8", width=6)
    else:
        draw.line((520, centers[0][1], 520, centers[-1][1]), fill="#7dafc8", width=6)
    for index, (label, (x, y, width)) in enumerate(zip(labels, centers, strict=True)):
        draw.rounded_rectangle((x - width, y - 92, x + width, y + 92), radius=31,
                               fill="#143248" if index == 0 else "#152337",
                               outline="#65bedb", width=2)
        available = 2 * width - 58
        size = 47
        face = font(size, True)
        while size > 28 and any(face.getlength(word) > available for word in label.split()):
            size -= 1
            face = font(size, True)
        lines = wrap(label, face, available)
        if len(lines) > 3:
            raise ValueError("Diagram label cannot fit")
        for offset, line in enumerate(lines):
            draw.text((x, y + (offset - (len(lines) - 1) / 2) * 55), line,
                      anchor="mm", font=face, fill="#ffffff")
    lines = wrap(source + " · " + citation, font(25), 900)
    if len(lines) > 4:
        raise ValueError("Diagram source cannot fit")
    for index, line in enumerate(lines):
        draw.text((64, 1100 + 29 * index), line, font=font(25), fill="#c6d6e5")
    image.save(path, "PNG")
