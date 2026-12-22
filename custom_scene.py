"""'Custom skin' scene: draws a skin made in the Porthole customizer.

A skin is one JSON file (customizer/skin-format.md):

  {
    "porthole": 1,
    "name": "My skin",
    "background": {"color": "#05070c", "image": "<data: URL or file path>", "fit": "fill"},
    "widgets": [
      {"type": "bar",   "metric": "cpu", "x": 20, "y": 300, "w": 280, "h": 14, ...},
      {"type": "text",  "source": "clock", "x": 20, "y": 40, "w": 280, "h": 40, ...},
      {"type": "image", "src": "<data: URL or file path>", "x": 0, "y": 0, "w": 100, "h": 100}
    ]
  }

Pictures can be PNG, JPG, WEBP or animated GIF. The screen takes about
100 KB/s, so a GIF that fills the whole screen plays at roughly one frame every
3 seconds; small animated stickers play much smoother.
"""
import base64
import io
import json
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageSequence

from picture_scene import fit_image

HERE = Path(__file__).resolve().parent
W, H = 320, 480

# metric -> (bar maximum, text formatter)
def _pct(v):
    return "--" if v is None else f"{v:.0f}%"


def _rate(b):
    if b is None:
        return "--"
    for unit in ("B/s", "KB/s", "MB/s"):
        if b < 1024:
            return f"{b:.0f} {unit}"
        b /= 1024
    return f"{b:.1f} GB/s"


BAR_METRICS = {
    "cpu": ("CPU", 100, _pct),
    "gpu": ("GPU", 100, _pct),
    "ram": ("RAM", 100, _pct),
    "vram": ("VRAM", 100, _pct),
    "gpu_temp": ("GPU TEMP", 100, lambda v: "--" if v is None else f"{v:.0f}°C"),
}


def text_for(source, v, custom=""):
    now = datetime.now()
    if source == "clock":
        return now.strftime("%H:%M")
    if source == "clock_s":
        return now.strftime("%H:%M:%S")
    if source == "clock12":
        return now.strftime("%I:%M %p").lstrip("0")
    if source == "date":
        return now.strftime("%d.%m.%Y")
    if source == "day":
        return now.strftime("%A").upper()
    if source in BAR_METRICS:
        return BAR_METRICS[source][2](v.get(source))
    if source == "cpu_ghz":
        g = v.get("cpu_ghz")
        return "--" if not g else f"{g:.1f} GHz"
    if source == "ram_used":
        return "--" if v.get("ram") is None else f"{v['ram_used']:.1f}/{v['ram_total']:.0f} GB"
    if source == "vram_used":
        return "--" if v.get("vram") is None else f"{v['vram_used']:.1f}/{v['vram_total']:.0f} GB"
    if source == "down":
        return "DL " + _rate(v.get("down"))
    if source == "up":
        return "UL " + _rate(v.get("up"))
    return custom or ""


def color(c, default=(255, 255, 255)):
    try:
        c = str(c).lstrip("#")
        if len(c) == 3:
            c = "".join(ch * 2 for ch in c)
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return default


def auto_color(p):
    """Green under 60, amber under 85, red above (the 'traffic light' option)."""
    if p is None:
        return (110, 116, 128)
    if p < 60:
        return (61, 220, 132)
    if p < 85:
        return (231, 195, 104)
    return (255, 77, 94)


_FONTS = {}


def font(kind, size):
    size = max(6, int(size))
    key = (kind, size)
    if key not in _FONTS:
        names = {
            "pixel": [str(HERE / "assets" / "VT323-Regular.ttf")],
            "serif": ["georgia.ttf", "pala.ttf", "DejaVuSerif.ttf"],
            "mono": ["consola.ttf", "cour.ttf", "DejaVuSansMono.ttf"],
        }.get(kind, ["bahnschrift.ttf", "segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"])
        f = None
        for n in names:
            try:
                f = ImageFont.truetype(n, size)
                break
            except Exception:
                continue
        _FONTS[key] = f or ImageFont.load_default()
    return _FONTS[key]


def open_source(src):
    """A picture from a data: URL or a file path (relative to the app folder)."""
    if not src:
        return None
    src = str(src)
    if src.startswith("data:"):
        raw = base64.b64decode(src.split(",", 1)[1])
        return Image.open(io.BytesIO(raw))
    p = Path(src)
    if not p.is_absolute():
        p = HERE / p
    return Image.open(p)


def load_frames(src, size, fit, cap=120):
    """[(RGBA frame, seconds)] for a still or animated picture."""
    img = open_source(src)
    if img is None:
        return []
    out = []
    for fr in ImageSequence.Iterator(img):
        f = ImageOps.exif_transpose(fr.copy()).convert("RGBA")
        if fit == "stretch":
            f = f.resize(size, Image.LANCZOS)
        elif fit == "fit":
            f = ImageOps.contain(f, size, Image.LANCZOS)
            box = Image.new("RGBA", size, (0, 0, 0, 0))
            box.paste(f, ((size[0] - f.width) // 2, (size[1] - f.height) // 2))
            f = box
        else:
            f = ImageOps.fit(f, size, Image.LANCZOS)
        out.append((f, max(0.05, fr.info.get("duration", 100) / 1000)))
        if len(out) >= cap:
            break
    return out


def pick_frame(frames, t):
    if not frames:
        return None
    if len(frames) == 1:
        return frames[0][0]
    total = sum(d for _, d in frames)
    x = t % total
    for f, d in frames:
        if x < d:
            return f
        x -= d
    return frames[-1][0]


def notice(lines):
    img = Image.new("RGB", (W, H), (20, 0, 0))
    d = ImageDraw.Draw(img)
    for i, ln in enumerate(lines):
        d.text((12, H // 2 - 30 + i * 20), ln[:40], font=font("clean", 15), fill=(255, 190, 190))
    return img


class CustomScene:
    def __init__(self, skin_path):
        self.frame = Image.new("RGB", (W, H), (0, 0, 0))
        self.values = {}
        self.error = None
        try:
            skin = json.loads(Path(skin_path).read_text(encoding="utf-8"))
            self._load(skin)
        except Exception as e:
            self.error = notice(["Custom skin could not load:", Path(str(skin_path)).name,
                                 type(e).__name__ + ": " + str(e)[:60]])

    def _load(self, skin):
        bg = skin.get("background") or {}
        self.bg_color = color(bg.get("color", "#000000"), (0, 0, 0))
        self.bg_frames = []
        if bg.get("image"):
            self.bg_frames = load_frames(bg["image"], (W, H), bg.get("fit", "fill"))
        self.widgets = []
        for w in skin.get("widgets", []):
            w = dict(w)
            w["x"], w["y"] = int(w.get("x", 0)), int(w.get("y", 0))
            w["w"], w["h"] = max(1, int(w.get("w", 40))), max(1, int(w.get("h", 20)))
            if w.get("type") == "image":
                try:
                    w["_frames"] = load_frames(w.get("src"), (w["w"], w["h"]), w.get("fit", "fit"))
                except Exception:
                    w["_frames"] = []
            self.widgets.append(w)
        self.animated = len(self.bg_frames) > 1 or any(
            len(w.get("_frames", [])) > 1 for w in self.widgets)

    # same interface as PictureScene
    def draw_stats(self, v):
        self.values = dict(v)

    def draw_picture(self, t):
        if self.error is not None:
            self.frame.paste(self.error, (0, 0))
            return
        base = Image.new("RGBA", (W, H), self.bg_color + (255,))
        bgf = pick_frame(self.bg_frames, t)
        if bgf is not None:
            base.alpha_composite(bgf)
        d = ImageDraw.Draw(base)
        for w in self.widgets:
            kind = w.get("type")
            try:
                if kind == "image":
                    f = pick_frame(w.get("_frames"), t)
                    if f is not None:
                        base.alpha_composite(f, (w["x"], w["y"]))
                elif kind == "bar":
                    self._bar(d, w)
                elif kind == "text":
                    self._text(d, w)
            except Exception:
                continue
        self.frame.paste(base.convert("RGB"), (0, 0))

    def _label_line(self, d, w, left, right):
        size = int(w.get("size", 18))
        f = font(w.get("font", "pixel"), size)
        col = color(w.get("text", "#e6e6e6"))
        y = w["y"] - 3
        if left:
            self._say(d, (w["x"], y), left, f, col, "ld", w)
        if right:
            self._say(d, (w["x"] + w["w"], y), right, f, col, "rd", w)

    def _say(self, d, xy, txt, f, col, anchor, w):
        if w.get("shadow", True):
            d.text((xy[0] + 1, xy[1] + 1), txt, font=f, fill=(0, 0, 0, 200), anchor=anchor)
        d.text(xy, txt, font=f, fill=col, anchor=anchor)

    def _bar(self, d, w):
        metric = w.get("metric", "cpu")
        name, top, fmt = BAR_METRICS.get(metric, BAR_METRICS["cpu"])
        val = self.values.get(metric)
        frac = 0.0 if val is None else max(0.0, min(1.0, val / top))
        x, y, bw, bh = w["x"], w["y"], w["w"], w["h"]
        fill = auto_color(val if top == 100 else None) if w.get("autocolor") else color(w.get("color", "#3ddc84"))
        track = color(w.get("track", "#1a2230"))
        style = w.get("style", "solid")
        vertical = w.get("dir") == "v"
        radius = min(bw, bh) // 2 if style == "rounded" else 0
        if style == "segments":
            n = max(2, int(w.get("segments", 20)))
            gap = 2
            length = bh if vertical else bw
            seg = (length - gap * (n - 1)) / n
            lit = round(n * frac)
            for k in range(n):
                a = k * (seg + gap)
                c = fill if k < lit else track
                if vertical:
                    y1 = y + bh - a
                    d.rectangle((x, int(y1 - seg), x + bw - 1, int(y1) - 1), fill=c)
                else:
                    d.rectangle((int(x + a), y, int(x + a + seg) - 1, y + bh - 1), fill=c)
        else:
            d.rounded_rectangle((x, y, x + bw - 1, y + bh - 1), radius=radius, fill=track)
            if frac > 0:
                if vertical:
                    fh = max(1, round(bh * frac))
                    box = (x, y + bh - fh, x + bw - 1, y + bh - 1)
                else:
                    fw = max(1, round(bw * frac))
                    box = (x, y, x + fw - 1, y + bh - 1)
                r = min(radius, (box[2] - box[0]) // 2, (box[3] - box[1]) // 2)
                d.rounded_rectangle(box, radius=max(0, r), fill=fill)
        if w.get("outline"):
            d.rounded_rectangle((x - 1, y - 1, x + bw, y + bh), radius=radius + 1 if radius else 0,
                                outline=color(w["outline"]), width=1)
        label = w.get("label", name) if w.get("show_label", True) else ""
        value = fmt(val) if w.get("show_value", True) else ""
        if label or value:
            self._label_line(d, w, label, value)

    def _text(self, d, w):
        txt = text_for(w.get("source", "custom"), self.values, w.get("text", ""))
        if not txt:
            return
        f = font(w.get("font", "pixel"), w.get("size", 28))
        align = w.get("align", "left")
        x = {"left": w["x"], "center": w["x"] + w["w"] // 2, "right": w["x"] + w["w"]}.get(align, w["x"])
        anchor = {"left": "lm", "center": "mm", "right": "rm"}.get(align, "lm")
        self._say(d, (x, w["y"] + w["h"] // 2), txt, f, color(w.get("color", "#ffffff")), anchor, w)
