"""Re-cut stills at actual word boundaries, with a complete beat as fallback."""
import json
import re
import uuid
import unicodedata
from alignment_core import _build_scene_timings


def _russian_multiplier(match):
    """WaveNet can interpret the number in a comparison as a calendar year."""
    small = ("", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять",
             "десять", "одиннадцать", "двенадцать", "тринадцать", "четырнадцать", "пятнадцать",
             "шестнадцать", "семнадцать", "восемнадцать", "девятнадцать")
    tens = ("", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят", "восемьдесят", "девяносто")
    hundreds = ("", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот", "семьсот", "восемьсот", "девятьсот")
    h, rest = divmod(int(match[2]), 100)
    tail = small[rest] if rest < 20 else (tens[rest//10] + " " + small[rest%10]).strip()
    return match[1] + (hundreds[h] + " " + tail).strip()


def _russian_periods(text):
    # Genitive only after an explicit part of a century. Preserve other Roman
    # numerals (spacecraft, monarchs, and centuries in other cases).
    century = {"XV": "пятнадцатого", "XVI": "шестнадцатого", "XVII": "семнадцатого",
               "XVIII": "восемнадцатого", "XIX": "девятнадцатого", "XX": "двадцатого", "XXI": "двадцать первого"}
    return re.sub(r"\b((?i:конец|конц[аеу]|начал[оаеу]|середин[аеуы]|половин[аеуы])\s+)(XV|XVI|XVII|XVIII|XIX|XX|XXI)"
                  r"(?=\s+(?:века\b|[—–-]\s+(?:кон|середин|начал|половин)\w*\s+[IVX]+\s+века\b))",
                  lambda m: m[1]+century[m[2]], text)


def spoken_form(text, language):
    """Disambiguate spoken numbers while preserving printed source values."""
    text = unicodedata.normalize("NFC", text).replace(chr(0x301), "")
    if language == "ru":
        return _russian_periods(re.sub(r"\b([Вв]\s+)([1-9]\d{0,2})(?=\s+раза?\b)", _russian_multiplier, text))
    if language != "uk":
        return text

    def tenths(match):
        whole, fraction = match.groups()
        one = whole.endswith("1") and not whole.endswith("11")
        if whole[-1] in "12" and whole not in ("11", "12"):
            tens = ("", "", "двадцять", "тридцять", "сорок", "п’ятдесят", "шістдесят", "сімдесят", "вісімдесят", "дев’яносто")
            whole = (tens[int(whole)//10] + " " + {"1": "одна", "2": "дві"}[whole[-1]]).strip()
        unit = "ціла" if one else "цілих"
        suffix = {"1": "одна десята", "2": "дві десятих"}.get(fraction, fraction + " десятих")
        return f"{whole} {unit} {suffix}"

    return re.sub(r"(?<![\w.,])([1-9]\d?|0),([1-9])(?=\s+(?:мільярда|мільйона)\b)", tenths, text)


def phrases(text, count):
    """Balance text at punctuation, avoiding dangling words and split numbers."""
    words = text.split()
    if count <= 1 or len(words) < count * 2 or len(text) < 20 * count:
        return [text]
    ideal = len(text)/count
    states = {0: (0, [])}
    for part in range(count):
        options = {}
        for start, (cost, chunks) in states.items():
            for end in range(start+2, len(words)-2*(count-part-1)+1):
                if part == count-1 and end != len(words):
                    continue
                chunk = " ".join(words[start:end])
                if end < len(words) and (
                    words[end-1].endswith(("—", "–", "-", "«")) or words[end] in {"—","–","-"}
                    or re.match(r"^(?:конец|конц[аеу]|начал[оаеу]|середин[аеуы]|половин[аеуы]|велик\w*|больш\w*|після|вся|почали|під|внаслідок|потому|после|during|after|the|of|big|wielki\w*)$", words[end-1], re.I)
                    or words[end-1][-1].isdigit() or len(words[end-1]) <= 2 and words[end-1].isalpha()
                    or re.match(r"^(?:тисяч\w*|мільярд\w*|миллион\w*|кельв\w*|million|billion|thousand)\b", words[end], re.I)
                ):
                    continue
                score = cost + ((len(chunk)-ideal)/ideal)**2
                if end < len(words) and not chunk.endswith((",",";",":",".","?","!")):
                    score += 0.21
                if end not in options or score < options[end][0]:
                    options[end] = (score, chunks+[chunk])
        states = options
    return states.get(len(words), (None, [text]))[1]


def aligned_cuts(job_id, slots, counts, ends, audio_ms, raw, aliases=None):
    """Use only the retained Whisper token times for this recording."""
    groups = []
    for slot, count in zip(slots, counts, strict=True):
        text = slot["text"]
        spoken = slot.get("spoken_text", text)
        chunks = phrases(text, count) if text == spoken else [spoken]
        language = slot.get("language")
        if " ".join(spoken_form(c, language) for c in chunks) != spoken_form(spoken, language):
            chunks = [spoken]
        groups.append(chunks)
    base = [[(slot["text"], round((a + (b-a)*i/n)/100)*100) for i in range(1, n+1)]
            for slot, n, a, b in zip(slots, counts, [0]+ends[:-1], ends, strict=True)]
    if not raw.is_file() or all(len(chunks) == 1 for chunks in groups):
        return base
    narration = " ".join(spoken_form(slot.get("spoken_text", slot["text"]), slot.get("language")) for slot in slots)
    rows = [{"scene_uuid":str(uuid.uuid5(uuid.UUID(job_id), f"cue:{k}:{i}")),
             "scene_key":f"{k}.{i}", "narration":spoken_form(chunk, slots[k].get("language"))}
            for k, group in enumerate(groups) for i,chunk in enumerate(group)]
    try:
        timing = _build_scene_timings(narration, rows, json.loads(raw.read_text()), audio_ms,
                                      observed_aliases=aliases)["scene_timings"]
    except (ValueError, KeyError, TypeError, OSError):
        # The worker already verified the full beat. A bad subphrase match
        # must not suppress words, guess a time, or trigger a new TTS send.
        return base
    offset = 0
    for i, group in enumerate(groups):
        block = timing[offset:offset+len(group)]
        offset += len(group)
        if len(group) < 2:
            continue
        start = ends[i-1] if i else 0
        stops = [round((a["end_ms"] + b["start_ms"])/200)*100
                 for a,b in zip(block, block[1:])] + [ends[i]]
        if all(b-a >= 900 for a,b in zip([start]+stops[:-1], stops)):
            if " ".join(group) != " ".join(slots[i]["text"].split()):
                raise ValueError("Phrase captions do not reconstruct the source beat")
            base[i] = list(zip(group,stops,strict=True))
    return base


def write_srt(path, captions):
    def stamp(ms):
        seconds, remainder = divmod(ms, 1000)
        minutes, seconds = divmod(seconds, 60)
        return f"{minutes//60:02}:{minutes%60:02}:{seconds:02},{remainder:03}"
    start = 0
    cues = []
    for text, end in captions:
        if not text.strip() or end <= start:
            raise ValueError("Caption timeline is incomplete")
        if cues and cues[-1][2] == text:
            cues[-1][1] = end
        else:
            cues.append([start,end,text])
        start = end
    path.write_text("".join(f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n\n"
                            for i,(a,b,text) in enumerate(cues,1)), encoding="utf-8")
    return len(cues)
