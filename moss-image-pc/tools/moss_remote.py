"""Phone access for MOSS Image Studio: a password-protected web app served by the running app, so a phone or
tablet on the same network (or over a WireGuard tunnel) can use this computer's graphics card.

Off by default. When turned on it listens either on this computer only (127.0.0.1) or on all network addresses.
It uses plain HTTP unless the user adds their own certificate (for a domain they own, with a DNS record pointing
to this computer). Then it serves HTTPS on the same port, and plain HTTP requests from other devices are sent to
the HTTPS address. Either way it's meant for a home network or a WireGuard tunnel, not the open internet.

This module is only the web server: sign-in, sessions, static files and routing. Everything the phone can see
or do is in moss_phone.Bridge, which runs it against the open window.
"""
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import socket
import ssl
import tempfile
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

SESSION_DAYS = 30                  # a phone stays signed in this long
MAX_UPLOAD = 60 * 2**20            # photos from a phone
MAX_BODY = 16 * 2**20              # everything else (a painted area is sent with the request)
STATIC = {"/app.js": "app.js", "/style.css": "style.css", "/manifest.webmanifest": "manifest.webmanifest",
          "/icon-192.png": "icon-192.png", "/icon-512.png": "icon-512.png",
          "/apple-touch-icon.png": "apple-touch-icon.png", "/favicon.ico": "icon-192.png"}


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()
    return salt, digest


def check_password(password, salt, digest):
    return hmac.compare_digest(hash_password(password, salt)[1], digest)


# ---------------- certificates (for HTTPS) ----------------

_PEM = re.compile(r"-----BEGIN ([A-Z0-9 ]+)-----\r?\n.*?-----END \1-----", re.S)


class CertError(Exception):
    pass


def _blocks(text):
    return [(m.group(1), m.group(0).replace("\r\n", "\n") + "\n") for m in _PEM.finditer(text)]


def tls_context(path):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(str(path), password=lambda: b"")    # a password-protected key fails instead of prompting
    return ctx


def cert_info(path):
    """The names, dates and issuer of the first certificate in a file, and how many chain certificates follow."""
    certs = [b for t, b in _blocks(Path(path).read_text(encoding="ascii", errors="replace")) if t == "CERTIFICATE"]
    if not certs:
        raise CertError("That file has no certificate in it.")
    fd, tmp = tempfile.mkstemp(suffix=".pem")          # the public certificate only
    try:
        os.write(fd, certs[0].encode("ascii"))
        os.close(fd)
        d = ssl._ssl._test_decode_cert(tmp)
    finally:
        os.unlink(tmp)

    def field(name_list, key):
        return next((v for rdn in name_list for k, v in rdn if k == key), "")
    names = [v for k, v in d.get("subjectAltName", ()) if k == "DNS"] or [field(d["subject"], "commonName")]
    return dict(names=names, issuer=field(d["issuer"], "organizationName") or field(d["issuer"], "commonName"),
                not_before=ssl.cert_time_to_seconds(d["notBefore"]),
                not_after=ssl.cert_time_to_seconds(d["notAfter"]), chain=len(certs) - 1)


def name_covered(name, names):
    """Whether a certificate for these names (which may be wildcards like *.example.com) is valid for name."""
    name = name.strip().lower().rstrip(".")
    for n in (x.lower() for x in names):
        if n == name:
            return True
        if n.startswith("*.") and name.endswith(n[1:]):
            label = name[:-len(n) + 1]
            if label and "." not in label:
                return True
    return False


def import_certificate(dest, paths):
    """Check a certificate (ideally with its chain) and its private key, from one file or several (certificate,
    CA bundle, key), and save them together as dest, readable only by this user. Returns cert_info.
    Raises CertError("need key") when no private key was found, so the caller can ask for one."""
    text = "\n".join(Path(x).read_text(encoding="ascii", errors="replace") for x in paths)
    blocks = _blocks(text)
    certs = [b for t, b in blocks if t == "CERTIFICATE"]
    keys = [(t, b) for t, b in blocks if t.endswith("PRIVATE KEY")]
    if not certs:
        raise CertError("That file has no certificate in it. Choose the certificate file (.crt, .pem or .cer, "
                        "in text form).")
    if not keys:
        raise CertError("need key")
    if any("ENCRYPTED" in t for t, _ in keys):
        raise CertError("That private key is protected with a password. Save a copy without the password and "
                        "choose that (for example: openssl pkey -in key.pem -out plain-key.pem).")
    if len(keys) > 1:
        raise CertError("That holds more than one private key. Choose a file with just the one for this "
                        "certificate.")
    dest = Path(dest)
    tmp = dest.with_name(dest.name + ".new")
    last = None
    try:
        for i in range(len(certs)):              # the server's own certificate must come first; find which it is
            order = [certs[i]] + certs[:i] + certs[i + 1:]
            tmp.write_text(keys[0][1] + "".join(order), encoding="ascii", newline="\n")
            if os.name != "nt":
                tmp.chmod(0o600)
            try:
                tls_context(tmp)
                break
            except ssl.SSLError as e:
                last = e
        else:
            raise CertError("The private key doesn't belong to that certificate." if last and
                            "MISMATCH" in str(last).upper() else f"That certificate and key can't be used: {last}")
        info = cert_info(tmp)
        now = time.time()
        if info["not_after"] < now:
            raise CertError("That certificate ran out on " +
                            time.strftime("%d %B %Y", time.localtime(info["not_after"])) + ".")
        if info["not_before"] > now + 86400:
            raise CertError("That certificate isn't valid yet.")
        os.replace(tmp, dest)
        return info
    finally:
        tmp.unlink(missing_ok=True)


def _hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


LOGIN = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="MOSS Studio"><meta name="theme-color" content="#16181c">
<link rel="manifest" href="/manifest.webmanifest"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
<title>MOSS Image Studio</title><link rel="stylesheet" href="/style.css"></head>
<body class="login"><main class="login-box"><img src="/icon-192.png" alt="" class="login-icon">
<h1>MOSS Image Studio</h1><p class="muted">Sign in with the phone access password you set on the computer.</p>
<form method="post" action="/login"><label>Password
<input type="password" name="password" autofocus autocomplete="current-password" required></label>
<button class="primary wide">Sign in</button></form><p class="error">{msg}</p></main></body></html>"""


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    moss = None

    def finish_request(self, request, client_address):
        ctx = self.moss.ssl_ctx if self.moss else None
        if ctx is None:
            return super().finish_request(request, client_address)
        # HTTPS and plain HTTP share the port: a TLS connection starts with a handshake record (byte 0x16).
        # This runs in the connection's own thread, so a slow phone doesn't hold up anyone else.
        try:
            request.settimeout(20)
            if request.recv(1, socket.MSG_PEEK) == b"\x16":
                request = ctx.wrap_socket(request, server_side=True)
            request.settimeout(None)
        except OSError:                          # includes ssl.SSLError: a failed handshake or a closed connection
            return
        try:
            self.RequestHandlerClass(request, client_address, self)
        finally:
            if isinstance(request, ssl.SSLSocket):
                try:
                    request.close()
                except OSError:
                    pass


class RemoteServer:
    def __init__(self, bridge, host, port, salt, digest, web_dir, sessions_file=None, tls=None):
        """tls: None for plain HTTP, or {"path": a combined key and certificate file, "name": the address phones
        use, which the certificate covers}."""
        self.bridge, self.host, self.port = bridge, host, port
        self.tls = tls
        self.ssl_ctx = None
        self.salt, self.digest = salt, digest
        self.web_dir = Path(web_dir)
        self.sessions_file = Path(sessions_file) if sessions_file else None
        self.sessions = self._load_sessions()      # sha256(token) -> [csrf, expires]
        self.failures = {}                          # ip -> [times]
        self.lock = threading.Lock()
        self.httpd = None

    def start(self):
        handler = type("Handler", (_Handler,), {"server_app": self})
        self.ssl_ctx = tls_context(self.tls["path"]) if self.tls else None
        self.httpd = _Server((self.host, self.port), handler)
        self.httpd.moss = self
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def reload_certificate(self):
        """Use a renewed certificate for new connections, without stopping."""
        if self.tls:
            self.ssl_ctx = tls_context(self.tls["path"])

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None

    # ---- sessions (kept in a file so phones stay signed in when the app restarts) ----
    def _load_sessions(self):
        try:
            data = json.loads(self.sessions_file.read_text(encoding="utf-8"))
            now = time.time()
            return {k: v for k, v in data.items() if v[1] > now}
        except Exception:
            return {}

    def _save_sessions(self):
        if not self.sessions_file:
            return
        try:
            self.sessions_file.write_text(json.dumps(self.sessions), encoding="utf-8")
        except OSError:
            pass

    def new_session(self):
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
        with self.lock:
            self.sessions[_hash_token(token)] = [csrf, time.time() + SESSION_DAYS * 86400]
            self._save_sessions()
        return token, csrf

    def session(self, token):
        if not token:
            return None
        key = _hash_token(token)
        with self.lock:
            entry = self.sessions.get(key)
            if entry and entry[1] > time.time():
                return entry
            if self.sessions.pop(key, None):
                self._save_sessions()
            return None

    def end_session(self, token):
        if token:
            with self.lock:
                self.sessions.pop(_hash_token(token), None)
                self._save_sessions()

    def too_many_failures(self, ip):
        now = time.time()
        with self.lock:
            recent = [t for t in self.failures.get(ip, []) if now - t < 600]
            self.failures[ip] = recent
            return len(recent) >= 5

    def failed(self, ip):
        with self.lock:
            self.failures.setdefault(ip, []).append(time.time())


class ApiError(Exception):
    def __init__(self, message, code=400, **extra):
        super().__init__(message)
        self.code, self.extra = code, extra


class _Handler(BaseHTTPRequestHandler):
    server_app = None
    server_version = "MOSS-Image-Studio"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    # ---- helpers ----
    def _send(self, code, body, ctype="text/html; charset=utf-8", headers=None, cache=None):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache or "no-store")
        self._safety_headers()
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _safety_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' blob: data:; style-src 'self'; script-src 'self'; "
                         "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")

    def _json(self, code, obj):
        self._send(code, json.dumps(obj), "application/json")

    def _secure(self):
        return isinstance(self.connection, ssl.SSLSocket)

    def _send_to_https(self):
        """With HTTPS on, send other devices' plain HTTP requests to the HTTPS address (this computer itself may
        still use http://127.0.0.1, for testing)."""
        app = self.server_app
        if not app.ssl_ctx or self._secure() or self.client_address[0] in ("127.0.0.1", "::1"):
            return False
        port = self.server.server_address[1]
        where = f"https://{app.tls['name']}" + ("" if port == 443 else f":{port}") + self.path
        self.close_connection = True
        self._send(302 if self.command in ("GET", "HEAD") else 307, "", headers={"Location": where,
                                                                                 "Connection": "close"})
        return True

    def _cookie(self, value, max_age):
        return (f"moss_session={value}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}" +
                ("; Secure" if self._secure() else ""))

    def _token(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return cookie["moss_session"].value if "moss_session" in cookie else None

    def _body(self, limit):
        length = max(0, int(self.headers.get("Content-Length") or 0))
        if length > limit:
            # read and drop it so the connection stays usable, then refuse
            remaining = length
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 1 << 20))
                if not chunk:
                    break
                remaining -= len(chunk)
            raise ApiError("That's too big to send.", 413)
        return self.rfile.read(length) if length else b""

    def _static(self, name):
        path = self.server_app.web_dir / name
        if not path.is_file():
            return self._send(404, "Not found", "text/plain")
        ctype = {".js": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".webmanifest": "application/manifest+json", ".png": "image/png",
                 ".html": "text/html; charset=utf-8"}.get(path.suffix, "application/octet-stream")
        return self._send(200, path.read_bytes(), ctype, cache="no-cache")

    def _file(self, path, download=False, cache="private, max-age=604800"):
        if not path:
            return self._send(404, "Not found", "text/plain")
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        headers = {}
        if download:
            safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in path.name)
            headers["Content-Disposition"] = f'attachment; filename="{safe}"'
        return self._send(200, path.read_bytes(), ctype, headers, cache=cache)

    def _video(self, path, download=False):
        """A video, sent in pieces when the player asks for a byte range (iPhones always do), so it can start
        playing and jump around without loading the whole file."""
        if not path:
            return self._send(404, "Not found", "text/plain")
        size = path.stat().st_size
        start, end, code = 0, size - 1, 200
        m = re.match(r"bytes=(\d*)-(\d*)$", (self.headers.get("Range") or "").strip())
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            else:
                start = max(0, size - int(m.group(2)))
            if start > end:
                return self._send(416, "", "text/plain", {"Content-Range": f"bytes */{size}"})
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", "video/mp4" if path.suffix.lower() == ".mp4" else "video/webm")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, no-cache")
        self._safety_headers()
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if download:
            safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in path.name)
            self.send_header("Content-Disposition", f'attachment; filename="{safe}"')
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                block = f.read(min(1 << 20, left))
                if not block:
                    break
                self.wfile.write(block)
                left -= len(block)

    # ---- sign-in (shared with the picture wall) ----
    def _login_page(self, code=200, msg=""):
        return self._send(code, LOGIN.format(msg=msg))

    def _sign_in(self, auth, home="/"):
        """Check the password sent by the sign-in page; auth is the RemoteServer that has it and the sessions."""
        body = self._body(10_000)
        ip = self.client_address[0]
        if auth.too_many_failures(ip):
            return self._login_page(429, "Too many tries. Wait 10 minutes.")
        password = parse_qs(body.decode("utf-8", "replace")).get("password", [""])[0]
        if not check_password(password, auth.salt, auth.digest):
            auth.failed(ip)
            time.sleep(1)
            return self._login_page(401, "Wrong password.")
        token, _ = auth.new_session()
        return self._send(303, "", headers={"Location": home,
                                            "Set-Cookie": self._cookie(token, SESSION_DAYS * 86400)})

    def _sign_out(self, auth):
        self._body(10_000)
        auth.end_session(self._token())
        return self._send(303, "", headers={"Location": "/", "Set-Cookie": self._cookie("", 0)})

    # ---- routes ----
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            if self._send_to_https():
                return
            self._get()
        except ApiError as e:
            self._json(e.code, dict(message=str(e), **e.extra))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:                         # never let one request take the server down
            try:
                self._json(500, {"message": f"Something went wrong on the computer: {e}"})
            except Exception:
                pass

    def _get(self):
        url = urlparse(self.path)
        app = self.server_app
        if url.path in STATIC:
            return self._static(STATIC[url.path])
        sess = app.session(self._token())
        if url.path in ("/", "/index.html"):
            if not sess:
                return self._login_page()
            page = (app.web_dir / "index.html").read_text(encoding="utf-8").replace("{{csrf}}", sess[0])
            return self._send(200, page)
        if not sess:
            return self._json(401, {"message": "Sign in first."})
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        b = app.bridge
        if url.path == "/api/state":
            return self._json(200, b.state())
        if url.path == "/api/options":
            return self._json(200, b.options())
        if url.path == "/api/gallery":
            return self._json(200, b.gallery(q.get("q", ""), int(q.get("offset", 0) or 0),
                                             int(q.get("limit", 60) or 60), q.get("where", "")))
        if url.path == "/api/info":
            return self._json(200, b.info(q.get("name", "")))
        if url.path == "/api/estimate":
            return self._json(200, b.estimate(q))
        if url.path == "/api/tokens":
            return self._json(200, {"tokens": b.tokens(q.get("text", ""))})
        if url.path == "/api/task":
            return self._json(200, b.task(q.get("id", "")))
        for prefix, kind in (("/pic/", "full"), ("/view/", "view"), ("/thumb/", "thumb")):
            if url.path.startswith(prefix):
                name = unquote(url.path[len(prefix):])
                return self._file(b.picture(name, kind), download="download" in q,
                                  cache="private, no-cache" if kind == "full" else "private, max-age=604800")
        if url.path.startswith("/video/"):                 # named by its still, like the pictures
            return self._video(b.video(unquote(url.path[len("/video/"):])), download="download" in q)
        return self._send(404, "Not found", "text/plain")

    def do_POST(self):
        try:
            if self._send_to_https():
                return
            self._post()
        except ApiError as e:
            self._json(e.code, dict(message=str(e), **e.extra))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            try:
                self._json(500, {"message": f"Something went wrong on the computer: {e}"})
            except Exception:
                pass

    def _post(self):
        url = urlparse(self.path)
        app = self.server_app
        if url.path == "/login":
            return self._sign_in(app)
        if url.path == "/logout":
            return self._sign_out(app)
        sess = app.session(self._token())
        if not sess:
            self._body(MAX_UPLOAD)
            return self._json(401, {"message": "Sign in first."})
        if not hmac.compare_digest(self.headers.get("X-CSRF-Token", ""), sess[0]):
            self._body(MAX_UPLOAD)
            return self._json(403, {"message": "Please reload the page."})
        b = app.bridge
        if url.path == "/api/upload":
            return self._json(200, b.upload(self._body(MAX_UPLOAD), keep="keep" in parse_qs(url.query)))
        try:
            params = json.loads(self._body(MAX_BODY).decode("utf-8") or "{}")
            if not isinstance(params, dict):
                raise ValueError
        except ValueError:
            raise ApiError("Bad request.") from None
        routes = {"/api/make": b.make, "/api/cancel": b.cancel, "/api/queue": b.queue_action,
                  "/api/task": b.start_task, "/api/delete": b.delete, "/api/show": b.show,
                  "/api/wallpaper": b.wallpaper, "/api/animate": b.animate,
                  "/api/wallpaper-restore": b.wallpaper_restore}
        fn = routes.get(url.path)
        if not fn:
            return self._json(404, {"message": "Not found"})
        return self._json(200, fn(params))
