"""Original editorial posters. No app UI, inferred product features, or imported artwork."""
from functools import lru_cache
from math import cos, sin, tau

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

INK, CREAM, RED = "#171731", "#fff9ec", "#e93540"
GOLD, SKY, PINK, MINT = "#ffd643", "#99bbff", "#ffadba", "#92ebd3"
PALE = "#f4e9d8"


@lru_cache(maxsize=96)
def _font(size):
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)


def _fit(text, width, height, size, minimum, limit):
    """Use actual glyph bounds, including accents. Never ellipsize the brief."""
    words = text.split()
    if not words:
        return [], _font(size), size
    for px in range(size, minimum-1, -2):
        face = _font(px)
        # Shrink to fit whole words before allowing a forced character break.
        if px >= minimum+2 and any(face.getlength(w)>width-4 for w in words):
            continue
        leading = round(px * 1.18)
        rows = []
        line = ""
        for word in words:
            attempt = (line + " " + word).strip()
            if line and face.getlength(attempt) > width-4:
                rows.append(line)
                line = ""
            # Keep long, unspaced names visible too.
            if face.getlength(word) > width-4:
                for char in word:
                    if face.getlength(line+char) > width-4:
                        rows.append(line)
                        line = ""
                    line += char
            else:
                line = (line + " " + word).strip()
        rows.append(line)
        if len(rows) <= limit and len(rows)*leading <= height:
            # Balance the last line to avoid a single orphaned word.
            if len(rows) > 1:
                parts = rows[-2].split()
                while len(parts) > 1:
                    candidate = parts[-1] + " " + rows[-1]
                    if face.getlength(candidate) >= face.getlength(" ".join(parts)):
                        break
                    rows[-1] = candidate
                    rows[-2] = " ".join(parts[:-1])
                    parts.pop()
            return rows, face, leading
    raise ValueError("Advertising copy is too long for a readable frame")


def _title(pen, at, text, color, width, height, size, minimum, lines):
    rows, face, leading = _fit(text, width, height, size, minimum, lines)
    for i, row in enumerate(rows):
        l, top, r, bottom = face.getbbox(row)
        x = at[0] - (r+l)/2
        y = at[1] + (i-(len(rows)-1)/2)*leading - (bottom+top)/2
        pen.text((round(x), round(y)), row, font=face, fill=color)


def _burst(d, x, y, radius, points, color, inner=.68, turn=0):
    d.polygon([(x + radius*(1 if i%2 == 0 else inner)*cos(turn+i*tau/(points*2)),
                y + radius*(1 if i%2 == 0 else inner)*sin(turn+i*tau/(points*2)))
               for i in range(points*2)], fill=color)


def _tile(w, h):
    img = Image.new("RGBA", (w, h))
    return img, ImageDraw.Draw(img)


def _paste(page, tile, x, y, tilt=0, shadow=14):
    if tilt:
        tile = tile.rotate(tilt, Image.Resampling.BICUBIC, expand=True)
    top = int(x-tile.width/2), int(y-tile.height/2)
    if shadow:
        mask = tile.getchannel("A")
        soft = mask.filter(ImageFilter.GaussianBlur(12)).point(lambda n:n*0.17)
        page.paste("#100f2a", (top[0]+4, top[1]+shadow+7, top[0]+4+tile.width, top[1]+shadow+7+tile.height), soft)
        page.paste("#161630", (top[0]+3, top[1]+shadow, top[0]+3+tile.width, top[1]+shadow+tile.height), mask)
    page.paste(tile, top, tile.getchannel("A"))


def _speech(text, color, ink, width=590):
    tile, pen = _tile(width, 273)
    pen.rounded_rectangle((1, 1, width-2, 214), 90, fill=color, outline=INK, width=5)
    pen.polygon([(105, 212), (87, 264), (201, 212)], fill=color)
    pen.line([(105, 213), (87, 264), (201, 213)], INK, 5)
    _title(pen, (width//2, 103), text, ink, width-70, 180, 90, 26, 2)
    return tile


def _pencil(length):
    tile, p = _tile(length, 94)
    p.rounded_rectangle((0, 0, length-100, 92), 15, RED, INK, 4)
    p.polygon([(length-117, 2), (length-2, 46), (length-117, 91)], "#ffcf9b")
    p.polygon([(length-40, 31), (length-2, 46), (length-40, 62)], INK)
    p.rectangle((64, 2, length-114, 91), GOLD)
    p.rectangle((65, 60, length-114, 91), "#ed9326")
    p.rectangle((65, 3, length-114, 16), "#fff5ab")
    p.rectangle((64, 1, 105, 92), SKY, INK, 4)
    p.line([(65, 2), (length-114, 2), (length-2, 46), (length-114, 91), (65, 91)], INK, 4)
    return tile


def _notebook(text, color, ring=False):
    tile, p = _tile(442, 536)
    p.rounded_rectangle((3, 35, 438, 532), 37, color, INK, 6)
    if ring:
        for i in range(6):
            x = 56+66*i
            p.ellipse((x-13, 61, x+13, 87), INK)
            p.rounded_rectangle((x-10, 4, x+10, 78), 10, CREAM, INK, 4)
    _title(p, (221, 193), text, INK, 384, 160, 112, 18, 3)
    for i in range(4):
        p.line((55, 301+i*48, 390-(i==3)*105, 301+i*48), INK, 5)
    return tile


def _target(page, color):
    tile, p = _tile(558, 558)
    for i, tint in enumerate((CREAM, RED, CREAM, RED, CREAM, RED)):
        k = 3+45*i
        p.ellipse((k, k, 557-k, 557-k), tint, INK, 4 if not i else 0)
    _paste(page, tile, 477, 1018)
    dart, p = _tile(432, 138)
    p.polygon([(6, 69), (108, 8), (108, 128)], color, INK, 6)
    p.polygon([(285, 68), (347, 6), (422, 6), (373, 68), (422, 132), (347, 132)], color, INK, 5)
    p.line((91, 69, 371, 69), INK, 14)
    _paste(page, dart, 639, 866, 40, 6)


def _coffee(page):
    cup, p = _tile(420, 529)
    p.polygon([(26, 76), (393, 76), (345, 515), (75, 515)], CREAM, INK, 6)
    p.polygon([(346, 82), (386, 82), (341, 510), (272, 510)], PALE)
    p.polygon([(39, 177), (382, 177), (356, 405), (64, 405)], RED)
    p.rounded_rectangle((32, 4, 389, 82), 28, INK)
    p.rounded_rectangle((4, 55, 416, 105), 19, "#403f60", INK, 6)
    p.line((50, 23, 345, 23), "#62627e", 6)
    _title(p, (209, 282), "Kawa", CREAM, 277, 180, 84, 48, 1)
    _paste(page, cup, 429, 1051, 12)
    _paste(page, _speech("Dzień dobry!", GOLD, INK, 602), 666, 829, -6)


def _open_book(page, exam):
    book, p = _tile(772, 470)
    for side in (-1, 1):
        for offset, fill in ((20, SKY), (0, CREAM)):
            x = 386 + side * 370
            y = 44+offset
            p.polygon([(386, y+20), (386+side*160, y-18), (x, y-15),
                       (x, y+355), (386+side*160, y+355), (386, y+400)], fill, INK, 6)
        _title(p, (386+side*183, 166), ("Aa" if side<0 else "Ąą") if exam else ("…" if side<0 else "!"),
               RED if side>0 else INK, 310, 196, 146, 46, 1)
        for i in range(3):
            p.line((386+side*41, 276+i*41, 386+side*326, 256+i*41), INK, 6)
    _paste(page, book, 540, 1000, -6)
    _paste(page, _pencil(443), 656, 1220, 12, 8)


def _letters(page, chars, variation):
    for i, (x, y, angle, color) in enumerate(((259, 1086, 13, GOLD), (526, 881, -6, CREAM),
                                               (809, 1070, -16, SKY))):
        tile, p = _tile(264, 294)
        p.rounded_rectangle((2, 2, 262, 292), 32, color, INK, 6)
        _title(p, (132, 145), chars[i], INK, 223, 259, 194, 34, 1)
        _paste(page, tile, x, y+variation*(1 if i%2 else -1), angle)


def _envelope(page, phrase):
    pouch, p = _tile(676, 572)
    p.polygon([(5, 194), (337, 5), (670, 194), (668, 563), (5, 563)], RED, INK, 6)
    p.rounded_rectangle((70, 55, 605, 463), 35, CREAM, INK, 6)
    _title(p, (338, 172), phrase, INK, 480, 161, 90, 30, 2)
    p.polygon([(5, 194), (342, 378), (670, 194), (670, 562), (5, 562)], GOLD, INK, 6)
    p.polygon([(5, 562), (337, 342), (670, 562)], "#ffe887", INK, 6)
    _paste(page, pouch, 540, 990, 7)


def _orbit(page, text, accent, index):
    # Abstract paper orbits are also suitable for a brief without a physical product.
    for i, ang in enumerate((32, -32, 0)):
        tile, p = _tile(795, 233)
        p.ellipse((6, 6, 787, 225), None, (GOLD, accent, INK)[i], 12)
        _paste(page, tile, 540, 978, ang+(index%3-1)*11, 0)
    tile, p = _tile(416, 416)
    p.ellipse((4, 4, 412, 412), CREAM, INK, 6)
    _title(p, (208, 208), text, INK, 358, 262, 174, 18, 3)
    _paste(page, tile, 540, 975, 6)
    for x, y, color in [(237, 773, GOLD), (817, 1172, accent)]:
        tile, p = _tile(96, 96)
        p.ellipse((3, 3, 92, 92), color, INK, 5)
        _paste(page, tile, x, y, shadow=7)


def _illustration(page, kind, brand, caption, index, total, accent):
    if index != total-1 and len(brand)>16:
        # The full name remains at the top. Use initials on small props.
        brand = ''.join(word[0] for word in brand.split())[:4].upper()
    exam = kind == "exam"
    stage = index % 12
    cycle = index // 12
    if index == total-1:
        tag, p = _tile(815, 440)
        p.rounded_rectangle((3, 3, 810, 435), 76, CREAM, INK, 6)
        _title(p, (408, 217), brand, INK, 725, 336, 138, 20, 3)
        _paste(page, tag, 540, 998, 6)
        seal, p = _tile(210, 210)
        _burst(p, 105, 105, 104, 13, GOLD, .8)
        _burst(p, 105, 105, 69, 4, INK, .28)
        _paste(page, seal, 882, 811, -11, 5)
    elif stage == 0 and cycle:
        tile, p = _tile(720, 490)
        p.rounded_rectangle((4, 4, 716, 486), 53, CREAM, INK, 6)
        p.line((55, 377, 658, 377), SKY, 5)
        p.line((55, 139, 658, 139), SKY, 5)
        _title(p, (360, 232), "Ąą  Ęę" if exam else brand, INK, 615, 300, 170, 20, 3)
        _paste(page, tile, 529, 982, -9)
        _paste(page, _pencil(476), 621, 1216, 9, 6)
    elif exam and stage == 0 and any(w in caption.casefold() for w in ("кав", "кофе", "kaw", "coffee")):
        _coffee(page)
    elif stage == 0:
        _orbit(page, ("Ą" if not cycle else "Ż") if exam else brand, SKY, index)
    elif stage == 1:
        _paste(page, _notebook(("Polski" if not cycle else "Język") if exam else brand, CREAM, True),
               501, 974, 10 if not cycle else -7)
        _paste(page, _pencil(523), 677, 1107, 45 if not cycle else 26, 8)
    elif stage == 2:
        if exam:
            one, two = ("Cześć!", "Hej!") if not cycle else ("Jak się masz?", "Dobrze!")
        else:
            one, two = "?", "!"
        _paste(page, _speech(one, CREAM, INK), 439, 872, 8)
        _paste(page, _speech(two, GOLD, INK, 458), 699, 1120, -8)
    elif stage == 3:
        if cycle:
            paper, p = _tile(730, 540)
            p.polygon([(7, 152), (724, 6), (489, 534), (304, 371), (186, 490), (189, 288)],
                      CREAM, INK, 6)
            p.polygon([(186, 490), (189, 288), (724, 6), (303, 371)], SKY, INK, 6)
            p.polygon([(186, 490), (237, 313), (303, 371)], GOLD, INK, 6)
            p.line((238, 313, 724, 6), INK, 5)
            _paste(page, paper, 546, 993, 6)
        else:
            _target(page, GOLD)
    elif stage == 4:
        _letters(page, ("ŁęŻ" if not cycle else "ćŃŚ") if exam else "✦●◆", 148*cycle)
    elif stage == 5:
        if cycle:
            _envelope(page, "Dziękuję!" if exam else brand)
        else:
            _open_book(page, exam)
    elif stage == 6:
        _orbit(page, ("?" if not cycle else "!"), MINT, index)
    elif stage == 7:
        for j in range(3):
            text = (("Z", "Ź", "Ż") if not cycle else ("C", "Ć", "Cz"))[j] if exam else "✦●◆"[j]
            tile, p = _tile(298, 442)
            p.rounded_rectangle((3, 3, 294, 438), 30, (SKY, CREAM, GOLD)[j], INK, 6)
            _title(p, (149, 215), text, INK, 246, 317, 190, 72, 1)
            _paste(page, tile, 270+270*j, 960+70*(j-1)**2, (1-j)*(15+cycle*4))
    elif stage == 8 and cycle:
        _paste(page, _speech("Do jutra!" if exam else "…", CREAM, INK), 540, 992, -7)
        _burst(ImageDraw.Draw(page), 828, 849, 91, 4, GOLD, .34)
    elif stage == 8:
        _envelope(page, "Witam!" if exam else brand)
    elif stage == 9 and cycle:
        _paste(page, _notebook("Źź" if exam else "✦", GOLD), 364, 976, 14)
        _paste(page, _notebook("Żż" if exam else "◆", CREAM), 729, 1018, -9)
    elif stage == 9:
        pen = ImageDraw.Draw(page)
        points = [(166+i, 1150+53*sin(i/58)-.18*i) for i in range(613)]
        pen.line(points, accent, 15)
        _paste(page, _pencil(736), 519, 906, -20)
    elif stage == 10:
        tile, p = _tile(632, 632)
        _burst(p, 316, 316, 314, 18, GOLD, .86)
        _title(p, (316, 317), ("Tak!" if not cycle else "Brawo!") if exam else "✦", INK, 478, 338, 176, 44, 1)
        _paste(page, tile, 540, 970, 8)
    else:
        _paste(page, _notebook("ABC" if exam else brand, SKY), 408, 979, 12)
        _paste(page, _speech("Proszę!" if exam else "…", CREAM, INK, 521), 681, 1086, -7)


def render(path, brand, language, kind, headline, caption, index, total):
    """Paint one portrait frame. The caller owns speech timing and the exact brief."""
    if not 0 <= index < total or not brand.strip() or not caption.strip():
        raise ValueError("Invalid poster brief")
    mode = (0, 1, 2, 0, 3, 1, 0, 2, 1, 3, 0, 1)[index % 12]
    if index == total-1:
        mode = 2
    dark = mode in (1, 2)
    base, glow, accent = (
        ((255, 246, 224), (255, 213, 203), RED),
        ((24, 23, 54), (55, 53, 109), GOLD),
        ((189, 26, 50), (255, 71, 72), GOLD),
        ((170, 205, 255), (214, 235, 254), INK),
    )[mode]
    fg = CREAM if dark else INK
    # Subtle paper grain, low-resolution colour field and full-resolution type.
    y, x = np.mgrid[0:480, 0:270]
    f = np.exp(-(((x-(210 if index%2 else 60))/180)**2 + ((y-246)/154)**2))
    field = np.array(base) + f[:, :, None]*(np.subtract(glow, base))
    rng = np.random.default_rng(128+index)
    field += rng.normal(0, 1.8, f.shape)[:, :, None]
    page = Image.fromarray(np.uint8(field.clip(0, 255))).resize((1080, 1920), Image.Resampling.BICUBIC)
    pen = ImageDraw.Draw(page)
    _title(pen, (540, 128), brand, fg, 882, 117, 58, 18, 2)
    for i in range(total):
        left = round(80 + i*920/total)
        right = round(80 + (i+1)*920/total) - 6
        pen.rounded_rectangle((left, 217, right, 226), 4, accent if i<=index else ("#ff9490" if mode==2 else "#575570" if dark else "#b1aab2"))
    _title(pen, (540, 445), headline, fg, 935, 346, 142, 38, 3)
    for x, y, size in ((138, 827, 49), (900, 1188, 41), (832, 710, 24), (184, 1241, 23)):
        _burst(pen, x, y, size, 4, accent, .24, index*.16)
    _illustration(page, kind, brand, caption, index, total, accent)
    _title(pen, (540, 1581), caption, fg, 908, 401, 64, 30, 9)
    page.save(path, "JPEG", quality=94, subsampling=0)
