# Porthole

**Your PC's window to the sea.** A replacement app for the cheap 3.5" USB "PC monitor" screens
(sold as *Turing Smart Screen* / *UsbMonitor*, USB `1A86:5722`, 320×480), with a drag-and-drop
**skin maker**: drop in your own pictures and animated GIFs, place CPU / GPU / RAM / VRAM bars where
you want them, pick their colours, and send it to the screen.

- Skin maker online: **https://bootybay.quest/apps/porthole/**
- Skin maker on your PC while the app runs: **http://127.0.0.1:18850/**

![Default skin](preview/custom.png)

## Get it running (Windows 10/11)

1. Install [Python 3.10+](https://www.python.org/downloads/) (tick *Add python.exe to PATH*).
2. Download `Porthole.zip` from [Releases](https://github.com/Succuby/porthole/releases/latest) and unzip it.
3. Close the screen's own app (UsbMonitor). Only one program can use the screen (COM port) at a time.
4. Double-click `launcher.exe`. It installs the Python packages (`requirements.txt`), starts the
   screen, and keeps it running (it restarts the app if it stops or freezes). Tick *Start with Windows*
   if you want it at login.
5. Press **Customizer...** in the launcher (or open the skin maker on the website), make a skin and press
   **Send to my screen**.

Without the launcher: `pip install -r requirements.txt` then `pythonw app.py` (`start.bat` / `stop.bat`).
Always stop it with `stop.bat` or the launcher, not Task Manager: a kill in the middle of a picture
leaves the screen scrambled until the next start.

## The skin maker

- **Background**: any picture or GIF, fill / fit / stretch, or a plain colour.
- **Stickers**: small pictures or GIFs you can move and resize anywhere.
- **Bars**: CPU, GPU, RAM, VRAM or GPU temperature; across or upwards; solid, rounded or segmented;
  your own bar / empty / outline colours, or traffic-light colours (green → amber → red); label and value
  text with font, size and colour.
- **Text**: clock (24 h, with seconds, 12 h), day, date, any stat (GHz, RAM used, download / upload
  speed) or your own words.
- Drag to move, pull the corner to resize, arrow keys nudge, Delete removes, Ctrl+D duplicates.
- **Send to my screen** puts it on the screen straight away. **Download skin** saves one `.json` file
  with the pictures inside, which you can share or load later (launcher → *Custom skin file...*).

The screen only takes about 100 KB/s, so the app sends only the parts of the picture that changed. A GIF
that fills the whole screen therefore plays at roughly one frame every 3 seconds; small GIF stickers
play smoothly.

The skin format is described in [customizer/skin-format.md](customizer/skin-format.md).

## Other scenes

The launcher's *Show* list also has:

- **My picture**: one picture or GIF with a clock + stats strip.
- **Gaming theme**: a logo (your picture) with fantasy-style bars. *Auto* switches to it while World of
  Warcraft runs.
- **Ultron**: an animated circuit-board face that follows the state of the *Ultron* desktop assistant
  (reads `http://127.0.0.1:18800/state`). Without Ultron it just shows *offline*.

## Files

| | |
|---|---|
| `app.py` | the screen app (scenes, change-only updates, reconnects) |
| `custom_scene.py` | draws a skin |
| `skin_server.py` | local server for the skin maker (127.0.0.1 only) |
| `customizer/` | the skin maker web page |
| `skins/default.json` | the skin shown before you make your own |
| `lcd.py` | the screen's serial protocol |
| `sensors.py` | CPU / RAM / network (psutil) and NVIDIA GPU (NVML) stats |
| `launcher/` | `launcher.exe` source (C#, build with `launcher\build.bat`, no SDK needed) |
| `config.json` | made on first run: brightness, orientation, fps, `max_kbps`, scene, skin |

`python app.py --preview` writes PNGs of every scene to `preview\`. `python diag.py bars` sends one test image.

## Things learned about this screen

- It takes ~165 KB/s at most (a full picture is ~1.8 s), so the app sends only changed 16×16 tiles, capped at 100 KB/s.
- If an app is killed mid-picture, the screen keeps waiting for the rest and reads later commands as pixels,
  which scrambles everything. On start the app sends filler, then a run of RESET bytes (works whatever the
  6-byte alignment), and checks that the screen dropped off USB. If the firmware is fully stuck, unplug and
  replug the USB cable.
- The screen never answers HELLO.
- On some PCs `psutil.virtual_memory()` takes ~700 ms and `process_iter` is slow, so RAM and process checks
  use Windows calls in background threads.

## License

MIT. The VT323 font (`assets/VT323-Regular.ttf`) is under the SIL Open Font License (`assets/VT323-OFL.txt`).
