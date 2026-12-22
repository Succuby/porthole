"""PC stats and Ultron state. Every reader fails soft: a missing sensor shows
'--' on screen instead of crashing the app."""
import json
import threading
import urllib.request
import time
import logging
from collections import deque
from pathlib import Path

import psutil

log = logging.getLogger("sensors")

try:
    import pynvml
    pynvml.nvmlInit()
    _GPU = pynvml.nvmlDeviceGetHandleByIndex(0)
    _GPU_NAME = pynvml.nvmlDeviceGetName(_GPU)
    if isinstance(_GPU_NAME, bytes):
        _GPU_NAME = _GPU_NAME.decode()
except Exception as e:  # no NVIDIA GPU / driver
    log.warning("GPU stats off: %s", e)
    _GPU = None
    _GPU_NAME = ""


def memory_status():
    """(total, available) bytes via GlobalMemoryStatusEx: instant, where
    psutil.virtual_memory takes ~700 ms on this PC."""
    import ctypes
    from ctypes import wintypes

    class MS(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

    m = MS()
    m.dwLength = ctypes.sizeof(MS)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        raise OSError("GlobalMemoryStatusEx failed")
    return m.ullTotalPhys, m.ullAvailPhys


def process_names():
    """Lower-case exe names of all running processes, via one Toolhelp
    snapshot (fast; psutil.process_iter is slow and starved the draw loop)."""
    import ctypes
    from ctypes import wintypes

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]

    k32 = ctypes.windll.kernel32
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    names = set()
    try:
        e = PE()
        e.dwSize = ctypes.sizeof(PE)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            names.add(e.szExeFile.lower())
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return names


class Stats:
    def __init__(self, history=60):
        self.cpu_hist = deque([0.0] * history, maxlen=history)
        self.gpu_hist = deque([0.0] * history, maxlen=history)
        self._net = psutil.net_io_counters()
        self._net_t = time.time()
        psutil.cpu_percent(None)
        self.values = {}
        self.gpu_name = _GPU_NAME.replace("NVIDIA GeForce ", "")
        self.version = 0

    def start(self, interval=1.0):
        """Collect in a background thread; the draw loop just reads .values."""
        def loop():
            while True:
                t = time.time()
                try:
                    self.update()
                    self.version += 1
                except Exception:
                    log.exception("stats update failed")
                time.sleep(max(0.1, interval - (time.time() - t)))
        threading.Thread(target=loop, daemon=True).start()

    def update(self):
        v = {}
        try:
            v["cpu"] = psutil.cpu_percent(None)
            f = psutil.cpu_freq()
            v["cpu_ghz"] = f.current / 1000 if f else None
        except Exception:
            v["cpu"] = None
        try:
            total, avail = memory_status()
            v["ram"] = 100.0 * (total - avail) / total
            v["ram_used"] = (total - avail) / 2**30
            v["ram_total"] = total / 2**30
        except Exception:
            v["ram"] = None
        try:
            n = psutil.net_io_counters()
            now = time.time()
            dt = max(0.1, now - self._net_t)
            v["down"] = (n.bytes_recv - self._net.bytes_recv) / dt
            v["up"] = (n.bytes_sent - self._net.bytes_sent) / dt
            self._net, self._net_t = n, now
        except Exception:
            v["down"] = v["up"] = None
        v["gpu"] = v["gpu_temp"] = v["vram"] = None
        if _GPU is not None:
            try:
                v["gpu"] = float(pynvml.nvmlDeviceGetUtilizationRates(_GPU).gpu)
                v["gpu_temp"] = pynvml.nvmlDeviceGetTemperature(_GPU, pynvml.NVML_TEMPERATURE_GPU)
                mem = pynvml.nvmlDeviceGetMemoryInfo(_GPU)
                v["vram"] = 100.0 * mem.used / mem.total
                v["vram_used"] = mem.used / 2**30
                v["vram_total"] = mem.total / 2**30
            except Exception as e:
                log.debug("gpu read failed: %s", e)
        self.cpu_hist.append(v["cpu"] or 0.0)
        self.gpu_hist.append(v["gpu"] or 0.0)
        self.values = v
        return v


class UltronState:
    """Ultron's live state. Source 1: Ultron's core bus (GET /state on
    127.0.0.1:18800 gives mode full|gaming and voice state), polled in a
    background thread so a slow answer never stalls the screen. Source 2: the
    visualizer bus files (.voice_state / .voice_waveform)."""

    STATES = ("offline", "idle", "listening", "thinking", "speaking")
    WOW_EXES = {"wow.exe", "wowclassic.exe", "wow-64.exe", "wowt.exe", "wowb.exe"}

    def __init__(self, bus_dir, state_url, demo=None, wow_detect=True):
        self.bus = Path(bus_dir)
        self.url = state_url
        self.demo = demo
        self.wow_detect = wow_detect
        self.state = "offline"
        self.gaming = False
        self.wave = []
        self._core = None          # last /state answer, or None if Ultron is down
        self._wow = False
        threading.Thread(target=self._poll, daemon=True).start()

    def _poll(self):
        last_wow = 0.0
        while True:
            try:
                with urllib.request.urlopen(self.url, timeout=1.5) as r:
                    self._core = json.loads(r.read().decode("utf-8"))
            except Exception:
                self._core = None
            if self.wow_detect and time.time() - last_wow > 5:
                last_wow = time.time()
                try:
                    self._wow = bool(self.WOW_EXES & process_names())
                except Exception as e:
                    log.debug("process scan failed: %s", e)
            time.sleep(0.5)

    def update(self):
        if self.demo:
            seq = ["idle", "listening", "thinking", "speaking"]
            if self.demo == "gaming":
                self.gaming, self.state = True, "idle"
            else:
                self.gaming = False
                self.state = seq[int(time.time() / 6) % len(seq)]
            self.wave = []
            return self.state
        core = self._core
        self.gaming = bool(core and core.get("mode") == "gaming") or self._wow
        if core is None:
            s = "offline"
        else:
            try:
                s = (self.bus / ".voice_state").read_text(encoding="utf-8").strip().lower()
            except Exception:
                s = str(core.get("voice") or "idle").lower()
            if s not in self.STATES:
                s = "idle"
        self.wave = []
        if s == "speaking":
            try:
                d = json.loads((self.bus / ".voice_waveform").read_text(encoding="utf-8"))
                if time.time() - float(d.get("ts", 0)) < 1.5:
                    self.wave = [abs(float(x)) for x in d.get("samples", [])][:64]
            except Exception:
                pass
        self.state = s
        return s
