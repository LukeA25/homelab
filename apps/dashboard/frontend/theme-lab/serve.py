"""Serves the theme test pages and keeps the choices each one saves."""
import json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


PAGES = {"/": "front.html", "/earlier": "front.html", "/first": "first.html"}
SAVES = {"/save": "look.json", "/save-front": "front.json"}


class Lab(BaseHTTPRequestHandler):
    def answer(self, status, body=b"", kind="text/plain"):
        self.send_response(status)
        self.send_header("content-type", kind + "; charset=utf-8")
        self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path not in PAGES:
            return self.answer(404)
        with open("/lab/" + PAGES[self.path], "rb") as page:
            self.answer(200, page.read(), "text/html")

    def do_POST(self):
        size = int(self.headers.get("content-length") or 0)
        # Only this page may save, so another site cannot write through the browser.
        same = self.headers.get("origin") == "http://" + (self.headers.get("host") or "")
        if self.path not in SAVES or not same or self.headers.get("content-type") != "application/json" or not 0 < size <= 20000:
            return self.answer(400)
        try:
            value = json.loads(self.rfile.read(size))
        except ValueError:
            return self.answer(400)
        path = "/saved/" + SAVES[self.path]
        with open(path + ".new", "w") as new:
            json.dump(value, new, indent=1)
        os.replace(path + ".new", path)
        self.answer(204)


ThreadingHTTPServer(("0.0.0.0", 8000), Lab).serve_forever()
