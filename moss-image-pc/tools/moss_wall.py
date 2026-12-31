"""The picture wall: a website with everything in the gallery as one continuous wall of pictures, and a page for each
picture with its prompt. It's always on while the app is open, on port 19123.

Pictures from an adults-only model, and pictures made from those, are left out.

It only shows pictures. It has none of phone access's tools, so nothing can be made, changed or deleted through it.

Who can see it:
  - a browser on this computer, at http://127.0.0.1:19123/, without signing in;
  - other devices, only while phone access lets them connect. They use the same password, sign-in (a phone that's
    signed in to one is signed in to both) and HTTPS certificate. Otherwise it listens on this computer only.
"""
import hashlib
import os
import socket
import socketserver
import threading
from html import escape
from urllib.parse import parse_qs, quote, unquote, urlparse

import moss_remote as R
from moss_phone import UPLOADS, X, Pictures, clamp

PORT = 19123
STATIC = {"/wall.js": "wall.js", "/wall.css": "wall.css", "/style.css": "style.css", "/icon-192.png": "icon-192.png",
          "/apple-touch-icon.png": "apple-touch-icon.png", "/favicon.ico": "icon-192.png"}
MOST = 5000                        # pictures in one reply
HERE = ("127.0.0.1", "::1")

LOGIN = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#16181c"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
<title>Picture wall</title><link rel="stylesheet" href="/style.css"></head>
<body class="login"><main class="login-box"><img src="/icon-192.png" alt="" class="login-icon">
<h1>Picture wall</h1><p class="muted">Sign in with the MOSS Image Studio phone access password.</p>
<form method="post" action="/login?next={next}"><label>Password
<input type="password" name="password" autofocus autocomplete="current-password" required></label>
<button class="primary wide">Sign in</button></form><p class="error">{msg}</p></main></body></html>"""

CLOSED = ("The picture wall can only be opened on the computer itself right now, at http://127.0.0.1:{port}/. "
          "To open it on other devices, turn on phone access in MOSS Image Studio (More > Phone access).")


class Wall(Pictures):
    def resolve(self, name):
        path = super().resolve(name)
        return None if path and X().adult_picture(path) else path

    def search(self, q="", where=""):
        return [it for it in super().search(q, where) if not X().adult_picture(it["path"])]

    def pictures(self, q="", where="", order="new", seed="", after="", after_time=0, limit=80):
        """Part of the wall: the pictures that come after the one named (and dated) by after and after_time. Going
        by a picture, not a page number, means new and deleted pictures don't cause repeats or gaps."""
        prefix = f"{UPLOADS}/" if where == "phone" else ""
        items = [dict(name=prefix + it["path"].name, title=it["title"], prompt=it["prompt"][:240], model=it["model"],
                      mtime=int(it["mtime"]), w=it["w"], h=it["h"]) for it in self.search(q, where) if it["w"]]

        def key(name, mtime):
            if order == "shuffle":
                return hashlib.sha256(f"{seed}/{name}".encode()).hexdigest(), name
            return mtime, name
        newest_first = order not in ("old", "shuffle")
        items.sort(key=lambda it: key(it["name"], it["mtime"]), reverse=newest_first)
        total = len(items)
        if after:
            last = key(after, after_time)
            items = [it for it in items if (key(it["name"], it["mtime"]) < last) == newest_first
                     and it["name"] != after]
        return dict(total=total, more=len(items) > limit, items=items[:limit])

    def stamp(self, where=""):
        """Changes when pictures are added, changed or removed."""
        text = "|".join(f"{it['path'].name}/{it['mtime']}" for it in self.search("", where))
        return dict(stamp=hashlib.sha256(text.encode()).hexdigest()[:16])

    def details(self, name):
        """One picture's page, and the other pictures made from the same prompt."""
        info = dict(self.info(name), name=name)
        where = "phone" if name.startswith(UPLOADS + "/") else ""
        prefix = f"{UPLOADS}/" if where else ""
        same = [it for it in self.search("", where) if it["w"] and info["prompt"] and it["prompt"] == info["prompt"]]
        info["same"] = [dict(name=prefix + it["path"].name, mtime=int(it["mtime"]), w=it["w"], h=it["h"])
                        for it in reversed(same)][:60]
        keep = ("name", "file", "title", "prompt", "settings", "tags", "width", "height", "bytes", "mtime", "same")
        return {k: info[k] for k in keep}


class _Http(R._Server):
    # Python's defaults let a second program use the same port on Windows, and each would get some of the visitors.
    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)       # skips HTTPServer's name lookup, which can be slow
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address):
        pass                                           # a visitor that went away


class WallServer:
    def __init__(self, wall, host, web_dir, remote):
        """remote: a function that gives the running phone access server (moss_remote.RemoteServer), or None."""
        self.wall, self.host, self.port, self.web_dir, self.remote = wall, host, PORT, web_dir, remote
        self.connections = set()
        self.lock = threading.Lock()
        self.httpd = self.thread = None

    @property
    def ssl_ctx(self):
        remote = self.remote()
        return remote.ssl_ctx if remote else None

    @property
    def tls(self):
        remote = self.remote()
        return remote.tls if remote else None

    def start(self):
        handler = type("Handler", (_Handler,), {"server_app": self})
        self.httpd = _Http((self.host, self.port), handler)
        self.httpd.moss = self
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def alive(self):
        return bool(self.thread and self.thread.is_alive())

    def stop(self):
        if not self.httpd:
            return
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd = None
        with self.lock:
            open_now = list(self.connections)
        for c in open_now:                             # browsers keep connections open, which would hold the port
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


class _Handler(R._Handler):
    timeout = 60                                       # an idle visitor doesn't keep a thread

    def setup(self):
        super().setup()
        with self.server_app.lock:
            self.server_app.connections.add(self.connection)

    def finish(self):
        with self.server_app.lock:
            self.server_app.connections.discard(self.connection)
        super().finish()

    def _send(self, code, body, ctype="text/html; charset=utf-8", headers=None, cache=None):
        # other websites open in the same browser can't show or read the pictures
        headers = dict(headers or {}, **{"Cross-Origin-Resource-Policy": "same-origin",
                                         "Cross-Origin-Opener-Policy": "same-origin"})
        return super()._send(code, body, ctype, headers, cache)

    def _on_this_computer(self):
        """A browser on this computer using its own address. The Host check matters: a website can point its own
        name at 127.0.0.1 to get at programs like this one, but then the browser sends that name here."""
        host = (self.headers.get("Host") or "").strip().lower()
        host = host.rsplit(":", 1)[0] if not host.endswith("]") else host
        return (self.client_address[0] in HERE and host in ("127.0.0.1", "localhost", "[::1]") and
                not self.headers.get("X-Forwarded-For") and not self.headers.get("Forwarded"))

    def _next(self):
        """The page to open after signing in: a picture's page, or the wall."""
        url = urlparse(self.path)
        path = parse_qs(url.query).get("next", [""])[0] if url.path == "/login" else unquote(url.path)
        return quote(path) if path.startswith("/p/") else "/"

    def _login_page(self, code=200, msg=""):
        return self._send(code, LOGIN.format(next=escape(quote(unquote(self._next()), safe="")), msg=msg))

    def _get(self):
        url = urlparse(self.path)
        app = self.server_app
        if url.path in STATIC:
            return self._static(STATIC[url.path])
        page = url.path in ("/", "/index.html") or url.path.startswith("/p/")
        here = self._on_this_computer()
        if not here:
            remote = app.remote()
            if not remote:
                return self._send(403, CLOSED.format(port=app.port), "text/plain; charset=utf-8")
            if not remote.session(self._token()):
                return self._login_page() if page else self._json(401, {"message": "Sign in first."})
        if page:
            text = (app.web_dir / "wall.html").read_text(encoding="utf-8")
            return self._send(200, text.replace("{{here}}", "yes" if here else "no"))
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        wall = app.wall
        if url.path == "/api/pictures":
            return self._json(200, wall.pictures(
                q.get("q", "")[:500], q.get("where", ""), q.get("order", "new"), q.get("seed", "")[:40],
                q.get("after", ""), clamp(q.get("after_time"), 0, 2**53, default=0),
                clamp(q.get("limit"), 1, MOST, default=80)))
        if url.path == "/api/stamp":
            return self._json(200, wall.stamp(q.get("where", "")))
        if url.path == "/api/picture":
            return self._json(200, wall.details(q.get("name", "")))
        kind, _, name = url.path[1:].partition("/")
        if kind in ("full", "thumb", "wall", "view", "large"):
            # the pages add the picture's date to smaller copies' addresses, so those can be kept for good
            return self._file(wall.picture(unquote(name), kind), download="download" in q,
                              cache="private, max-age=31536000, immutable" if "v" in q else "private, no-cache")
        return self._send(404, "Not found", "text/plain")

    def _post(self):
        url = urlparse(self.path)
        remote = self.server_app.remote()
        if remote and url.path == "/login":
            return self._sign_in(remote, self._next())
        if remote and url.path == "/logout":
            return self._sign_out(remote)
        self.close_connection = True                   # without reading what was sent
        return self._send(404, "Not found", "text/plain", {"Connection": "close"})
