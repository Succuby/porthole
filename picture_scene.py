"""'My picture' scene: any image you choose fills the screen (portrait 320x480),
with a slim clock + CPU/GPU strip at the bottom. The picture itself never
changes, so almost nothing is sent to the screen after the first frame.
Animated GIFs play (at the app's frame rate)."""
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageSequence

W, H = 320, 480
STRIP_H = 44


def _font(names, size):
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except Exception:
            pass
    return ImageFont.load_default()


F_CLOCK = _font(["bahnschrift.ttf", "segoeui.ttf", "arial.ttf"], 26)
F_SMALL = _font(["bahnschrift.ttf", "segoeui.ttf", "arial.ttf"], 15)


def fit_image(img, fit="fill", size=(W, H), bg=(0, 0, 0)):
    """fill = cover the whole area (crops edges); fit = whole picture visible
    (black bars); stretch = squash to size."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    if fit == "stretch":
        return img.resize(size, Image.LANCZOS)
    if fit == "fit":
        img = ImageOps.contain(img, size, Image.LANCZOS)
        out = Image.new("RGB", size, bg)
        out.paste(img, ((size[0] - img.width) // 2, (size[1] - img.height) // 2))
        return out
    return ImageOps.fit(img, size, Image.LANCZOS)


def load_frames(path, fit, size=(W, H)):
    """Return (frames, durations_s). A missing/broken file gives a notice image."""
    try:
        src = Image.open(path)
        frames, durs = [], []
        for fr in ImageSequence.Iterator(src):
            frames.append(fit_image(fr.copy(), fit, size))
            durs.append(max(0.05, fr.info.get("duration", 100) / 1000))
            if len(frames) >= 120:  # cap memory for long GIFs
                break
        return frames, durs
    except Exception as e:
        img = Image.new("RGB", size, (20, 0, 0))
        d = ImageDraw.Draw(img)
        d.text((10, size[1] // 2 - 20), "Picture not found:", font=F_SMALL, fill=(255, 120, 120))
        d.text((10, size[1] // 2), str(Path(str(path)).name)[:34], font=F_SMALL, fill=(255, 255, 255))
        d.text((10, size[1] // 2 + 20), type(e).__name__, font=F_SMALL, fill=(160, 160, 160))
        return [img], [1.0]


class PictureScene:
    def __init__(self, path, fit="fill", show_stats=True):
        self.show_stats = show_stats
        self.frames, self.durs = load_frames(path, fit)
        self.total = sum(self.durs)
        self.frame = self.frames[0].copy()
        self._strip = None

    def draw_picture(self, t):
        if len(self.frames) == 1:
            img = self.frames[0]
        else:
            x = t % self.total
            i = 0
            while x > self.durs[i] and i < len(self.frames) - 1:
                x -= self.durs[i]
                i += 1
            img = self.frames[i]
        self.frame.paste(img, (0, 0))
        if self.show_stats and self._strip is not None:
            self._paste_strip()

    def _paste_strip(self):
        y = H - STRIP_H
        under = self.frame.crop((0, y, W, H))
        dark = Image.new("RGB", under.size, (0, 0, 0))
        self.frame.paste(Image.blend(under, dark, 0.62), (0, y))
        self.frame.paste(self._strip[0], (0, y), self._strip[1])

    def draw_stats(self, v):
        if not self.show_stats:
            return
        txt = Image.new("RGB", (W, STRIP_H), (0, 0, 0))
        mask = Image.new("L", (W, STRIP_H), 0)
        for im, fill in ((txt, None), (mask, 255)):
            d = ImageDraw.Draw(im)
            c = (lambda col: fill if fill is not None else col)
            d.text((12, STRIP_H // 2), datetime.now().strftime("%H:%M"), font=F_CLOCK,
                   fill=c((255, 255, 255)), anchor="lm")
            parts = []
            for key, label in (("cpu", "CPU"), ("gpu", "GPU"), ("ram", "RAM")):
                p = v.get(key)
                parts.append(f"{label} {'--' if p is None else f'{p:.0f}%'}")
            d.text((W - 12, STRIP_H // 2), "   ".join(parts), font=F_SMALL,
                   fill=c((220, 220, 220)), anchor="rm")
        self._strip = (txt, mask)  # painted by draw_picture
