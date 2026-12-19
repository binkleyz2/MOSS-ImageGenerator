"""Picture work around Nano Banana 3's extra tools: changing only a painted area, and bigger copies.

moss_cloud sends the requests; this prepares the pictures Google gets and puts the answers back together.
"""
import io
import math
from pathlib import Path

from PIL import Image, ImageFilter

import moss_cloud as C
import moss_meta as M
import moss_refs as R

SEND_MAX = 12_000_000             # bytes of picture per request (Google takes about 14 MB)
UPSCALE_MAX_PIXELS = 75_000_000   # a little over Google's largest size (8192 x 8192); bigger copies are refused
NAME = "Nano Banana 3 (Google cloud)"


def packed(im):
    """(bytes, mime type) of a picture to send: lossless, or a fine JPEG/WebP when that would be too big.
    None of the file's details (prompt, author, place) go along."""
    im = im.copy()
    im.info = {}
    clear = im.mode == "RGBA"
    for fmt, mime, options in (("PNG", "image/png", {}),
                               ("WEBP", "image/webp", dict(quality=92)) if clear else
                               ("JPEG", "image/jpeg", dict(quality=95))):
        buf = io.BytesIO()
        im.save(buf, fmt, **options)
        if buf.tell() <= SEND_MAX:
            break
    return buf.getvalue(), mime


# ---------------- changing a painted area ----------------

def paint(api_key, prompt, src, mask):
    """Have Google change only the painted (white) part of a picture. Returns the picture at src's own size; the
    caller puts the original's pixels back outside the paint. Google wants certain shapes and sizes, so the
    picture is fitted into one, with a blurred border where the shapes differ, and cut back out afterwards."""
    with Image.open(src) as im:
        picture = R.flatten(im)
    with Image.open(mask) as m:
        painted = m.convert("L")
    w, h = picture.size
    if painted.size != (w, h):
        painted = painted.resize((w, h), Image.Resampling.BILINEAR)
    _aspect, size, canvas, (x, y, fw, fh) = C.paint_plan(w, h)
    base = picture.resize(canvas, Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(24))
    base.paste(picture.resize((fw, fh), Image.Resampling.LANCZOS), (x, y))
    area = Image.new("L", canvas, 0)
    area.paste(painted.resize((fw, fh), Image.Resampling.BOX).point(lambda v: 255 if v >= 64 else 0), (x, y))
    if not area.getbbox():
        raise C.CloudError("The painted area is too small. Paint a bit more around it.")
    data = C.paint(api_key, prompt, packed(base), packed(area), size)
    with Image.open(io.BytesIO(data)) as im:
        made = R.flatten(im)
    if abs(math.log((made.width / made.height) / (canvas[0] / canvas[1]))) > 0.03:
        raise C.CloudError(f"Google returned a different shape ({made.width} x {made.height}), so the change can't be "
                           "lined up with the picture. Try again, or use a model on this computer.")
    if made.size != canvas:
        made = made.resize(canvas, Image.Resampling.LANCZOS)
    return made.crop((x, y, x + fw, y + fh)).resize((w, h), Image.Resampling.LANCZOS)


# ---------------- bigger copies ----------------

def upscale_size(w, h, factor):
    """The size to ask Google for ("2K", "4K" or "8K") for a factor-times copy of w x h; raises ValueError when
    it's too big. Google enlarges small pictures 4 times at "4K" and bigger ones 2 times, and makes "8K" only
    from pictures of about 2K."""
    if w * h * factor ** 2 > UPSCALE_MAX_PIXELS:
        raise ValueError(f"A {factor}x copy would be {w * h * factor ** 2 / 1e6:.0f} megapixels; Google makes up to "
                         "about 67. " + ("Try 2x." if factor > 2 else "Use a smaller picture."))
    if min(w, h) < 16 or max(w, h) > 8 * min(w, h):
        raise ValueError("Google can't enlarge a picture this long and narrow.")
    small = math.ceil(w / 32) * math.ceil(h / 32) <= 2048 and max(w, h) < 4096
    if small:
        return "2K" if factor == 2 and w * h <= 1_200_000 else "4K"
    return "4K" if factor == 2 and w * h <= 4_600_000 else "8K"


def picture_size(src):
    with Image.open(src) as im:
        return im.size


def upscale_price(src, factor):
    """What Google charges at most for a factor-times copy; raises ValueError when it can't be made."""
    return C.PRICE_USD[upscale_size(*picture_size(src), factor)]


def upscale_picture(api_key, src, factor, say):
    """Make a bigger copy of a picture with Google. Returns the new file, saved next to the original."""
    src = Path(src)
    with Image.open(src) as im:
        clear = R.see_through(im)
        picture = im.convert("RGBA" if clear else "RGB")
    w, h = picture.size
    size = upscale_size(w, h, factor)
    say(f"Waiting for Google to make a bigger copy of {src.name} (big ones can take a few minutes)...")
    data = C.upscale(api_key, packed(picture), size)
    out = src.with_name(f"{src.stem}_x{factor}_google{src.suffix}")
    tmp = src.with_name(f"{src.stem}.google.tmp.png")
    target = (w * factor, h * factor)
    try:
        with Image.open(io.BytesIO(data)) as im:
            big = im.convert("RGBA" if clear else "RGB")
        if big.width >= target[0] * 0.98 and big.height >= target[1] * 0.98:
            if big.size != target:
                big = big.resize(target, Image.Resampling.LANCZOS)
        big.save(tmp, "PNG", compress_level=1)
        meta = M.read(src)
        meta["settings"] = (meta.get("settings", "") + f"; upscaled to {big.width}x{big.height} with {NAME}").lstrip("; ")
        meta["title"] = (meta.get("title") or src.stem) + f" ({big.width / w:.2g}x)"
        say("Saving...")
        M.write(out, meta, source=tmp)
    finally:
        tmp.unlink(missing_ok=True)
    return out
