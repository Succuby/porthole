"""Small local web server so the customizer can talk to the screen app.

  http://127.0.0.1:18850/            the customizer (customizer/index.html)
  GET  /api/status                   {"app": "porthole", ...}
  GET  /api/stats                    live PC stats (for the customizer preview)
  GET  /api/skin                     the skin on the screen now
  POST /api/skin                     put a new skin on the screen

It listens on 127.0.0.1 only. Browsers may call it from the customizer page on
bootybay.quest or from this server itself; other web pages are refused.
"""
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

log = logging.getLogger("skin_server")
HERE = Path(__file__).resolve().parent
WEB = HERE / "customizer"
USER = HERE / "assets" / "user"
MAX_BODY = 40 * 1024 * 1024
ALLOWED = {"https://bootybay.quest", "https://www.bootybay.quest"}
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".ttf": "font/ttf",
         ".png": "image/png", ".json": "application/json", ".md": "text/plain; charset=utf-8",
         ".gif": "image/gif", ".jpg": "image/jpeg", ".webp": "image/webp"}


def start(port, get_stats, apply_skin, version="1.0"):
    """get_stats() -> dict; apply_skin(path) switches the screen to the saved skin."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _origin_ok(self):
            o = self.headers.get("Origin")
            if o is None:
                return True
            return o in ALLOWED or o in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")

        def _cors(self):
            o = self.headers.get("Origin")
            if o and self._origin_ok():
                self.send_header("Access-Control-Allow-Origin", o)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                # Chrome's private/local network access checks
                self.send_header("Access-Control-Allow-Private-Network", "true")

        def _send(self, code, body, ctype="application/json"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode()
            elif isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self._cors()
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            if not self._origin_ok():
                return self._send(403, {"error": "origin not allowed"})
            self.send_response(204)
            self._cors()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            if not self._origin_ok():
                return self._send(403, {"error": "origin not allowed"})
            path = self.path.split("?", 1)[0]
            if path == "/api/status":
                return self._send(200, {"app": "porthole", "version": version, "screen": "320x480"})
            if path == "/api/stats":
                return self._send(200, {k: v for k, v in get_stats().items()
                                        if isinstance(v, (int, float)) or v is None})
            if path == "/api/skin":
                p = USER / "skin.json"
                return self._send(200, p.read_bytes() if p.exists() else b"null")
            # static customizer files
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            f = (WEB / rel).resolve()
            if WEB.resolve() not in f.parents or not f.is_file():
                return self._send(404, {"error": "not found"})
            return self._send(200, f.read_bytes(), TYPES.get(f.suffix.lower(), "application/octet-stream"))

        def do_POST(self):
            if not self._origin_ok():
                return self._send(403, {"error": "origin not allowed"})
            if self.path.split("?", 1)[0] != "/api/skin":
                return self._send(404, {"error": "not found"})
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return self._send(413, {"error": "skin too large (40 MB max)"})
            try:
                skin = json.loads(self.rfile.read(n))
                if not isinstance(skin, dict) or "widgets" not in skin:
                    raise ValueError("not a Porthole skin")
            except Exception as e:
                return self._send(400, {"error": str(e)})
            USER.mkdir(parents=True, exist_ok=True)
            dest = USER / "skin.json"
            tmp = dest.with_suffix(".tmp")
            tmp.write_text(json.dumps(skin), encoding="utf-8")
            tmp.replace(dest)
            apply_skin(dest)
            log.info("new skin from the customizer: %s (%d widgets)", skin.get("name", "?"), len(skin["widgets"]))
            return self._send(200, {"ok": True})

    try:
        srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError as e:
        log.warning("customizer server not started on port %d: %s", port, e)
        return None
    threading.Thread(target=srv.serve_forever, daemon=True, name="skin-server").start()
    log.info("customizer at http://127.0.0.1:%d/", port)
    return srv
