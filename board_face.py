"""Ultron as a circuit board (portrait zone 320x272), matching the 'board' face
of Ultron's visualizer: a chip reading U.L.T.R.O.N. with signals on the traces.

  offline    board dark, label dim, no current
  idle       calm green current flowing out of the chip, label breathes
  listening  cool cyan/blue signals flow INTO the chip
  thinking   amber current races, the label scrambles
  speaking   coloured pulses stream out, label glow follows the voice

Only the pulses and the label change per frame, so it stays smooth on the
~165 KB/s screen.
"""
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageFont

HERE = Path(__file__).resolve().parent
W, H = 320, 272

GREEN = (61, 220, 132)
GREEN_HOT = (166, 255, 208)
MINT = (143, 232, 184)
AMBER = (231, 195, 104)
AMBER_HOT = (255, 233, 174)
CYAN = (53, 224, 255)
BLUE = (95, 168, 255)
SPEAK_COLS = [(53, 224, 255), (157, 123, 255), (255, 77, 157), (95, 168, 255), (70, 226, 138), (231, 195, 104)]
TRACE = (34, 70, 50)
TRACE_LIT = (46, 96, 68)

STATE_COLORS = {
    "offline": (70, 90, 80),
    "idle": GREEN,
    "listening": CYAN,
    "thinking": AMBER,
    "speaking": (157, 123, 255),
}

CHIP = (22, 96, 298, 168)  # x0, y0, x1, y1
LABEL = "U.L.T.R.O.N."
SCRAMBLE = "01#$%&*+<>=?@ABCDEFHKMNRSTUVXZ"


def _font(size):
    try:
        return ImageFont.truetype(str(HERE / "assets" / "VT323-Regular.ttf"), size)
    except Exception:
        return ImageFont.truetype("consola.ttf", size - 6)


F_LABEL = _font(40)


def _scale(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _traces():
    """Polylines from chip pins out to the board edge (45-degree bends)."""
    x0, y0, x1, y1 = CHIP
    rnd = random.Random(7)
    paths = []
    tops = [44, 76, 112, 150, 186, 222, 262]
    for i, px in enumerate(tops):
        bend = rnd.choice([-1, 1]) * rnd.choice([0, 18, 30])
        mid = y0 - rnd.randint(16, 40)
        end_y = rnd.choice([-4, 14, 22])
        pts = [(px, y0), (px, mid), (px + bend, mid - abs(bend)), (px + bend, end_y)]
        paths.append(pts)
    for i, px in enumerate([52, 90, 128, 164, 204, 240, 276]):
        bend = rnd.choice([-1, 1]) * rnd.choice([0, 16, 28])
        mid = y1 + rnd.randint(14, 34)
        end_y = rnd.choice([H + 4, H - 20, H - 32])
        pts = [(px, y1), (px, mid), (px + bend, mid + abs(bend)), (px + bend, end_y)]
        paths.append(pts)
    for side in (-1, 1):
        for py in (114, 150):
            ex = x0 if side < 0 else x1
            far = -4 if side < 0 else W + 4
            mx = ex + side * rnd.randint(8, 14)
            pts = [(ex, py), (mx, py), (mx + side * 10, py + (10 if py > 130 else -10)), (far, py + (10 if py > 130 else -10))]
            paths.append(pts)
    out = []
    for pts in paths:
        segs, total = [], 0.0
        for a, b in zip(pts, pts[1:]):
            l = math.dist(a, b)
            segs.append((a, b, l))
            total += l
        out.append({"pts": pts, "segs": segs, "len": total,
                    "pad": 0 < pts[-1][1] < H and 0 < pts[-1][0] < W})
    return out


def _point_at(tr, s):
    """Point at distance s from the chip end."""
    s = max(0.0, min(tr["len"], s))
    for a, b, l in tr["segs"]:
        if s <= l:
            k = s / l if l else 0
            return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
        s -= l
    return tr["pts"][-1]


class UltronFace:  # keeps the name app.py imports
    def __init__(self):
        self.traces = _traces()
        self.base = self._build_base()
        self.pulses = []
        self.spawn_acc = 0.0
        self.last_t = None
        self.level = 0.0
        self.scram = list(LABEL)
        self.scram_t = 0.0
        self.label_cache = {}

    def _build_base(self):
        y, x = np.mgrid[0:H, 0:W].astype(np.float32)
        r = np.sqrt(((x - W / 2) / W) ** 2 + ((y - 132) / H) ** 2)
        v = np.clip(1 - r * 1.7, 0, 1)
        rgb = np.stack([2 + 10 * v, 7 + 26 * v, 5 + 14 * v], axis=-1)
        img = Image.fromarray(rgb.astype(np.uint8), "RGB")
        d = ImageDraw.Draw(img)
        for gx in range(0, W, 20):
            d.line([(gx, 0), (gx, H)], fill=(8, 18, 12))
        for gy in range(0, H, 20):
            d.line([(0, gy), (W, gy)], fill=(8, 18, 12))
        for tr in self.traces:
            d.line(tr["pts"], fill=TRACE, width=2, joint="curve")
            if tr["pad"]:
                ex, ey = tr["pts"][-1]
                d.ellipse((ex - 5, ey - 5, ex + 5, ey + 5), fill=(20, 36, 28), outline=(70, 110, 90), width=2)
                d.ellipse((ex - 1.5, ey - 1.5, ex + 1.5, ey + 1.5), fill=(4, 8, 6))
        x0, y0, x1, y1 = CHIP
        # pins
        for px in range(x0 + 14, x1 - 8, 14):
            d.rectangle((px - 2, y0 - 7, px + 2, y0 - 1), fill=(60, 74, 66))
            d.rectangle((px - 2, y1 + 1, px + 2, y1 + 7), fill=(60, 74, 66))
        for py in range(y0 + 12, y1 - 6, 12):
            d.rectangle((x0 - 7, py - 2, x0 - 1, py + 2), fill=(60, 74, 66))
            d.rectangle((x1 + 1, py - 2, x1 + 7, py + 2), fill=(60, 74, 66))
        # body
        d.rounded_rectangle((x0 - 2, y0 - 2, x1 + 2, y1 + 2), radius=5, fill=(30, 48, 38))
        d.rounded_rectangle((x0, y0, x1, y1), radius=4, fill=(5, 9, 7), outline=(52, 78, 62), width=1)
        d.rounded_rectangle((x0 + 4, y0 + 4, x1 - 4, y1 - 4), radius=3, outline=(16, 28, 22), width=1)
        return img

    # -- simulation ---------------------------------------------------------
    def _spawn(self, state):
        tr = random.choice(self.traces)
        if state == "listening":
            col, inward, speed = random.choice([CYAN, BLUE]), True, random.uniform(90, 140)
        elif state == "thinking":
            col, inward, speed = AMBER_HOT if random.random() < 0.3 else AMBER, random.random() < 0.5, random.uniform(150, 230)
        elif state == "speaking":
            col, inward, speed = random.choice(SPEAK_COLS), False, random.uniform(110, 190)
        else:
            col, inward, speed = GREEN_HOT if random.random() < 0.2 else GREEN, False, random.uniform(35, 60)
        self.pulses.append({"tr": tr, "s": tr["len"] if inward else 0.0, "v": -speed if inward else speed, "col": col})

    def _rate(self, state):
        return {"offline": 0.0, "idle": 1.2, "listening": 9.0, "thinking": 14.0}.get(
            state, 4.0 + 22.0 * self.level)

    def render(self, state, t, wave=None):
        dt = 0.1 if self.last_t is None else max(0.0, min(0.3, t - self.last_t))
        self.last_t = t
        if state == "speaking":
            amp = self._amp(wave, t)
        else:
            amp = 0.0
        self.level = self.level * 0.5 + amp * 0.5

        self.spawn_acc += self._rate(state) * dt
        while self.spawn_acc >= 1 and len(self.pulses) < 40:
            self._spawn(state)
            self.spawn_acc -= 1
        self.spawn_acc = min(self.spawn_acc, 2)
        alive = []
        for p in self.pulses:
            p["s"] += p["v"] * dt
            if 0 <= p["s"] <= p["tr"]["len"]:
                alive.append(p)
        self.pulses = alive

        img = self.base.copy()
        layer = Image.new("RGB", (W, H), (0, 0, 0))
        d = ImageDraw.Draw(layer)
        for p in self.pulses:
            back = -1 if p["v"] > 0 else 1
            for j, fade in enumerate((1.0, 0.55, 0.3, 0.15)):
                x, y = _point_at(p["tr"], p["s"] + back * j * 5)
                r = 2.4 - j * 0.4
                d.ellipse((x - r, y - r, x + r, y + r), fill=_scale(p["col"], fade))

        # corner LED
        x0, y0, x1, y1 = CHIP
        if state == "offline":
            led = (40, 60, 50)
        elif state == "thinking":
            led = AMBER if int(t * 8) % 2 else (60, 50, 20)
        else:
            led = _scale(STATE_COLORS[state], 0.55 + 0.45 * abs(math.sin(t * 2)))
        d.ellipse((x0 + 8, y0 + 8, x0 + 13, y0 + 13), fill=led)

        glow = layer.filter(ImageFilter.GaussianBlur(3))
        img = ImageChops.add(img, ImageChops.add(layer, glow))

        # label
        text, col, glow_k = self._label(state, t)
        img.paste(self._label_img(text, col, glow_k), (x0 + 6, y0 + 8))
        return img

    def _label(self, state, t):
        if state == "offline":
            return LABEL, (44, 74, 58), 0.0
        if state == "thinking":
            if t - self.scram_t > 0.09:
                self.scram_t = t
                self.scram = [ch if ch == "." or random.random() < 0.35 else random.choice(SCRAMBLE)
                              for ch in LABEL]
            return "".join(self.scram), AMBER_HOT, 0.8
        if state == "listening":
            return LABEL, _mix(MINT, CYAN, 0.55), 0.7
        if state == "speaking":
            k = round(self.level * 6) / 6
            return LABEL, _mix(MINT, GREEN_HOT, k), 0.5 + 0.5 * k
        k = round((0.5 + 0.5 * math.sin(t * 1.4)) * 5) / 5  # quantized breathing
        return LABEL, MINT, 0.35 + 0.35 * k

    def _label_img(self, text, col, glow_k):
        key = (text, col, round(glow_k, 2))
        if key in self.label_cache:
            return self.label_cache[key]
        x0, y0, x1, y1 = CHIP
        w, h = x1 - x0 - 12, y1 - y0 - 16
        bgc = self.base.crop((x0 + 6, y0 + 8, x0 + 6 + w, y0 + 8 + h))
        layer = Image.new("RGB", (w, h), (0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.text((w / 2, h / 2 + 2), text, font=F_LABEL, fill=col, anchor="mm")
        out = bgc
        if glow_k > 0:
            g = layer.filter(ImageFilter.GaussianBlur(5)).point(lambda v: int(v * glow_k))
            out = ImageChops.add(out, ImageChops.add(g, g))
        out = ImageChops.lighter(out, layer)
        if len(self.label_cache) > 300:
            self.label_cache.clear()
        self.label_cache[key] = out
        return out

    def _amp(self, wave, t):
        if wave:
            rms = (sum(x * x for x in wave) / len(wave)) ** 0.5
            return min(1.0, rms * 3.5)
        return min(1.0, 0.25 + 0.6 * abs(math.sin(t * 9.1)) * abs(math.sin(t * 2.3 + 1)))
