"""Nano Banana (Google Gemini image models) and Gemini Omni Flash (video) for MOSS Image Studio, using only the
standard library.

Requests go to Google's Interactions API with the user's own Gemini API key. On Windows the key is stored
encrypted with DPAPI (only the same Windows account on the same PC can read it); on a Mac it is kept in
the Keychain (see moss_platform).
Set MOSS_CLOUD_URL to point at a different endpoint (used for offline testing).
"""
import base64
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import moss_platform as P

API_URL = os.environ.get("MOSS_CLOUD_URL", "https://generativelanguage.googleapis.com/v1beta/interactions")
API_REVISION = "2026-05-20"
NB3, NB21 = "gemini-nano-banana-3", "gemini-nano-banana-2.1"
VIDEO_MODEL = "gemini-omni-1.2-flash"
KEY_PAGE = "https://aistudio.google.com/apikey"

# Output sizes at "1K" (from Google's tables). For Nano Banana 2.1, "2K" and "4K" are exactly 2x and 4x.
SIZES_1K = {"1:1": (1024, 1024), "1:4": (512, 2048), "1:8": (384, 3072), "2:3": (848, 1264),
            "3:2": (1264, 848), "3:4": (896, 1200), "4:1": (2048, 512), "4:3": (1200, 896),
            "4:5": (928, 1152), "5:4": (1152, 928), "8:1": (3072, 384), "9:16": (768, 1376),
            "16:9": (1376, 768), "21:9": (1584, 672)}
SCALE = {"1K": 1, "2K": 2, "4K": 4}
# Nano Banana 3 has its own sizes; its "4K" is exactly 2x its "2K". (It also has "8K", used for bigger copies.)
NB3_1K = {"1:1": (1024, 1024), "1:4": (512, 2048), "1:8": (352, 2816), "2:3": (832, 1248),
          "3:2": (1248, 832), "3:4": (864, 1152), "4:1": (2048, 512), "4:3": (1152, 864),
          "4:5": (895, 1120), "5:4": (1120, 895), "8:1": (2816, 352), "9:16": (756, 1344),
          "16:9": (1344, 756), "21:9": (1493, 640)}
NB3_2K = {"1:1": (2048, 2048), "1:4": (1024, 4096), "1:8": (704, 5632), "2:3": (1664, 2496),
          "3:2": (2496, 1664), "3:4": (1752, 2336), "4:1": (4096, 1024), "4:3": (2336, 1752),
          "4:5": (1817, 2272), "5:4": (2272, 1817), "8:1": (5632, 704), "9:16": (1530, 2720),
          "16:9": (2720, 1530), "21:9": (3061, 1312)}
PRICE_USD = {"1K": 0.0336, "2K": 0.0504, "4K": 0.113, "8K": 0.3402}   # Google's standard price per picture
VIDEO_USD_PER_SECOND = 0.0695                           # 720p: 5,792 tokens a second at $12 per million


class CloudError(Exception):
    pass


# ---------------- sizes ----------------

def nearest_aspect(w, h):
    return min(SIZES_1K, key=lambda a: abs(math.log((w / h) / (SIZES_1K[a][0] / SIZES_1K[a][1]))))


def size_for_pixels(pixels):
    """Smallest Google size that gives at least about the wanted number of pixels."""
    for name in ("1K", "2K", "4K"):
        if (1024 * SCALE[name]) ** 2 >= pixels * 0.9:
            return name
    return "4K"


def output_size(model, aspect, size):
    """The picture size (w, h) Google makes for an aspect ratio at "1K", "2K" or "4K"."""
    if model == NB3:
        if size == "1K":
            return NB3_1K[aspect]
        w, h = NB3_2K[aspect]
        return (w, h) if size == "2K" else (w * 2, h * 2)
    return SIZES_1K[aspect][0] * SCALE[size], SIZES_1K[aspect][1] * SCALE[size]


def paint_plan(w, h):
    """For changing a painted area of a w x h picture: (aspect, size name, canvas w x h, where the picture goes in
    it as x, y, w, h). Google takes pictures of 512 x 512 up to about 2K for this, so never "4K"."""
    aspect = nearest_aspect(w, h)
    size = "2K" if w * h > 1_150_000 or min(NB3_1K[aspect]) < 512 else "1K"
    cw, ch = output_size(NB3, aspect, size)
    scale = min(cw / w, ch / h)
    fw, fh = max(1, min(cw, round(w * scale))), max(1, min(ch, round(h * scale)))
    return aspect, size, (cw, ch), ((cw - fw) // 2, (ch - fh) // 2, fw, fh)


def request_size(w, h, painted=False):
    """The size name (so the price) for a request of w x h."""
    return paint_plan(w, h)[1] if painted else size_for_pixels(w * h)


def crop_size(ow, oh, ratio):
    """Largest ratio-shaped size that fits in ow x oh (the picture is trimmed to it)."""
    if ow / oh > ratio:
        return round(oh * ratio), oh
    return ow, round(ow / ratio)


# ---------------- API key (Windows DPAPI, or the macOS Keychain) ----------------

def encrypt_key(key):
    """Keep the key safe; returns what goes in the settings file."""
    return P.store_key(key)


def decrypt_key(stored):
    return P.load_key(stored)


def forget_key(stored):
    P.forget_key(stored)


def find_key(settings):
    """The API key: from the GEMINI_API_KEY environment variable, or the encrypted saved one."""
    env = os.environ.get("GEMINI_API_KEY", "").strip()
    if env:
        return env
    stored = settings.get("gemini_key")
    if stored:
        try:
            return decrypt_key(stored)
        except Exception:
            return None
    return None


# ---------------- the request ----------------

def _walk(node, images, texts):
    """Collect base64 images and text blocks anywhere in the response, in order."""
    if isinstance(node, dict):
        kind = node.get("type")
        data = node.get("data")
        mime = node.get("mime_type") or node.get("mimeType") or ""
        if isinstance(data, str) and (kind == "image" or mime.startswith("image/")):
            images.append(data)
        elif kind == "text" and isinstance(node.get("text"), str):
            texts.append(node["text"])
        for key in ("inline_data", "inlineData"):          # older Gemini response style
            inner = node.get(key)
            if isinstance(inner, dict) and isinstance(inner.get("data"), str):
                images.append(inner["data"])
        for key, value in node.items():
            if key not in ("inline_data", "inlineData") and not (key == "data" and isinstance(value, str)):
                _walk(value, images, texts)
    elif isinstance(node, list):
        for item in node:
            _walk(item, images, texts)


def extract(response):
    """(image bytes or None, list of text the model returned). The last image is the final one."""
    steps = response.get("steps") if isinstance(response, dict) else None
    images, texts = [], []
    if isinstance(steps, list):
        outputs = [s for s in steps if isinstance(s, dict) and s.get("type") == "model_output"]
        _walk(outputs or steps, images, texts)
    if not images:                     # look through the whole response instead
        all_images, all_texts = [], []
        _walk(response, all_images, all_texts)
        images, texts = all_images, texts or all_texts
    return (base64.b64decode(images[-1]) if images else None), texts


def generate(api_key, prompt, aspect=None, size="1K", image_bytes=None, image_mime="image/png", timeout=300,
             images=None, model=NB21, see_through=False):
    """Make a picture, from the prompt and any pictures given (the one to edit, then reference pictures).
    images = [(bytes, mime type), ...]; image_bytes is the older way to give one. Returns the picture's bytes;
    raises CloudError."""
    parts = [{"type": "text", "text": prompt}]
    pictures = list(images or []) + ([(image_bytes, image_mime)] if image_bytes else [])
    for data, mime in pictures:
        parts.append({"type": "image", "mime_type": mime, "data": base64.b64encode(data).decode("ascii")})
    # Nano Banana 2.1 only returns JPEG ("image/png" is refused); the app re-saves it as PNG or JPEG.
    response_format = {"type": "image", "mime_type": "image/jpeg", "image_size": size}
    if model == NB3:          # lossless; it may choose a see-through background itself, so it's always told which
        response_format.update(mime_type="image/png", background="transparent" if see_through else "opaque")
    if aspect:
        response_format["aspect_ratio"] = aspect
    return _picture(post(api_key, {"model": model, "input": parts, "response_format": response_format}, timeout))


def _image_part(packed, role=None):
    data, mime = packed
    part = {"type": "image", "mime_type": mime, "data": base64.b64encode(data).decode("ascii")}
    if role:
        part["annotations"] = [{"type": "image_metadata", "reference_type": role}]
    return part


def paint(api_key, prompt, picture, mask, size, timeout=300):
    """Nano Banana 3: change only the white part of mask. picture and mask are (bytes, mime type) of the same width
    and height; the mask must be a PNG. Returns the whole picture's bytes; raises CloudError."""
    text = ("Edit only the masked area, matching the light, perspective and style around it. "
            f"What should be there: {prompt}")
    body = {"model": NB3, "input": [_image_part(picture, "base_image"), _image_part(mask, "mask"),
                                    {"type": "text", "text": text}],
            "response_modalities": ["text", "image"],
            "response_format": {"type": "image", "mime_type": "image/png", "image_size": size}}
    return _picture(post(api_key, body, timeout))


def upscale(api_key, picture, size, timeout=600):
    """Nano Banana 3: a bigger copy of a picture given as (bytes, mime type). This takes no prompt or shape."""
    body = {"model": NB3, "input": [_image_part(picture)],
            "generation_config": {"image_config": {"task": "upscale"}},
            "response_format": {"type": "image", "mime_type": "image/png", "image_size": size}}
    return _picture(post(api_key, body, timeout))


def _picture(data):
    """The picture in a reply, or a CloudError with whatever Google said instead."""
    picture, texts = extract(data)
    if picture is None:
        said = " ".join(t.strip() for t in texts if t.strip())
        raise CloudError("Google returned no picture" + (f". It said: {said[:600]}" if said else
                         ". The prompt may have been blocked by Google's content rules."))
    return picture


def post(api_key, body, timeout=300):
    """Send one Interactions API request; returns the JSON reply or raises CloudError in plain words."""
    return json.loads(_send(api_key, API_URL, body, timeout=timeout).decode("utf-8"))


class _KeepKeyHome(urllib.request.HTTPRedirectHandler):
    """Follow redirects (video downloads may have one), but never send the API key to another server."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            new.remove_header("X-goog-api-key")
        return new


def _send(api_key, url, body=None, method=None, timeout=300):
    """One request to Google; returns the reply's bytes or raises CloudError in plain words."""
    request = urllib.request.Request(
        url, data=None if body is None else json.dumps(body).encode("utf-8"),
        method=method or ("GET" if body is None else "POST"),
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json", "Api-Revision": API_REVISION})
    try:
        with urllib.request.build_opener(_KeepKeyHome()).open(request, timeout=timeout) as reply:
            return reply.read()
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        if e.code == 429 and "free tier" in detail.lower():
            raise CloudError("Your API key is on Google's free tier, which can't make images (0 per day). "
                             "Turn on billing for the key's Google Cloud project: open "
                             "https://aistudio.google.com/apikey, find the key's project and choose "
                             "\"Set up billing\". Then try again; the same key keeps working.") from None
        hint = {400: "The request was refused", 401: "The API key was not accepted",
                403: "The API key isn't allowed to use this model (is billing enabled?)",
                429: "Too many requests or no remaining quota"}.get(e.code, "Google returned an error")
        raise CloudError(f"{hint} (HTTP {e.code}).{(' ' + detail) if detail else ''}") from None
    except urllib.error.URLError as e:
        raise CloudError(f"Couldn't reach Google: {e.reason}. Check the internet connection.") from None
    except TimeoutError:
        raise CloudError("Google took too long to answer. Try again.") from None


# ---------------- video (Gemini Omni Flash) ----------------

def video_price(secs):
    return secs * VIDEO_USD_PER_SECOND


def _find_video(node):
    """The last video block in a reply: {"data": base64} or {"uri": ...}."""
    found = None
    if isinstance(node, dict):
        if node.get("type") == "video" and (node.get("data") or node.get("uri")):
            return node
        node = list(node.values())
    if isinstance(node, list):
        for item in node:
            found = _find_video(item) or found
    return found


def generate_video(api_key, prompt, image_bytes, aspect, secs, image_mime="image/jpeg", timeout=900,
                   cancelled=lambda: False, say=lambda msg: None):
    """A 720p clip with sound that starts from a picture. Returns the .mp4's bytes (None if cancelled);
    raises CloudError. Bigger clips don't fit in the reply, so Google holds the file and it's downloaded here,
    then Google's stored copies are deleted."""
    body = {"model": VIDEO_MODEL,
            "input": [{"type": "image", "mime_type": image_mime, "data": base64.b64encode(image_bytes).decode("ascii")},
                      {"type": "text", "text": prompt}],
            "generation_config": {"video_config": {"task": "image_to_video"}},
            "response_format": {"type": "video", "aspect_ratio": aspect, "resolution": "720p",
                                "duration": f"{secs}s", "delivery": "uri"}}
    until = time.time() + timeout
    reply = post(api_key, body, timeout)
    steps = reply.get("steps") if isinstance(reply, dict) else None
    outputs = [s for s in steps or [] if isinstance(s, dict) and s.get("type") == "model_output"]
    video = _find_video(outputs)
    base = API_URL.rsplit("/", 1)[0]
    file_url = None
    try:
        if not video:
            said = " ".join(t.strip() for t in extract({"steps": outputs})[1] if t.strip()) if outputs else ""
            raise CloudError("Google returned no video" + (f". It said: {said[:600]}" if said else
                             ". The picture or the motion may have been blocked by Google's content rules."))
        if video.get("data"):
            return None if cancelled() else base64.b64decode(video["data"])
        m = re.search(r"files/([A-Za-z0-9_-]+)", video["uri"])
        if not m:
            raise CloudError("Google's reply had no video file in it.")
        file_url = f"{base}/files/{m.group(1)}"          # built here, so the key only goes to Google's API
        say("Google made the video; waiting for the file...")
        while True:
            if cancelled():
                return None
            info = json.loads(_send(api_key, file_url, timeout=60).decode("utf-8"))
            state = (info.get("file") or info).get("state")
            if state == "ACTIVE":
                break
            if state == "FAILED":
                raise CloudError("Google couldn't finish the video file.")
            if time.time() > until:
                raise CloudError("Google took too long to finish the video file. Try again.")
            time.sleep(3)
        say("Downloading the video...")
        return _send(api_key, file_url + ":download?alt=media", timeout=300)
    finally:
        stored = reply.get("id") if isinstance(reply, dict) else None
        for url in (file_url, f"{API_URL}/{stored}" if stored else None):
            if url:
                try:
                    _send(api_key, url, method="DELETE", timeout=20)
                except CloudError:
                    pass                                   # Google deletes them itself later
