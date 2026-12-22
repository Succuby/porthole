"""Screen diagnostics: draw one still frame and exit (no animation).

  python diag.py gaming     the Horde scene, once
  python diag.py board      the Ultron board scene, once
  python diag.py bars       colour bars test pattern
"""
import sys
import time

from PIL import Image, ImageDraw

import lcd as L
from horde_scene import HordeScene
from sensors import Stats

what = sys.argv[1] if len(sys.argv) > 1 else "bars"
d = L.Lcd(orientation="portrait", max_kbps=100)
d.open()
stats = Stats()
stats.update()
time.sleep(0.5)
stats.update()
if what == "gaming":
    sc = HordeScene()
    sc.draw_logo(1.0)
    sc.draw_stats(stats.values)
    img = sc.frame
elif what == "board":
    from app import UltronScene
    sc = UltronScene(stats)
    sc.draw_face("idle", 1.0, [])
    sc.draw_stats()
    img = sc.frame
else:
    img = Image.new("RGB", (320, 480))
    dr = ImageDraw.Draw(img)
    cols = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (0, 255, 255), (255, 0, 255), (255, 255, 255), (60, 60, 60)]
    for i, c in enumerate(cols):
        dr.rectangle((0, i * 60, 319, i * 60 + 59), fill=c)
        dr.text((10, i * 60 + 20), f"BAR {i + 1}", fill=(0, 0, 0))
t = time.time()
d.draw(img)
d.ser.flush()
print(f"sent {what} in {time.time() - t:.1f}s")
d.close()
