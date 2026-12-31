"""Advertising copy comes from the user's brief. No encyclopedia lookup."""
from dataclasses import dataclass
import re
import unicodedata

# Only directives and explicit briefing prefixes opt in. An article about
# advertising is still a research request.
AD = re.compile(
    r"""^\s*(?:(?:пожалуйста|будь ласка|please|proszę)[, ]+)?(?:
       (?:(?:сделай|сделать|сними|создай|создать|подготовь|напиши|сгенерируй|нужна|хочу|
          зроби|зробити|створи|зніми|згенеруй|підготуй|напиши|потрібна)\s+
          (?:(?:мне|мені|коротк\w*|відео|видео|ролик|з)\s+){0,3})?
        (?:відеореклам[ау]|видеореклам[ау]|реклам[ау]|рекламн\w+\s+(?:видео|відео|ролик)|промо(?:ролик)?)\b
        (?:\s+для\b)?|
        (?:(?:write|create|make|produce|generate|build)\s+(?:me\s+)?(?:(?:an?|short|video)\s+){0,3})?
        (?:ad|advert|advertisement|commercial|promo(?:tional)?\s+video)\b(?:\s+for\b)?|
        (?:(?:zrób|stwórz|napisz|przygotuj|wygeneruj)\s+)?reklam[aę]\b(?:\s+dla\b)?
    )\s*[:—–-]?\s*""", re.X | re.I)
APP = re.compile(r"^(?:(?:my|our|the|an?|mobile|мобильн\w*|мобільн\w*|нашего|нашого|моего|мого)\s+)*(?:приложени[еяю]|застосун(?:ок|ку)|додат(?:ок|ку)|додатка|app(?:lication)?|aplikacj[aię])\b[\s:—–-]*", re.I)
SEP = re.compile(r'\s*(?:[,;:–—]|\s-\s|\.\s+|\s+(?:это|це|is|to)\s+)\s*')
EXAM = r'\b(?:экзамен\w*|іспит\w*|егзамен\w*|egzamin\w*|exam(?:ination)?s?)\b'
POLISH = r'\b(?:польс\w*|polsk\w*|polish)\b'
SIM = r'\b(?:симулятор\w*|тренаж[её]р\w*|симул[яю]\w*|symulat\w*|simulat\w*|mock)\b'
FOREIGN = r'\b(?:иностран\w*|інозем\w*|cudzoziem\w*|obcokrajow\w*|foreign\w*|non.native)\b'
AUTO = r'\b(?:автоматизац\w*|автоматизу\w*|automatyzac\w*|automation|automate\w*)\b'


@dataclass(frozen=True)
class Brief:
    brand: str
    description: str
    kind: str
    foreigners: bool = False
    automation: bool = False
    app_mentioned: bool = False


class Incomplete(ValueError):
    pass


def parse(topic):
    topic = ' '.join(unicodedata.normalize("NFC",topic).split())
    match = AD.match(topic)
    if not match:
        return None
    if re.match(r'^(?:история|в\s+|як\s+|как\s+|in\s+|history\s+|w\s+|hoc\b|hominem\b)',topic[match.end():],re.I) and not re.search(r'[:—–-]',match[0]):
        return None
    text = topic[match.end():].strip()
    app = bool(APP.match(text))
    text = APP.sub('',text,count=1)
    parts = re.split(r'\s+[—–-]\s+',text,maxsplit=1) if re.search(r'\s+[—–-]\s+',text) else SEP.split(text,maxsplit=1)
    if len(parts) != 2:
        quoted = re.match(r'^[«"“]([^"»”]{1,48})["»”]\s+(.+)$',text)
        if quoted:
            parts=quoted.groups()
        elif app:
            parts=re.split(r'\s+(?=(?:для|for|dla|помогает|допомагає|helps|pomaga)\s+)',text,maxsplit=1,flags=re.I)
            if len(parts)!=2:
                raise Incomplete
        else:
            raise Incomplete
    raw, description = parts
    brand = raw.strip(' .«»“”"')
    description = description.strip(' .—–-')
    app = app or bool(APP.match(description))
    description = re.sub(r'^(?:приложение|застосунок|додаток|application|app|aplikacja)\s+(?=(?:это|це|is|to)\s+)', '', description, flags=re.I)
    description = re.sub(r'^(?:это|це|is|to)\s+', '', description, flags=re.I)
    if (not 1 <= len(brand) <= 48 or len(brand.split())>7 or not re.search(r'\w',brand)
            or not 5 <= len(description) <= 155 or not re.search(r'[^\W\d_]{3}',description)
            or any(unicodedata.category(c) in ('Cf','Cc') for c in brand+description)):
        raise Incomplete
    if brand.isascii() and brand.islower() and all(w.isalpha() for w in brand.split()):
        brand = brand.title()
    def has(pattern):
        return bool(re.search(pattern,description,re.I))
    if has(EXAM) and has(POLISH) and has(SIM):
        return Brief(brand,description,'exam',has(FOREIGN),app_mentioned=app)
    return Brief(brand,description,'app' if app else 'product',automation=has(AUTO))


# Headline, sentence. Each row makes sense independently if a timing edit
# removes its neighbours. Only the product statement asserts a capability.
EXAM_COPY = {
 'uk': [
  ('Іспит з польської','Вільно замовляєш каву польською, а перед іспитом усе одно хвилюєшся?'),
  ('Спробуй формат','У застосунку {brand} є симулятор іспиту з польської мови{audience}.'),
  ('Перша спроба','Уяви, що іспит уже сьогодні. З якого завдання ти почнеш?'),
  ('Без поспіху','Спочатку прочитай умову до кінця.'),
  ('Твоя репетиція','Замість гадати, чи вистачить часу, влаштуй собі репетицію вдома.'),
  ('Час на відповідь','Постав таймер і спробуй відповісти без підказок.'),
  ('Дай собі час','Якщо вагаєшся між двома варіантами, поясни собі кожен із них.'),
  ('Справжня перевірка','Закрий словник і відклади підручник. Що вдається без них?'),
  ('Власний темп','Зверни увагу, де тобі знадобилося більше часу.'),
  ('Згадай, де вагався','Після спроби запиши, які запитання змусили тебе зупинитися.'),
  ('Слова поруч','Незнайоме слово спробуй зрозуміти з контексту.'),
  ('Перевір себе','А тепер перекажи зміст завдання своїми словами.'),
  ('Вимов уголос','Спробуй уголос пояснити свій вибір польською.'),
  ('Корисна помилка','Помітив помилку? Розбери її на конкретному прикладі.'),
  ('Короткий план','Обери одну тему для повторення замість усього підручника.'),
  ('Завтра ще раз','Наступного дня повернися до складного питання без нотаток.'),
  ('Порівняй спроби','Перевір, чи вдається цього разу відповісти швидше.'),
  ('На крок ближче','Зроби першу спробу тоді, коли ще є час підготуватися.'),
  ('Почни з малого','Для початку виділи кілька хвилин на одне завдання.'),
  ('Спробуй сьогодні','Відкрий {brand} і пройди пробний іспит з польської вже сьогодні.'),
 ],
 'ru': [
  ('Экзамен по польскому','Свободно заказываешь кофе по-польски, а перед экзаменом всё равно волнуешься?'),
  ('Знакомство с форматом','{brand} — симулятор экзамена по польскому языку{audience}.'),
  ('Пробная попытка','Представь, что экзамен уже сегодня. С какого задания ты начнёшь?'),
  ('Не спеши','Сначала дочитай условие до конца.'),
  ('Внимание к словам','Иногда одно короткое слово меняет весь смысл вопроса.'),
  ('Время на ответ','Поставь таймер и попробуй ответить без подсказок.'),
  ('Взвесь варианты','Если сомневаешься между двумя вариантами, объясни себе каждый из них.'),
  ('Найди подтверждение','Найди в тексте предложение, которое подтверждает твой ответ.'),
  ('В своём темпе','Обрати внимание, на что ушло больше всего времени.'),
  ('Трудные вопросы','После попытки запиши, на каких вопросах ты остановился.'),
  ('Слова рядом','Попробуй понять значение нового слова по контексту.'),
  ('Проверь себя','Перескажи условие своими словами.'),
  ('Скажи вслух','Попробуй устно объяснить свой выбор на польском.'),
  ('Полезная ошибка','Заметил ошибку? Разбери её на конкретном примере.'),
  ('План занятий','Выбери одну тему для повторения вместо целого учебника.'),
  ('Завтра ещё раз','На следующий день вернись к сложному вопросу без заметок.'),
  ('Сравни попытки','Проверь, получается ли на этот раз ответить быстрее.'),
  ('В день экзамена','Пусть первое знакомство с форматом экзамена пройдёт ещё дома.'),
  ('Начни с малого','Для начала выдели несколько минут на одно задание.'),
  ('Попробуй сегодня','Открой {brand} и пройди пробный экзамен по польскому уже сегодня.'),
 ],
 'pl': [
  ('Egzamin z polskiego','Swobodnie zamawiasz kawę po polsku, a na myśl o egzaminie czujesz stres?'),
  ('Poznaj format','{brand} to symulator egzaminu z języka polskiego{audience}.'),
  ('Pierwsza próba','Wyobraź sobie, że egzamin jest dziś. Od czego zaczniesz?'),
  ('Bez pośpiechu','Przeczytaj polecenie do końca.'),
  ('Każde słowo się liczy','Czasem jedno krótkie słowo zmienia sens całego pytania.'),
  ('Czas na odpowiedź','Ustaw minutnik i spróbuj odpowiedzieć bez podpowiedzi.'),
  ('Dwie możliwości','Wahasz się między dwiema odpowiedziami? Uzasadnij każdą z nich.'),
  ('Znajdź wskazówkę','Poszukaj w tekście zdania, które potwierdza twój wybór.'),
  ('W swoim tempie','Zwróć uwagę, co zajęło ci najwięcej czasu.'),
  ('Trudne pytania','Po próbie zapisz pytania, przy których pojawiły się wątpliwości.'),
  ('Kontekst','Spróbuj odgadnąć znaczenie nowego słowa z kontekstu.'),
  ('Sprawdź się','Powtórz polecenie własnymi słowami.'),
  ('Na głos','Wyjaśnij swój wybór na głos po polsku.'),
  ('Ucz się na błędach','Przeanalizuj błąd na konkretnym przykładzie.'),
  ('Plan powtórek','Wybierz do powtórki jeden temat zamiast całego podręcznika.'),
  ('Jutro jeszcze raz','Wróć jutro do trudnego pytania bez zaglądania do notatek.'),
  ('Porównaj próby','Sprawdź, czy tym razem odpowiedź zajmuje mniej czasu.'),
  ('Dzień egzaminu','Poznaj format egzaminu jeszcze w domu.'),
  ('Mały krok','Na początek poświęć kilka minut na jedno zadanie.'),
  ('Spróbuj dziś','Otwórz {brand} i podejdź do próbnego egzaminu z polskiego już dziś.'),
 ],
 'en': [
  ('Polish language exam','Ordering coffee in Polish feels easy. What about taking the exam?'),
  ('Try the format','{brand} is a Polish language exam simulator{audience}.'),
  ('Your first attempt','Imagine the exam is today. Which task would you start with?'),
  ('Take a moment','Read the instructions all the way through before you answer.'),
  ('Every word counts','One little word can change the meaning of a whole question.'),
  ('Time to answer','Set a timer and see how you do without looking at your notes.'),
  ('Two choices','Torn between two options? Make a case for each one.'),
  ('Find the evidence','Go back and find the sentence that supports your answer.'),
  ('Your own pace','Notice which part took you the longest.'),
  ('The tricky questions','Write down the questions that made you hesitate.'),
  ('Look for clues','Try guessing unfamiliar words from the context.'),
  ('Check yourself','Explain the task in your own words.'),
  ('Say it aloud','Try saying why you chose that answer out loud in Polish.'),
  ('Learn from a mistake','If you spot a mistake, work through a specific example.'),
  ('Make a plan','Pick one topic to review instead of the whole textbook.'),
  ('Try again tomorrow','Come back to the hardest question tomorrow without your notes.'),
  ('Compare attempts','See whether you can find the answer more quickly this time.'),
  ('Before exam day','Get to know the format at home before you walk into the exam room.'),
  ('Start small','Set aside a few minutes to try just one task.'),
  ('Try it today','Open {brand} and take a practice Polish exam today.'),
 ],
}
AUDIENCE = {'uk':' для іноземців','ru':' для иностранцев','pl':' dla obcokrajowców','en':' for non-native speakers'}

def copy_lines(brief, lang):
    if brief.kind == 'exam':
        audience = AUDIENCE[lang] if brief.foreigners else ''
        result = [(head,text.format(brand=brief.brand,audience=audience)) for head,text in EXAM_COPY[lang]]
        if lang=='uk' and not brief.app_mentioned:
            result[1]=(result[1][0],brief.brand+' — це симулятор іспиту з польської мови'+audience+'.')
        return result
    from promo_business import lines
    from source_translation import configured_for, translate_batch, usable_translation
    desc = brief.description
    if brief.automation and re.fullmatch(r'(?:автоматизац\w+|automation)(?:\s+(?:для|нашей|вашей|вашего|процессов|компании|компаний|бизнеса|фирм\w*|бизнес.процессов))*',desc,re.I):
        desc={'uk':'автоматизація бізнес-процесів','ru':'автоматизация бизнес-процессов',
              'en':'business process automation','pl':'automatyzacja procesów biznesowych'}[lang]
    elif lang in {'uk','ru'} and not re.search('[а-яіїєґё]',desc,re.I) and configured_for(lang):
        source=desc.rstrip('.!?')+'.'
        translated, = translate_batch([source],lang)
        if not usable_translation(source, translated):
            raise Incomplete
        desc=translated.rstrip('.')
    elif (lang in {'en','pl'} and re.search('[а-яіїєґё]',desc,re.I)
          or lang=='uk' and re.search('ы|э|ё|ъ|приложени|доставк[аи] свеж| для иностран',desc,re.I)
          or lang=='ru' and re.search('[їєґ]|застосун',desc,re.I)):
        raise Incomplete
    return lines(brief.brand,desc,lang,brief.kind,brief.automation)


def pronunciation(brand, lang):
    # The brand's original spelling stays on the artwork and in the SRT.
    if lang not in ('uk','ru'):
        return brand, {}
    words = {'pass':'Пас','polish':'Поліш' if lang=='uk' else 'Полиш',
             'n8n':'ен вісім ен' if lang=='uk' else 'эн восемь эн'}
    spoken = ' '.join(words.get(w.casefold(),w) for w in brand.split())
    aliases = {brand:spoken} if spoken!=brand else {}
    if 'Пас ' in spoken:
        aliases[spoken.replace('Пас ','Пасс ')]=spoken
    return spoken, aliases


def sentences(brief, lang):
    name,aliases = pronunciation(brief.brand,lang)
    rows=[]
    for head,caption in copy_lines(brief,lang):
        caption=' '.join(caption.split())
        rows.append(dict(text=caption,spoken_text=caption.replace(brief.brand,name),headline=head,language=lang))
    return rows,aliases


def plans(rows, low, high, rate, target):
    """Bounded selection by text length, retaining the hook, pitch and CTA."""
    # Cost orders the optional lines. Vary only the middle of the spot.
    required = (0,1,len(rows)-1)
    weights = (4,1,7,2,9,10,3,5,12,16,8,6,11,14,15,0,13)
    # Punctuation and short standalone sentences introduce pauses.
    def size(i):
        row=rows[i]['spoken_text']
        return len(row) + 1 + 3*len(re.findall(r'[.?!]',row))
    states = {(3,sum(map(size,required))):(0,())}
    for i in range(2,len(rows)-1):
        for (n,length),(cost,chosen) in list(states.items()):
            if n>=high:
                continue
            key=n+1,length+size(i)
            option=(cost+weights[i-2],chosen+(i,))
            if key not in states or option<states[key]:
                states[key]=option
    order=[]
    for (n,length),(cost,chosen) in states.items():
        if low<=n<=high:
            penalty = abs(length*rate-target) + (cost - (n-3)*(n-4)/2)*42
            order.append((penalty,(0,1,*chosen,len(rows)-1)))
    for _,selection in sorted(order)[:80]:
        yield [rows[i] for i in selection]
