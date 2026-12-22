"""Gaming-mode scene: Horde logo with rising embers and WoW-style stat bars
(portrait 320x480). Uses assets/horde.png (cropped from the owner's wallpaper).
Only the embers, the logo's centre gem and the numbers change between frames."""
import math
import random
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageChops, ImageFilter

HERE = Path(__file__).resolve().parent
W, H = 320, 480
GOLD = (222, 180, 80)
GOLD_DARK = (120, 88, 34)
PARCH = (236, 220, 180)

LOGO_ZONE = (0, 0, 320, 236)
BAR_Y0 = 262
BARS = [  # key, label, colour (health / mana / rage / energy)
    ("cpu", "CPU", (40, 176, 48)),
    ("gpu", "GPU", (36, 92, 220)),
    ("ram", "RAM", (196, 28, 28)),
    ("vram", "VRAM", (226, 196, 36)),
]
BAR_H, BAR_GAP = 30, 8


def _font(names, size):
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except Exception:
            pass
    return ImageFont.load_default()


F_TITLE = _font(["georgiab.ttf", "palab.ttf"], 19)
F_BAR = _font(["georgiab.ttf", "palab.ttf"], 14)
F_CLOCK = _font(["georgiab.ttf", "palab.ttf"], 30)
F_SMALL = _font(["georgia.ttf", "pala.ttf"], 13)
F_ORB = _font(["georgiab.ttf", "palab.ttf"], 14)


def _background():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((x - W / 2) / W) ** 2 + ((y - 110) / H) ** 2 * 1.4)
    v = np.clip(1 - r * 1.9, 0, 1) ** 1.5
    rgb = np.stack([8 + 70 * v, 4 + 10 * v, 4 + 4 * v], axis=-1)
    return Image.fromarray(rgb.astype(np.uint8), "RGB")


def _outlined(d, xy, text, font, fill, anchor="mm"):
    x, y = xy
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1)):
        d.text((x + dx, y + dy), text, font=font, fill=(0, 0, 0), anchor=anchor)
    d.text(xy, text, font=font, fill=fill, anchor=anchor)


class HordeScene:
    def __init__(self, picture=None, title="FOR THE HORDE"):
        """picture: your own image for the top of the gaming scene (None or
        the default path = the Horde logo). title: the line under it."""
        self.bg = _background()
        default = HERE / "assets" / "horde.png"
        custom = bool(picture) and Path(picture).resolve() != default.resolve()
        base = self.bg.copy()
        if custom:
            from picture_scene import fit_image
            try:
                logo = fit_image(Image.open(picture), "fit", (W - 16, 228), bg=(0, 0, 0))
            except Exception:
                custom = False
        if not custom and default.exists():
            logo = Image.open(default).convert("RGB")
            logo = logo.resize((int(logo.width * 1.06), int(logo.height * 1.06)), Image.LANCZOS)
        elif not custom:
            # no logo shipped (the public repo has none): a plain crossed-swords emblem
            logo = Image.new("RGB", (220, 220), (0, 0, 0))
            ld = ImageDraw.Draw(logo)
            for a, b in (((40, 40), (180, 180)), ((180, 40), (40, 180))):
                ld.line([a, b], fill=GOLD, width=9)
            ld.line([(50, 130), (90, 170)], fill=GOLD_DARK, width=7)   # cross-guards
            ld.line([(170, 130), (130, 170)], fill=GOLD_DARK, width=7)
            ld.ellipse((88, 88, 132, 132), outline=GOLD, width=6)
        self.logo_pos = ((W - logo.width) // 2, 8)
        region = (self.logo_pos[0], self.logo_pos[1],
                  self.logo_pos[0] + logo.width, self.logo_pos[1] + logo.height)
        # black background pictures blend into the warm glow
        base.paste(ImageChops.lighter(base.crop(region), logo), region[:2])
        d = ImageDraw.Draw(base)
        if title:
            _outlined(d, (W // 2, 246), title, F_TITLE, GOLD)
        d.line([(30, 258), (290, 258)], fill=GOLD_DARK, width=1)
        self.base = base
        # centre gem of the Horde logo (pulses); no gem on a custom picture
        if custom:
            self.gem = None
        else:
            gx, gy = self.logo_pos[0] + 100 * 1.06, self.logo_pos[1] + 78 * 1.06
            self.gem = (int(gx - 20), int(gy - 22), int(gx + 20), int(gy + 22))
        self.embers = [self._new_ember(random.uniform(0, 1)) for _ in range(9)]
        self.frame = base.copy()
        self._last_t = None

    def _new_ember(self, life=0.0):
        return {"x": random.uniform(70, 250), "y0": random.uniform(190, 232),
                "speed": random.uniform(18, 40), "life": life, "drift": random.uniform(-0.6, 0.6),
                "ph": random.uniform(0, 6.28)}

    # -- animated top part -----------------------------------------------
    def draw_logo(self, t):
        dt = 0.1 if self._last_t is None else min(0.5, t - self._last_t)
        self._last_t = t
        top = self.base.crop(LOGO_ZONE)
        layer = Image.new("RGB", top.size, (0, 0, 0))
        d = ImageDraw.Draw(layer)
        # gem pulse
        p = 0.5 + 0.5 * math.sin(t * 2.2)
        x0, y0, x1, y1 = self.gem or (0, 0, 0, 0)
        if self.gem:
            d.polygon([((x0 + x1) / 2, y0 + 6), (x1 - 4, (y0 + y1) / 2), ((x0 + x1) / 2, y1 - 6),
                       (x0 + 4, (y0 + y1) / 2)], fill=(int(120 * p), int(20 * p), 0))
        # embers
        for e in self.embers:
            e["life"] += dt * e["speed"] / 160
            if e["life"] >= 1:
                e.update(self._new_ember())
            y = e["y0"] - e["life"] * 190
            x = e["x"] + math.sin(t * 2 + e["ph"]) * 6 + e["drift"] * e["life"] * 40
            k = (1 - e["life"]) * (0.6 + 0.4 * math.sin(t * 7 + e["ph"]))
            r = 1.8
            d.ellipse((x - r, y - r, x + r, y + r), fill=(int(255 * k), int(140 * k), int(30 * k)))
        top = ImageChops.add(top, layer)
        self.frame.paste(top, LOGO_ZONE[:2])

    # -- stats -------------------------------------------------------------
    def _bars_img(self, v):
        """The bar panel, drawn at 2x and scaled down for smooth curves."""
        k = 2
        top, bot = BAR_Y0, BAR_Y0 + 4 * (BAR_H + BAR_GAP) + 4
        pw, ph = W * k, (bot - top) * k
        img = self.base.crop((0, top, W, bot)).resize((pw, ph))
        d = ImageDraw.Draw(img)
        # framed panel
        d.rounded_rectangle((6 * k, 0, (W - 6) * k, ph - 1), radius=14 * k, fill=(22, 12, 7),
                            outline=GOLD_DARK, width=2 * k)
        d.rounded_rectangle((9 * k, 3 * k, (W - 9) * k, ph - 3 * k), radius=12 * k, outline=(170, 128, 56), width=k)
        for i, (key, label, col) in enumerate(BARS):
            cy = (6 + i * (BAR_H + BAR_GAP) + BAR_H // 2) * k
            bh = 22 * k
            x0, x1 = 40 * k, (W - 20) * k
            y0, y1 = cy - bh // 2, cy + bh // 2
            r = bh // 2
            # frame: bronze rim, gold inner line, dark trough
            d.rounded_rectangle((x0 - 3 * k, y0 - 3 * k, x1 + 3 * k, y1 + 3 * k), radius=r + 3 * k, fill=(92, 62, 24))
            d.rounded_rectangle((x0 - 2 * k, y0 - 2 * k, x1 + 2 * k, y1 + 2 * k), radius=r + 2 * k, fill=(214, 172, 84))
            d.rounded_rectangle((x0, y0, x1, y1), radius=r, fill=(14, 9, 6))
            pct = v.get(key)
            if pct:
                fw = max(bh, int((x1 - x0) * min(pct, 100) / 100))
                grad = Image.new("RGB", (fw, bh))
                gd = ImageDraw.Draw(grad)
                light = tuple(min(255, c + 70) for c in col)
                dark = tuple(int(c * 0.45) for c in col)
                for yy in range(bh):
                    t = yy / (bh - 1)
                    c = [int(light[j] + (dark[j] - light[j]) * t) for j in range(3)] if t < 0.5 else                         [int(col[j] + (dark[j] - col[j]) * (t - 0.5) * 2) for j in range(3)]
                    gd.line([(0, yy), (fw, yy)], fill=tuple(c))
                gd.rounded_rectangle((r // 2, 2 * k, fw - r // 2, bh // 3), radius=bh // 6,
                                     fill=tuple(min(255, c + 110) for c in col))
                m = Image.new("L", (fw, bh), 0)
                ImageDraw.Draw(m).rounded_rectangle((0, 0, fw - 1, bh - 1), radius=r, fill=255)
                img.paste(grad, (x0, y0), m)
            # gem orb at the start of the bar
            ox, orr = 24 * k, 15 * k
            d.ellipse((ox - orr - 2 * k, cy - orr - 2 * k, ox + orr + 2 * k, cy + orr + 2 * k), fill=(92, 62, 24))
            d.ellipse((ox - orr, cy - orr, ox + orr, cy + orr), fill=(222, 182, 92))
            for j in range(10, 0, -1):
                rr = orr * 0.8 * j / 10
                c = tuple(int(col[n] * (0.35 + 0.65 * (1 - j / 10)) + 60 * (1 - j / 10)) for n in range(3))
                d.ellipse((ox - rr - k, cy - rr - k, ox + rr - k, cy + rr - k), fill=c)
            d.ellipse((ox - 11 * k, cy - 11 * k, ox - 7 * k, cy - 8 * k), fill=(255, 255, 240))
        return img.resize((W, bot - top), Image.LANCZOS), top

    def draw_stats(self, v):
        f = self.frame
        f.paste(self.base.crop((0, BAR_Y0, W, H)), (0, BAR_Y0))
        panel, top = self._bars_img(v)
        f.paste(panel, (0, top))
        d = ImageDraw.Draw(f)
        for i, (key, label, col) in enumerate(BARS):
            cy = BAR_Y0 + 6 + i * (BAR_H + BAR_GAP) + BAR_H // 2
            pct = v.get(key)
            _shadowed(d, (24, cy), label[0], F_ORB, (255, 246, 220), anchor="mm")
            text = f"{label}  {pct:.0f}%" if pct is not None else f"{label}  --"
            _shadowed(d, (54, cy), text, F_BAR, (255, 255, 255), anchor="lm")
            extra = ""
            if key == "gpu" and v.get("gpu_temp") is not None:
                extra = f"{v['gpu_temp']}°C"
            elif key == "ram" and v.get("ram_used") is not None:
                extra = f"{v['ram_used']:.1f} / {v['ram_total']:.0f} GB"
            elif key == "vram" and v.get("vram_used") is not None:
                extra = f"{v['vram_used']:.1f} / {v['vram_total']:.0f} GB"
            elif key == "cpu" and v.get("cpu_ghz"):
                extra = f"{v['cpu_ghz']:.1f} GHz"
            if extra:
                _shadowed(d, (W - 30, cy), extra, F_BAR, PARCH, anchor="rm")
        # bottom: server time + network
        now = datetime.now()
        yb = BAR_Y0 + 4 * (BAR_H + BAR_GAP) + 12
        _shadowed(d, (16, yb + 18), now.strftime("%H:%M"), F_CLOCK, GOLD, anchor="lm")
        d.text((112, yb + 8), "Server time", font=F_SMALL, fill=(170, 128, 56))
        d.text((112, yb + 24), now.strftime("%a %d %b"), font=F_SMALL, fill=PARCH)
        for k, (val, down) in enumerate(((v.get("down"), True), (v.get("up"), False))):
            ty = yb + 8 + k * 16
            d.text((W - 16, ty), _rate(val), font=F_SMALL, fill=PARCH, anchor="ra")
            tx = W - 16 - d.textlength(_rate(val), font=F_SMALL) - 14
            tri = [(tx, ty + 4), (tx + 9, ty + 4), (tx + 4.5, ty + 12)] if down else                   [(tx, ty + 12), (tx + 9, ty + 12), (tx + 4.5, ty + 4)]
            d.polygon(tri, fill=GOLD)


def _shadowed(d, xy, text, font, fill, anchor="mm"):
    x, y = xy
    d.text((x + 1, y + 2), text, font=font, fill=(0, 0, 0), anchor=anchor)
    d.text((x + 1, y + 1), text, font=font, fill=(20, 10, 4), anchor=anchor)
    d.text(xy, text, font=font, fill=fill, anchor=anchor)


def _rate(b):
    if b is None:
        return "--"
    for unit in ("B/s", "KB/s", "MB/s"):
        if b < 1024:
            return f"{b:.0f} {unit}"
        b /= 1024
    return f"{b:.1f} GB/s"
