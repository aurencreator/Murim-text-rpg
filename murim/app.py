"""A small local server for the browser app:  python -m murim.app  [--port 8765] [--no-browser]

It serves the page in murim/web and a JSON endpoint per method of ``appcore.App.call``. One player, one game; the save lives in
~/.murim-app (or MURIM_HOME). The same page also runs with no server at all (the engine in the browser through Pyodide), see
tools/build_web.py.
"""
import argparse
import json
import mimetypes
import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .appcore import App

WEB = Path(__file__).parent / "web"
METHODS = {"state", "new", "do", "narrate", "forge_prompt", "forge_write", "export", "import", "panels", "map", "combat"}


TEXT_BROWSERS = ("w3m", "lynx", "links", "elinks", "www-browser", "browsh")      # cannot run the page's JavaScript


def _is_wsl():
    try:
        return "microsoft" in Path("/proc/version").read_text().lower()
    except OSError:
        return False


def open_browser(url):
    """Open the page in a real browser. In WSL that means the Windows one; a terminal browser is never used. True if one was started."""
    if _is_wsl():
        for cmd in (["wslview", url], ["explorer.exe", url], ["cmd.exe", "/c", "start", "", url]):
            if shutil.which(cmd[0]):
                try:
                    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return True
                except OSError:
                    continue
        return False
    try:
        b = webbrowser.get()
    except webbrowser.Error:
        return False
    if any(t in (getattr(b, "name", "") or "").lower() for t in TEXT_BROWSERS):
        return False
    return bool(b.open(url))


def make_handler(app, lock):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/api/ping":
                return self._send(200, json.dumps({"ok": True}))
            if path == "/api/state":
                with lock:
                    return self._send(200, json.dumps(app.call("state")))
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            f = (WEB / rel).resolve()
            if WEB.resolve() not in f.parents and f != WEB.resolve() or not f.is_file():
                return self._send(404, json.dumps({"ok": False, "text": "Not found."}))
            self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")

        def do_POST(self):
            method = self.path.rstrip("/").rsplit("/", 1)[-1]
            if not self.path.startswith("/api/") or method not in METHODS:
                return self._send(404, json.dumps({"ok": False, "text": "Unknown method."}))
            try:
                n = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._send(400, json.dumps({"ok": False, "text": "Bad request."}))
            with lock:
                out = app.call(method, payload)
            self._send(200, json.dumps(out))
    return H


def main(argv=None):
    ap = argparse.ArgumentParser(description="Murim, in your browser")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--home", default=None, help="folder for the save (default ~/.murim-app)")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    home = a.home or os.environ.get("MURIM_HOME") or str(Path.home() / ".murim-app")
    app = App(home)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(app, threading.Lock()))
    url = f"http://127.0.0.1:{a.port}/"
    print(f"Murim is running at {url}  (Ctrl+C to stop; saves in {home})")
    print(f"If no window opens, open {url} in your normal (Windows) browser.")
    if not a.no_browser:
        threading.Timer(0.5, lambda: open_browser(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
