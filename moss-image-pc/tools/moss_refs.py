"""Reference pictures: photos a model looks at while it makes a picture ("the woman from picture 1 riding the bicycle
from picture 2"). The engine gets resized copies, so big camera photos don't run the graphics card out of memory, and
photos taken sideways on a phone come out the right way up."""
import io
from pathlib import Path

from PIL import Image, ImageOps

PICTURE_TYPES = [("Pictures", "*.png *.jpg *.jpeg *.webp *.bmp"), ("All files", "*.*")]
MOST = 6                          # reference pictures anyone can add (each model has its own limit, up to this)


def limits(profile):
    """The model's reference limits: dict(max, each, total, power), or None if it can't use reference pictures.
    each/total are pixels per picture and for all of them; power is how fast drawing slows as they add up."""
    return profile.get("refs")


def upright_size(path):
    """(w, h) of a picture as it should be shown (phone photos can be stored sideways with a turn-me tag)."""
    with Image.open(path) as im:
        w, h = im.size
        try:
            if im.getexif().get(0x0112) in (5, 6, 7, 8):
                w, h = h, w
        except Exception:
            pass
    return w, h


def plan(sizes, profile, count=None):
    """Sizes to hand the engine for pictures of these sizes: each within the model's per-picture and shared
    budgets, never enlarged, in the model's multiple of 16 or 32. count = how many share the budget."""
    r, a = limits(profile), profile["align"]
    each = min(r["each"], r["total"] / max(1, count or len(sizes)))
    out = []
    for w, h in sizes:
        k = min(1.0, (each / (w * h)) ** 0.5)
        out.append((max(a, int(w * k) // a * a), max(a, int(h * k) // a * a)))
    return out


def pixels(paths, profile, extra=0):
    """Pixels of all the resized references (for time and memory estimates). extra = pictures not listed here that
    share the budget (the picture being edited)."""
    if not paths or not limits(profile):
        return 0
    sizes = []
    for p in paths:
        try:
            sizes.append(upright_size(p))
        except Exception:
            pass
    return sum(w * h for w, h in plan(sizes, profile, len(sizes) + extra))


def see_through(im):
    """Whether an open picture really has see-through parts."""
    if im.mode not in ("RGBA", "LA", "PA") and "transparency" not in im.info:
        return False
    return im.convert("RGBA").getchannel("A").getextrema()[0] < 255


def flatten(im, checks=False):
    """The picture in RGB. See-through parts become white (not black), or a light checkerboard for showing."""
    if im.mode not in ("RGBA", "LA", "PA", "P"):
        return im.convert("RGB")
    im = im.convert("RGBA")
    flat = Image.new("RGB", im.size, (255, 255, 255))
    if checks and im.getchannel("A").getextrema()[0] < 255:
        n = max(4, min(im.size) // 40)
        small = Image.new("L", (im.width // n + 1, im.height // n + 1))
        small.putdata([255 if (x + y) % 2 else 205 for y in range(small.height) for x in range(small.width)])
        flat = small.resize((small.width * n, small.height * n), Image.Resampling.NEAREST).crop(
            (0, 0, *im.size)).convert("RGB")
    flat.paste(im, mask=im.getchannel("A"))
    return flat


def shown(im, box):
    """A small RGB copy of an open picture for showing on screen, with a checkerboard where it's see-through."""
    if im.mode not in ("RGB", "RGBA", "L"):              # palette and 16-bit pictures don't shrink well as they are
        im = im.convert("RGBA" if see_through(im) else "RGB")
    im.thumbnail(box, Image.Resampling.LANCZOS)
    return flatten(im, checks=True)


def load(path):
    """The picture, upright and in RGB."""
    with Image.open(path) as im:
        return flatten(ImageOps.exif_transpose(im))


def thumbnail(path, box):
    """A small upright copy for showing (quick even for big camera photos)."""
    with Image.open(path) as im:
        im.draft("RGB", (box[0] * 2, box[1] * 2))       # JPEGs decode at a fraction of full size
        im = ImageOps.exif_transpose(im)
        im.thumbnail(box, Image.Resampling.LANCZOS)
        return im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")


def prepare(paths, profile, folder, extra=0):
    """Resized PNG copies in folder, in the same order. Returns their paths."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    pics = [load(p) for p in paths]
    out = []
    for i, (im, size) in enumerate(zip(pics, plan([im.size for im in pics], profile, len(pics) + extra)), 1):
        if im.size != size:
            im = im.resize(size, Image.Resampling.LANCZOS)
        dest = folder / f"reference{i}.png"
        im.save(dest, "PNG", compress_level=1)
        out.append(dest)
    return out


def jpeg_bytes(path, profile, count):
    """A reference for a cloud model: resized to its budget and sent as a JPEG (much smaller to upload)."""
    im = load(path)
    size = plan([im.size], profile, count)[0]
    if im.size != size:
        im = im.resize(size, Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def slowdown(w, h, ref_px, profile):
    """How many times longer each drawing step takes with references (the model attends to all of them)."""
    r = limits(profile)
    if not ref_px or not r:
        return 1.0
    return ((w * h + ref_px) / (w * h)) ** r.get("power", 1.7)
