"""Original illustrations of stellar evolution. Text is supplied by the cited storyboard."""
from math import cos, sin, tau
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

GOLD = "#ffb95d"
MINT = "#81efdf"
WHITE = "#f3fbff"


def _label(pen, line, y, color, font):
    # Break long translated labels at a word boundary. Never abbreviate units.
    words = line.split()
    for size in range(52, 29, -2):
        face = font(size, True)
        if face.getlength(line) <= 874:
            lines = [line]
        else:
            breaks = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
            width = lambda pair: max(face.getlength(part) for part in pair)
            if not breaks or width(min(breaks, key=width)) > 874:
                continue
            lines = min(breaks, key=width)
        for i, part in enumerate(lines):
            pen.text((475, y + (i - (len(lines) - 1) / 2) * (size + 7)), part,
                     font=face, anchor="mm", fill=color)
        return
    raise ValueError("Science diagram label does not fit")


def draw(image, layout, labels, lang, font):
    a, b = labels
    canvas = image.crop((45, 145, 995, 1050))
    pen = ImageDraw.Draw(canvas)
    rng = random.Random(layout)
    cx, cy = 475, 452

    def polar(radius, angle):
        return round(cx + radius * cos(angle)), round(cy + radius * sin(angle))

    def disc(x, y, r, color, outline=None, stroke=2):
        pen.ellipse((x-r, y-r, x+r, y+r), color, outline, stroke)

    def glow(x, y, r, color, opacity=210):
        # The built-in radial mask ranges from 0 at the centre to 180 at the rim.
        mask = Image.radial_gradient("L").point([round(opacity * max(0, 1-i/180)**2) for i in range(256)])
        canvas.paste(color, (x-r, y-r, x+r, y+r), mask.resize((2*r, 2*r)))

    def sphere(x, y, r, base, surface, light):
        glow(x, y, round(r*1.6), surface)
        disc(x, y, r, base, surface, 3)
        glow(x, y, r, surface, 255)
        glow(x-r//4, y-r//4, r*3//4, light)
        pen.arc((x-r+6, y-r+6, x+r-6, y+r-6), 207, 296, light, 3)

    def vector(start, end, color, width=6):
        x, y = end
        dx, dy = x-start[0], y-start[1]
        scale = width / (dx*dx + dy*dy)**.5
        u, v = dx*scale, dy*scale
        pen.line((start, (x-2*u, y-2*v)), color, width)
        pen.polygon([(x, y), (x-4*u+2*v, y-4*v-2*u), (x-4*u-2*v, y-4*v+2*u)], color)

    def neutron(x, y, r):
        sphere(x, y, r, "#245780", "#67e5fa", "#efffff")

    for _ in range(175):
        x, y = rng.randrange(45, 905), rng.randrange(132, 775)
        disc(x, y, rng.choice([1, 1, 1, 2]), rng.choice(["#26445b", "#385574", "#466684"]))
    glow(cx, cy, 360, "#1c537c", 135)

    if layout == "iron_core":
        # Cut away part of the glowing envelope to expose the central region.
        glow(cx, cy, 340, "#f26d21")
        sphere(cx, cy, 252, "#b33a20", "#ffae3c", "#fff4b3")
        for _ in range(1350):
            x, y = polar(248*rng.random()**.5, rng.uniform(0, tau))
            disc(x, y, rng.randrange(1, 4), rng.choice(["#ee892f", "#dc5223", "#f7b348"]))
        for r, fill in [(252, "#702438"), (193, "#cf5432"), (138, "#ffb344"), (95, "#702638")]:
            pen.pieslice((cx-r, cy-r, cx+r, cy+r), -104, 31, fill, "#ffdc8c", 3)
        neutron(cx, cy, 65)
        pen.line([(cx, cy), (757, cy+165), (757, 707), (668, 753)], MINT, 4)
        disc(cx, cy, 9, WHITE)
        disc(668, 753, 7, MINT)
    elif layout == "fuel":
        # Inward compression and the counteracting support of the core.
        for r, color in [(264, "#784337"), (237, "#9a5134"), (212, GOLD)]:
            disc(cx, cy, r, None, color, 3)
        for i in range(8):
            angle = tau*(i+.5)/8
            vector(polar(336, angle), polar(228, angle), GOLD, 8)
            vector(polar(105, angle), polar(195, angle), MINT, 7)
        neutron(cx, cy, 89)
    elif layout == "capture":
        # Electric charges on the reactants, neutral products underneath.
        sphere(314, 257, 48, "#283b96", "#88b4ff", WHITE)
        sphere(636, 257, 92, "#ae4429", GOLD, "#fff5b2")
        for x in (314, 636):
            pen.line((x-19, 257, x+19, 257), WHITE, 8)
        pen.line((636, 238, 636, 276), WHITE, 8)
        for y in (257, 650):
            pen.line((455, y, 495, y), WHITE, 5)
            pen.line((475, y-20, 475, y+20), WHITE, 5)
        for y in (380, 518):
            pen.line((200, y, 740, y), "#2c5069", 2)
        vector((475, 398), (475, 500), GOLD, 10)
        neutron(314, 650, 92)
        pen.line([(534+i, 650+17*sin(i/11)) for i in range(159)], MINT, 5)
        glow(705, 650, 66, MINT)
        disc(705, 650, 12, WHITE)
    elif layout == "neutrinos":
        for i in range(14):
            angle = i*tau/14
            radius = rng.randint(236, 300)
            coords = [polar(r, angle + 8*sin(r/12)/r) for r in range(119, radius)]
            pen.line(coords, MINT, 4)
            x, y = coords[-1]
            glow(x, y, 36, MINT)
            disc(x, y, 7, WHITE)
            vector(polar(radius+7, angle), polar(radius+30, angle), MINT, 4)
        for i in range(6):
            neutron(*polar(69, i*tau/6), 32)
        neutron(cx, cy, 32)
    elif layout in ("ejecta", "remnant"):
        # Correlated ripples give the shell depth without reusing a photograph.
        expanding = layout == "ejecta"
        shell = Image.new("RGB", canvas.size)
        brush = ImageDraw.Draw(shell)
        for layer in range(54):
            color = rng.choice(["#c6602a", "#f59f4f", "#74c6df"] if expanding else
                               ["#2867ad", "#38b7ac", "#4483ba", "#f39b66"])
            r = rng.gauss(170 if expanding else 248, 21 if expanding else 35)
            phase = layer/23
            ring = []
            for j in range(421):
                t = j*tau/420
                radius = r+19*sin(6*t+phase)+11*cos(13*t-phase)+7*sin(23*t+phase)+rng.uniform(-4, 4)
                ring.append((cx+radius*cos(t)*1.17, cy+radius*sin(t)*.84))
            brush.line(ring, color, width=rng.randrange(1, 4))
        haze = shell.filter(ImageFilter.GaussianBlur(radius=17))
        canvas.paste(ImageChops.add(canvas, ImageChops.add(haze, shell)))
        if expanding:
            for i in range(8):
                t = i*tau/8
                vector(polar(202, t), polar(320+42*abs(cos(t)), t), GOLD, 7)
            glow(cx, cy, 197, "#ff680e", 255)
            glow(cx, cy, 127, "#ffe16a", 255)
            for i in range(85):
                angle = rng.uniform(0, tau)
                pen.line([polar(14, angle), polar(rng.randrange(47, 134), angle)], GOLD, 2)
            glow(cx, cy, 89, WHITE, 255)
            disc(cx, cy, 35, "#fff8d2")
        else:
            glow(cx, cy, 155, "#318ddb", 220)
            pen.line((cx-118, cy, cx+118, cy), "#7bcbe3", 2)
            pen.line((cx, cy-86, cx, cy+86), "#7bcbe3", 2)
            neutron(cx, cy, 33)
            glow(cx, cy, 46, WHITE, 255)
    else:
        raise ValueError("Unknown science illustration")

    _label(pen, a, 66, GOLD if layout in ("iron_core", "fuel", "capture", "ejecta") else WHITE, font)
    _label(pen, b, 840, GOLD if layout == "ejecta" else MINT, font)
    image.paste(canvas, (45, 145))
