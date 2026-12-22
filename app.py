"""Porthole: custom skins + PC stats on the 3.5" USB display (portrait 320x480).

Scenes: custom (a skin made in the customizer, the default), picture (one image
or GIF with a clock strip), gaming (logo + fantasy-style bars), ultron (the
circuit-board face that follows the Ultron assistant, if you run it), auto
(ultron, gaming when a game mode is on or WoW runs).

The customizer is at http://127.0.0.1:18850/ while the app runs.

  python app.py                run on the screen (start.bat runs it hidden)
  python app.py --demo         cycle Ultron's states on the screen
  python app.py --demo gaming  show the gaming scene
  python app.py --preview      write PNGs to preview/ instead of the screen

The screen only takes ~165 KB/s, so the app compares each frame with what is
on the screen in 16x16 tiles and sends only the tiles that changed. If the
screen is unplugged or stops answering, it waits and reconnects.
"""
import argparse
import ctypes
import json
import logging
import logging.handlers
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from lcd import Lcd, LcdError
from sensors import Stats, UltronState
from board_face import UltronFace, STATE_COLORS, W as FACE_W, H as FACE_H
from horde_scene import HordeScene
from picture_scene import PictureScene
from custom_scene import CustomScene
import skin_server

HERE = Path(__file__).resolve().parent
log = logging.getLogger("app")

DEFAULT_CONFIG = {
    "port": "auto",
    "orientation": "portrait",
    "brightness": 60,
    "ultron_bus": r"D:\Ultron\ui\visualizer\bus",
    "ultron_state_url": "http://127.0.0.1:18800/state",
    "gaming_when_wow_runs": True,
    "fps_idle": 8,
    "fps_active": 15,
    "max_kbps": 100,
    # what the screen shows: custom | picture | gaming | ultron | auto (Ultron, gaming theme when gaming)
    "scene": "custom",
    "skin": "skins/default.json",  # skin for the "custom" scene (made in the customizer)
    "customizer_port": 18850,      # http://127.0.0.1:<port>/ opens the customizer
    "gaming_picture": "",          # your image for the gaming scene ("" = assets/horde.png if present)
    "gaming_title": "GAME ON",
    "picture": "",                 # image (or GIF) for the "picture" scene
    "picture_fit": "fill",         # fill | fit | stretch
    "picture_stats": True,         # clock + CPU/GPU strip on the picture
}

SW, SH = 320, 480
BG = (6, 6, 10)
FG = (222, 226, 234)
DIM = (110, 116, 128)
RED = (255, 50, 40)
GREEN = (61, 220, 132)
TILE = 16


def font(size, bold=False):
    for n in ("bahnschrift.ttf", "segoeui.ttf", "arial.ttf"):
        try:
            f = ImageFont.truetype(n, size)
            if bold and n == "bahnschrift.ttf":
                try:
                    f.set_variation_by_name("Bold")
                except Exception:
                    pass
            return f
        except Exception:
            continue
    return ImageFont.load_default()


def vt(size):
    try:
        return ImageFont.truetype(str(HERE / "assets" / "VT323-Regular.ttf"), size)
    except Exception:
        return font(size - 6)


F_CLOCK = vt(48)
F_BIG = vt(32)
F_MED = vt(20)
F_SMALL = vt(17)
F_LABEL = vt(26)

# board palette (matches Ultron's visualizer)
MINT = (143, 232, 184)
CYAN = (53, 224, 255)
AMBER = (231, 195, 104)
HOT = (255, 77, 94)
LABEL_C = (61, 220, 132)
SUB_C = (70, 150, 120)
SEG_OFF = (14, 32, 22)


def human_rate(b):
    if b is None:
        return "--"
    for unit in ("B/s", "KB/s", "MB/s"):
        if b < 1024:
            return f"{b:.0f} {unit}"
        b /= 1024
    return f"{b:.1f} GB/s"


def bar_color(p):
    if p is None:
        return DIM
    if p < 60:
        return (61, 220, 132)
    if p < 85:
        return (231, 195, 104)
    return (255, 77, 94)


class UltronScene:
    """Top: Ultron head + state label. Bottom: clock and four stat tiles."""

    LABEL_Y = FACE_H          # 272
    STATS_Y = FACE_H + 30     # 302

    def __init__(self, stats):
        self.stats = stats
        self.face = UltronFace()
        self.frame = Image.new("RGB", (SW, SH), BG)

    def draw_face(self, state, t, wave):
        self.frame.paste(self.face.render(state, t, wave), (0, 0))
        d = ImageDraw.Draw(self.frame)
        y = self.LABEL_Y
        d.rectangle((0, y, SW - 1, y + 29), fill=BG)
        col = STATE_COLORS.get(state, GREEN)
        d.ellipse((14, y + 8, 24, y + 18), fill=col)
        d.text((32, y + 1), state.upper(), font=F_LABEL, fill=col)
        d.text((SW - 14, y + 6), "ULTRON//CORE", font=F_MED, fill=SUB_C, anchor="ra")
        # small level meter next to the state while listening / speaking
        if state in ("listening", "speaking"):
            x = 32 + d.textlength(state.upper(), font=F_LABEL) + 12
            for i in range(5):
                h = 3 + int(9 * abs(np.sin(t * (7 + i * 1.7) + i)))
                d.rectangle((x + i * 6, y + 20 - h, x + i * 6 + 3, y + 20), fill=col)
        d.line([(14, y + 27), (SW - 14, y + 27)], fill=col if state != "offline" else (40, 40, 48), width=2)

    def draw_stats(self):
        v = self.stats.values
        f = self.frame
        d = ImageDraw.Draw(f)
        y0 = self.STATS_Y
        d.rectangle((0, y0, SW - 1, SH - 1), fill=BG)
        now = datetime.now()
        d.text((14, y0 - 6), now.strftime("%H:%M"), font=F_CLOCK, fill=MINT)
        d.text((SW - 14, y0 + 2), now.strftime("%A").upper(), font=F_MED, fill=LABEL_C, anchor="ra")
        d.text((SW - 14, y0 + 20), now.strftime("%d.%m.%Y"), font=F_MED, fill=SUB_C, anchor="ra")

        gt = v.get("gpu_temp")
        ghz = v.get("cpu_ghz")
        tiles = [
            ("CPU", v.get("cpu"), f"{ghz:.1f}GHZ" if ghz else ""),
            ("GPU", v.get("gpu"), f"{gt}°C" if gt is not None else ""),
            ("RAM", v.get("ram"), f"{v['ram_used']:.1f}/{v['ram_total']:.0f}G" if v.get("ram") is not None else ""),
            ("VRAM", v.get("vram"), f"{v['vram_used']:.1f}/{v['vram_total']:.0f}G" if v.get("vram") is not None else ""),
        ]
        for i, (label, pct, extra) in enumerate(tiles):
            tx = 14 + (i % 2) * 152
            ty = y0 + 44 + (i // 2) * 54
            d.text((tx, ty), "> " + label, font=F_SMALL, fill=LABEL_C)
            d.text((tx + 140, ty), extra, font=F_SMALL, fill=CYAN, anchor="ra")
            d.text((tx, ty + 12), "--" if pct is None else f"{pct:.0f}%", font=F_BIG, fill=MINT)
            # segmented bar
            segs, sw = 20, 7
            lit = 0 if pct is None else round(segs * min(pct, 100) / 100)
            col = bar_color(pct)
            for k in range(segs):
                x = tx + k * sw
                d.rectangle((x, ty + 42, x + sw - 2, ty + 46), fill=col if k < lit else SEG_OFF)
        # network
        ny = SH - 22
        d.line([(14, ny - 6), (SW - 14, ny - 6)], fill=(20, 48, 34))
        for k, (val, col, down) in enumerate(((v.get("down"), CYAN, True), (v.get("up"), AMBER, False))):
            x = 14 + k * 152
            tri = [(x, ny + 6), (x + 10, ny + 6), (x + 5, ny + 14)] if down else                   [(x, ny + 14), (x + 10, ny + 14), (x + 5, ny + 6)]
            d.polygon(tri, fill=col)
            d.text((x + 16, ny), ("DL " if down else "UL ") + human_rate(val).upper(), font=F_MED, fill=MINT)


class Sink:
    """Sends only the 16x16 tiles that changed since the last frame shown."""

    def __init__(self, lcd, threshold=6):
        self.lcd = lcd
        self.shown = None
        self.threshold = threshold

    def reset(self):
        self.shown = None

    def push(self, frame):
        new = np.asarray(frame, dtype=np.int16)
        if self.shown is None:
            self.lcd.draw(frame, 0, 0)
            self.shown = new.copy()
            return
        diff = np.abs(new - self.shown).max(axis=2) > self.threshold
        h, w = diff.shape
        tiles = diff.reshape(h // TILE, TILE, w // TILE, TILE).any(axis=(1, 3))
        if not tiles.any():
            return
        # merge horizontal runs of changed tiles, then stack equal runs vertically
        rects = []
        open_runs = {}
        for ty in range(tiles.shape[0]):
            row = tiles[ty]
            runs = []
            tx = 0
            while tx < len(row):
                if row[tx]:
                    s = tx
                    while tx < len(row) and row[tx]:
                        tx += 1
                    runs.append((s, tx))
                else:
                    tx += 1
            nxt = {}
            for r in runs:
                if r in open_runs:
                    nxt[r] = open_runs.pop(r)
                else:
                    nxt[r] = ty
            for r, sy in open_runs.items():
                rects.append((r[0], sy, r[1], ty))
            open_runs = nxt
        for r, sy in open_runs.items():
            rects.append((r[0], sy, r[1], tiles.shape[0]))
        for x0, y0, x1, y1 in rects:
            box = (x0 * TILE, y0 * TILE, x1 * TILE, y1 * TILE)
            self.lcd.draw(frame.crop(box), box[0], box[1])
            self.shown[box[1]:box[3], box[0]:box[2]] = new[box[1]:box[3], box[0]:box[2]]


def single_instance():
    if sys.platform != "win32":
        return True
    ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\UltronScreenApp")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def load_config():
    path = HERE / "config.json"
    cfg = dict(DEFAULT_CONFIG)
    if path.exists():
        try:
            cfg.update(json.loads(path.read_text(encoding="utf-8")))
        except Exception as e:
            log.error("config.json unreadable, using defaults: %s", e)
    path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return cfg


def setup_logging():
    (HERE / "logs").mkdir(exist_ok=True)
    h = logging.handlers.RotatingFileHandler(HERE / "logs" / "ultron-screen.log",
                                             maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(h)
    if sys.stderr:
        root.addHandler(logging.StreamHandler())


def resolve(p):
    """Picture paths may be relative to the app folder."""
    if not p:
        return None
    q = Path(p)
    return q if q.is_absolute() else HERE / q


def make_scenes(cfg):
    hscene = HordeScene(resolve(cfg.get("gaming_picture")), cfg.get("gaming_title", "GAME ON"))
    pscene = None
    if cfg.get("scene") == "picture" and cfg.get("picture"):
        pscene = PictureScene(resolve(cfg.get("picture")),
                              cfg.get("picture_fit", "fill"), cfg.get("picture_stats", True))
    elif cfg.get("scene") == "custom":
        pscene = CustomScene(resolve(cfg.get("skin")) or HERE / "skins" / "default.json")
    return hscene, pscene


def apply_skin(path):
    """Called by the customizer server: show this skin (config reload picks it up)."""
    cfg_path = HERE / "config.json"
    try:
        c = json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        c = dict(DEFAULT_CONFIG)
    try:
        c["skin"] = Path(path).resolve().relative_to(HERE).as_posix()
    except ValueError:
        c["skin"] = str(path)
    c["scene"] = "custom"
    tmp = cfg_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(c, indent=2), encoding="utf-8")
    os.replace(tmp, cfg_path)
    os.utime(cfg_path, None)  # same skin path as before: still force a reload


STATUS = HERE / "logs" / "status.json"


def write_status(**kw):
    """Heartbeat for the launcher's watchdog (written atomically)."""
    kw.update(pid=os.getpid(), t=time.time())
    tmp = STATUS.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(kw), encoding="utf-8")
        os.replace(tmp, STATUS)
    except OSError:
        pass


def run(args):
    cfg = load_config()
    cfg_path = HERE / "config.json"
    cfg_mtime = cfg_path.stat().st_mtime
    stats = Stats()
    ultron = UltronState(cfg["ultron_bus"], cfg["ultron_state_url"], demo=args.demo,
                         wow_detect=cfg["gaming_when_wow_runs"])
    uscene = UltronScene(stats)
    hscene, pscene = make_scenes(cfg)
    t0 = time.time()

    if args.preview:
        out = HERE / "preview"
        out.mkdir(exist_ok=True)
        stats.update()
        time.sleep(1)
        stats.update()
        for st in ("offline", "idle", "listening", "thinking", "speaking"):
            for i in range(4):
                uscene.draw_face(st, 1.3 + i * 0.37, [])
            uscene.draw_stats()
            uscene.frame.save(out / f"{st}.png")
        for i in range(10):
            hscene.draw_logo(1 + i * 0.15)
        hscene.draw_stats(stats.values)
        hscene.frame.save(out / "gaming.png")
        cs = CustomScene(resolve(cfg.get("skin")) or HERE / "skins" / "default.json")
        cs.draw_stats(stats.values)
        cs.draw_picture(1.0)
        cs.frame.save(out / "custom.png")
        log.info("previews written to %s", out)
        return

    stats.start()
    skin_server.start(int(cfg.get("customizer_port", 18850)), lambda: stats.values, apply_skin)
    lcd = Lcd(cfg["port"], cfg["orientation"], cfg["max_kbps"])
    sink = Sink(lcd)
    last_stats = 0.0
    frames, fps_t, sent0 = 0, time.time(), 0
    connected = False
    retry = 2.0
    scene_gaming = None
    state = "offline"
    prof = [0.0, 0.0, 0.0]

    stop_flag = HERE / "stop.flag"
    stop_flag.unlink(missing_ok=True)
    last_beat = last_shot = last_cfg_check = 0.0
    fps_now = 0.0
    scene_name = "-"

    while True:
        now = time.time()
        if now - last_beat >= 2:
            write_status(phase="running" if connected else "connecting", connected=connected,
                         scene=scene_name, fps=round(fps_now, 1), port=lcd.port)
            last_beat = now
        # the launcher edits config.json: pick up picture/scene/brightness changes live
        if now - last_cfg_check >= 1.5:
            last_cfg_check = now
            try:
                m = cfg_path.stat().st_mtime
                if m != cfg_mtime:
                    cfg_mtime = m
                    time.sleep(0.2)  # let the writer finish
                    new = dict(DEFAULT_CONFIG)
                    new.update(json.loads(cfg_path.read_text(encoding="utf-8")))
                    old, cfg = cfg, new
                    hscene, pscene = make_scenes(cfg)
                    scene_gaming = None  # force a redraw of the stats
                    if connected and new["brightness"] != old["brightness"]:
                        lcd.set_brightness(new["brightness"])
                    log.info("config reloaded (scene=%s)", cfg["scene"])
            except (ValueError, OSError, LcdError) as e:
                log.warning("config reload failed: %s", e)
        # clean exit between images (a kill mid-image confuses the screen)
        if STOP or stop_flag.exists():
            stop_flag.unlink(missing_ok=True)
            log.info("stopping cleanly")
            lcd.close()
            write_status(phase="stopped", connected=False, scene=scene_name, fps=0, port=None)
            return
        if not connected:
            write_status(phase="connecting", connected=False, scene=scene_name, fps=0, port=None)
            last_beat = time.time()
            try:
                lcd.open()
                lcd.set_brightness(cfg["brightness"])
                sink.reset()
                last_stats = 0.0
                connected, retry = True, 2.0
            except LcdError as e:
                log.warning("%s; retrying in %.0fs", e, retry)
                time.sleep(retry)
                retry = min(retry * 1.5, 20)
                continue

        tick = time.time()
        try:
            t_a = time.perf_counter()
            state = ultron.update()
            t_u = time.perf_counter() - t_a
            mode = cfg.get("scene", "auto")
            want = {"ultron": False, "gaming": True, "picture": "picture",
                    "custom": "picture"}.get(mode, ultron.gaming)
            if want == "picture" and pscene is None:
                want = ultron.gaming
            if want != scene_gaming:
                scene_gaming = want
                last_stats = 0.0
                scene_name = {True: "gaming", False: "ultron",
                              "picture": mode if mode in ("picture", "custom") else "picture"}[want]
                log.info("scene: %s", scene_name)
            if tick - last_stats >= 1.0:
                if scene_gaming == "picture":
                    pscene.draw_stats(stats.values)
                elif scene_gaming:
                    hscene.draw_stats(stats.values)
                else:
                    uscene.draw_stats()
                last_stats = tick
            if scene_gaming == "picture":
                pscene.draw_picture(tick - t0)
                frame = pscene.frame
            elif scene_gaming:
                hscene.draw_logo(tick - t0)
                frame = hscene.frame
            else:
                uscene.draw_face(state, tick - t0, ultron.wave)
                frame = uscene.frame
        except Exception:
            log.exception("render error (skipping frame)")
            time.sleep(0.5)
            continue

        t_r = time.perf_counter() - t_a
        try:
            sink.push(frame)
            t_p = time.perf_counter() - t_a - t_r
            prof[0] += t_u; prof[1] += t_r; prof[2] += t_p
        except LcdError as e:
            log.warning("screen lost: %s", e)
            lcd.close()
            connected = False
            time.sleep(1)
            continue

        frames += 1
        if tick - last_shot >= 5:
            # what the screen shows, for the launcher's preview
            try:
                frame.save(HERE / "logs" / "current.tmp.png")
                os.replace(HERE / "logs" / "current.tmp.png", HERE / "logs" / "current.png")
            except OSError:
                pass
            last_shot = tick
        if tick - fps_t >= (15 if args.demo else 60):
            log.info("%.1f fps, %.0f KB/s, ultron=%s, gaming=%s (ms/frame: state %.0f, render %.0f, send %.0f)",
                     frames / (tick - fps_t), (lcd.bytes_sent - sent0) / 1024 / (tick - fps_t),
                     state, scene_gaming, *(1000 * x / max(frames, 1) for x in prof))
            fps_now = frames / (tick - fps_t)
            frames, fps_t, sent0 = 0, tick, lcd.bytes_sent
            prof = [0.0, 0.0, 0.0]

        fps = cfg["fps_idle"] if (state in ("idle", "offline") or scene_gaming) else cfg["fps_active"]
        time.sleep(max(0.0, 1.0 / fps - (time.time() - tick)))


STOP = False


def _request_stop(*_):
    global STOP
    STOP = True


def main():
    import signal
    signal.signal(signal.SIGINT, _request_stop)
    signal.signal(signal.SIGBREAK, _request_stop)
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", nargs="?", const="states", choices=["states", "gaming"],
                    help="cycle Ultron's states, or show the gaming scene")
    ap.add_argument("--preview", action="store_true", help="write PNG previews, no screen")
    args = ap.parse_args()
    setup_logging()
    if not args.preview and not single_instance():
        log.error("already running")
        return
    log.info("Porthole starting")
    try:
        run(args)
    except KeyboardInterrupt:
        pass
    except Exception:
        log.exception("fatal")
        raise


if __name__ == "__main__":
    main()
