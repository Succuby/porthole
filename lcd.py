"""Driver for the 3.5" USB serial screen (Turing / UsbMonitor "revision A",
USB 1A86:5722, serial USB35INCHIPS*).

Protocol: 6-byte commands, then raw RGB565 little-endian pixels for bitmaps.
Every write has a timeout, so a stuck or unplugged screen raises instead of
hanging the app forever (the main cause of the old app's freezes).
"""
import time
import logging

import numpy as np
import serial
from serial.tools import list_ports

log = logging.getLogger("lcd")

VID, PID = 0x1A86, 0x5722

CMD_RESET = 101
CMD_CLEAR = 102
CMD_SCREEN_OFF = 108
CMD_SCREEN_ON = 109
CMD_SET_BRIGHTNESS = 110
CMD_SET_ORIENTATION = 121
CMD_DISPLAY_BITMAP = 197
CMD_HELLO = 69

PORTRAIT, REVERSE_PORTRAIT, LANDSCAPE, REVERSE_LANDSCAPE = 0, 1, 2, 3
ORIENTATIONS = {"portrait": PORTRAIT, "reverse_portrait": REVERSE_PORTRAIT,
                "landscape": LANDSCAPE, "reverse_landscape": REVERSE_LANDSCAPE}

NATIVE_W, NATIVE_H = 320, 480


class LcdError(Exception):
    pass


def find_port():
    """Return the COM port of the screen, or None."""
    for p in list_ports.comports():
        if (p.vid, p.pid) == (VID, PID):
            return p.device
        if p.serial_number and p.serial_number.upper().startswith("USB35INCH"):
            return p.device
    return None


def to_rgb565le(img):
    a = np.asarray(img.convert("RGB"), dtype=np.uint16)
    v = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
    return v.astype("<u2").tobytes()


def _cmd(cmd, x, y, ex, ey):
    return bytes([
        (x >> 2) & 0xFF,
        (((x & 3) << 6) + (y >> 4)) & 0xFF,
        (((y & 15) << 4) + (ex >> 6)) & 0xFF,
        (((ex & 63) << 2) + (ey >> 8)) & 0xFF,
        ey & 0xFF,
        cmd,
    ])


class Lcd:
    def __init__(self, port="auto", orientation="landscape", max_kbps=100):
        self.port_cfg = port
        self.orientation = ORIENTATIONS[orientation]
        self.ser = None
        self.port = None
        self.bytes_sent = 0
        # The screen drops bytes (and scrambles the picture) if it is fed at
        # its full ~165 KB/s for long, so writes are paced below that.
        self.max_bps = max_kbps * 1024
        self._budget_t = time.perf_counter()

    @property
    def width(self):
        return NATIVE_H if self.orientation in (LANDSCAPE, REVERSE_LANDSCAPE) else NATIVE_W

    @property
    def height(self):
        return NATIVE_W if self.orientation in (LANDSCAPE, REVERSE_LANDSCAPE) else NATIVE_H

    # -- connection -------------------------------------------------------
    def _find(self):
        return find_port() if self.port_cfg == "auto" else self.port_cfg

    def reset(self):
        """Bring the screen back to a known state.

        If an app was killed mid-image, the screen is still waiting for the
        rest of that image and would swallow our commands as pixels (that is
        what scrambled the picture). So first send enough filler bytes to end
        any half-sent image (at most one full screen), then RESET. The screen
        drops off USB for ~2 s and comes back; if it doesn't, the reset failed.
        """
        port = self._find()
        if not port:
            raise LcdError("screen not found (USB 1A86:5722)")
        # A garbled command can make it wait for up to ~2 MB, so fill in
        # rounds of one screen each and try RESET after every round.
        filler = bytes(NATIVE_W * 8 * 2)
        restarted = False
        for attempt in range(8):
            try:
                s = serial.Serial(port, 115200, timeout=1, write_timeout=10, rtscts=True)
                if attempt:
                    for _ in range(NATIVE_H // 8 + 1):
                        s.write(filler)
                    s.write(bytes(6))
                    s.flush()
                    time.sleep(0.2)
                # a run of RESET bytes: whatever the screen's 6-byte command
                # alignment is, it reads at least one full RESET command
                s.write(bytes([CMD_RESET]) * 36)
                s.flush()
                s.close()
            except (serial.SerialException, OSError) as e:
                raise LcdError(f"cannot open {port}: {e} (is another app using the screen?)")
            t = time.time()
            while time.time() - t < 2.5 and find_port():
                time.sleep(0.1)
            if not find_port():
                restarted = True
                if attempt:
                    log.info("screen was out of sync; recovered after %d filler rounds", attempt)
                break
        if not restarted:
            raise LcdError("screen did not restart after reset")
        t = time.time()
        while time.time() - t < 15 and not find_port():
            time.sleep(0.3)
        time.sleep(1.5)

    def open(self, reset=True):
        self.close()
        if reset:
            self.reset()
        port = self._find()
        if not port:
            raise LcdError("screen not found (USB 1A86:5722)")
        try:
            self.ser = serial.Serial(port, 115200, timeout=1, write_timeout=3, rtscts=True)
        except serial.SerialException as e:
            raise LcdError(f"cannot open {port}: {e} (is the old UsbMonitor app still running?)")
        self.port = port
        self.ser.reset_input_buffer()
        # HELLO: some units answer with 6 bytes; harmless if they don't.
        self._write(_cmd(CMD_HELLO, 0, 0, 0, 0))
        self.ser.timeout = 0.3
        self.ser.read(6)
        self.ser.timeout = 1
        self.ser.reset_input_buffer()
        self.screen_on()
        self.set_orientation(self.orientation)
        log.info("screen open on %s (%dx%d)", port, self.width, self.height)

    def close(self):
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
        self.ser = None

    def _write(self, data):
        if not self.ser:
            raise LcdError("not connected")
        try:
            self.ser.write(data)
        except (serial.SerialException, serial.SerialTimeoutException, OSError) as e:
            raise LcdError(f"write failed: {e}")
        self.bytes_sent += len(data)

    # -- commands ---------------------------------------------------------
    def screen_on(self):
        self._write(_cmd(CMD_SCREEN_ON, 0, 0, 0, 0))

    def screen_off(self):
        self._write(_cmd(CMD_SCREEN_OFF, 0, 0, 0, 0))

    def set_brightness(self, percent):
        percent = max(0, min(100, int(percent)))
        self._write(_cmd(CMD_SET_BRIGHTNESS, 255 - int(percent * 255 / 100), 0, 0, 0))

    def set_orientation(self, orientation):
        self.orientation = orientation
        w, h = self.width, self.height
        buf = bytearray(16)
        buf[0:6] = _cmd(CMD_SET_ORIENTATION, 0, 0, 0, 0)
        buf[6] = orientation + 100
        buf[7], buf[8] = w >> 8, w & 0xFF
        buf[9], buf[10] = h >> 8, h & 0xFF
        self._write(bytes(buf))

    def draw(self, img, x=0, y=0):
        """Send a PIL image at (x, y)."""
        w, h = img.size
        if w <= 0 or h <= 0:
            return
        if x + w > self.width or y + h > self.height:
            raise ValueError("image outside screen")
        data = to_rgb565le(img)
        if self.max_bps:
            # pace between images (never pause in the middle of one)
            ahead = self._budget_t - time.perf_counter()
            if ahead > 0.002:
                time.sleep(ahead)
            self._budget_t = max(self._budget_t, time.perf_counter()) + (len(data) + 6) / self.max_bps
        self._write(_cmd(CMD_DISPLAY_BITMAP, x, y, x + w - 1, y + h - 1))
        step = self.width * 8
        for i in range(0, len(data), step):
            self._write(data[i:i + step])
