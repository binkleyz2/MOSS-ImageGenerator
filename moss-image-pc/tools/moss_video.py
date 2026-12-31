"""Animate a picture: a short video clip that starts from one picture, made by Wan 2.2 (image to video) through
the same image engine (stable-diffusion.cpp's vid_gen mode).

Each clip is saved as an .mp4 in the output folder with a still from the middle of it next to it (same name, .jpg).
The still carries the details (prompt, settings) like any picture, so the gallery, phones and the picture wall
show it; wherever a still has a video next to it, opening it plays the video.

Measured on an RTX 4070 Ti SUPER (16 GB), 480 x 832, 5 seconds: Fast (4 steps with the Lightning add-on) about
3 minutes, Best (30 steps) about 22 minutes. Making clips here needs an NVIDIA card: on other graphics a clip
takes hours. The Cloud choice has Google's Gemini Omni Flash make the clip instead (720p, with sound), on any
computer, billed to the user's own Gemini API key.
"""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps

import moss_cloud as C
import moss_meta as M
import moss_platform as P
import moss_refs as R
import moss_updates as U


def G():
    return sys.modules.get("moss_gui") or sys.modules["__main__"]


WAN = "video/wan/"
HIGH, LOW = WAN + "Wan2.2-I2V-A14B-HighNoise-Q5_K_M.gguf", WAN + "Wan2.2-I2V-A14B-LowNoise-Q5_K_M.gguf"
VAE, TEXT = WAN + "wan_2.1_vae.safetensors", WAN + "umt5-xxl-encoder-Q8_0.gguf"
LORA_DIR = WAN + "loras"
LORA_HIGH, LORA_LOW = LORA_DIR + "/wan22-i2v-lightning-high.safetensors", LORA_DIR + "/wan22-i2v-lightning-low.safetensors"
# models\ path -> Hugging Face path; downloads are checked against Hugging Face's size and SHA-256
SOURCES = {
    HIGH: "QuantStack/Wan2.2-I2V-A14B-GGUF/resolve/main/HighNoise/Wan2.2-I2V-A14B-HighNoise-Q5_K_M.gguf",
    LOW: "QuantStack/Wan2.2-I2V-A14B-GGUF/resolve/main/LowNoise/Wan2.2-I2V-A14B-LowNoise-Q5_K_M.gguf",
    VAE: "Comfy-Org/Wan-2.2/resolve/main/split_files/vae/wan_2.1_vae.safetensors",
    TEXT: "city96/umt5-xxl-encoder-gguf/resolve/main/umt5-xxl-encoder-Q8_0.gguf",
    LORA_HIGH: "lightx2v/Wan2.2-Lightning/resolve/main/Wan2.2-I2V-A14B-4steps-lora-rank64-Seko-V1/high_noise_model.safetensors",
    LORA_LOW: "lightx2v/Wan2.2-Lightning/resolve/main/Wan2.2-I2V-A14B-4steps-lora-rank64-Seko-V1/low_noise_model.safetensors",
}
DOWNLOAD_TEXT = "about 30 GB"
LICENSE = "Apache-2.0 (Wan 2.2 and the Lightning add-on)"
# FFmpeg turns the engine's frames into an .mp4 that phones play, and takes the still. It comes from the
# imageio-ffmpeg package on PyPI (a single ffmpeg program in a zip, with a published SHA-256).
FFMPEG_PACKAGE = ("imageio-ffmpeg", "0.8.2")
FFMPEG_WHEEL = {"win": "win_amd64", "mac": "macosx_12_0_arm64"}

FPS = 16
LENGTHS = {"3 seconds": 49, "5 seconds": 81}            # frames (4n + 1); Wan 2.2 is trained on 81
DEFAULT_LENGTH = "5 seconds"
AREA = 480 * 832                                         # Wan 2.2's 480p size; any shape with about this many pixels
# Wan's usual negative prompt (in Chinese, as trained): oversaturated, static, blurry, subtitles, worst quality,
# JPEG artifacts, deformed hands and faces, extra fingers, still frame, cluttered background, walking backwards...
NEGATIVE = ("色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，丑陋的，"
            "残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，静止不动的画面，杂乱的背景，"
            "三条腿，背景人很多，倒着走")
# steps: low-noise steps (the engine's --steps); high: high-noise steps before them.
# step_secs: seconds per step for 81 frames at 480 x 832 on the reference PC; base: loading and finishing
QUALITIES = {
    "fast": dict(name="Fast", label="Fast (about 3 minutes)", steps=2, high=2, cfg=1.0, loras=True,
                 step_secs=34.0, base=42.0,
                 note="4 steps with the Lightning add-on. Sharp and true to the picture; gentle motion."),
    "best": dict(name="Best", label="Best (about 25 minutes)", steps=20, high=10, cfg=3.5, loras=False,
                 step_secs=42.0, base=60.0,
                 note="30 full steps. More movement and follows the prompt more closely; about 7 times slower."),
    "cloud": dict(name="Cloud", label="Cloud (Google)", steps=0, high=0, cfg=0, loras=False, cloud=True,
                  note="Made by Google's Gemini Omni 1.2 Flash, in 720p with sound. Doesn't use this computer's "
                       "graphics card. Your picture and motion text go to Google."),
}
DEFAULT_QUALITY = "fast"
DEFAULT_MOTION = "Gentle natural motion; the camera slowly pushes in."
PREFIX = "wanvideo"
CLOUD_PREFIX = "omnivideo"
CLOUD_TIME = "about a minute or less, depending on Google"
VIDEO_TYPES = (".mp4", ".webm")
_download_lock = threading.Lock()                      # one download at a time


def profile(quality):
    q = QUALITIES[quality]
    if q.get("cloud"):
        return dict(name="Gemini Omni 1.2 Flash video (Google cloud)", prefix=CLOUD_PREFIX,
                    license="Google Gemini API terms", exact_tokens=False)
    return dict(name=f"Wan 2.2 video ({q['name']})", prefix=PREFIX, license=LICENSE, exact_tokens=False)


def is_cloud(quality):
    return bool(QUALITIES[quality].get("cloud"))


def length_secs(length):
    return round((LENGTHS[length] - 1) / FPS)


def model_name(key):
    """The name to show for a queued request's model key ('video:fast' and the like)."""
    if isinstance(key, str) and key.startswith("video:") and key[6:] in QUALITIES:
        return profile(key[6:])["name"]
    return None


# ---------------- files ----------------
def ffmpeg_path(root):
    """FFmpeg for video: the one this app downloaded, one named by SD_FFMPEG_PATH, or one on the PATH."""
    own = root / "ffmpeg" / P.exe("ffmpeg")
    if own.exists():
        return own
    named = os.environ.get("SD_FFMPEG_PATH")
    if named and Path(named).is_file():
        return Path(named)
    found = shutil.which("ffmpeg")
    return Path(found) if found else None


def needed(quality=None):
    if quality and is_cloud(quality):
        return []
    files = [HIGH, LOW, VAE, TEXT]
    if quality is None or QUALITIES[quality]["loras"]:
        files += [LORA_HIGH, LORA_LOW]
    return files


def missing(root, quality=None):
    """What still has to be downloaded: models\\ paths, plus "ffmpeg". Cloud clips need nothing (without FFmpeg,
    their still is the first frame)."""
    if quality and is_cloud(quality):
        return []
    gone = [rel for rel in needed(quality) if not (root / "models" / rel).exists()]
    if not ffmpeg_path(root):
        gone.append("ffmpeg")
    return gone


def unsupported(root):
    """Why this computer can't make videos, or ''."""
    kind = P.engine_kind(root)
    if kind == "metal":
        return "Videos aren't available on a Mac yet."
    if kind != "nvidia":
        return ("Videos need an NVIDIA graphics card: on " + P.KIND_NAMES.get(kind, "this computer's graphics") +
                " a 5-second clip would take hours.")
    return ""


def problem(root, quality):
    """Why a clip can't be made now ('' when it can)."""
    if is_cloud(quality):
        return ""                                        # the API key is checked when it starts
    why = unsupported(root)
    if why:
        return why
    if missing(root, quality):
        return f"The video files aren't downloaded yet ({DOWNLOAD_TEXT}). Click Get the video files first."
    return ""


def _ffmpeg_wheel():
    """(url, size, sha256) of the FFmpeg package for this computer, from PyPI."""
    name, version = FFMPEG_PACKAGE
    tag = FFMPEG_WHEEL["win" if P.IS_WIN else "mac"]
    with urllib.request.urlopen(U._request(f"https://pypi.org/pypi/{name}/{version}/json"), timeout=30) as r:
        info = json.load(r)
    for f in info["urls"]:
        if f["packagetype"] == "bdist_wheel" and f["filename"].endswith(f"-{tag}.whl"):
            return f["url"], f["size"], f["digests"]["sha256"]
    raise IOError("FFmpeg for this computer isn't on PyPI.")


def get_ffmpeg(root, say):
    url, size, sha = _ffmpeg_wheel()
    folder = root / "ffmpeg"
    folder.mkdir(parents=True, exist_ok=True)
    wheel = folder / "imageio_ffmpeg.whl"
    U._download(url, wheel, size, sha, say, "FFmpeg")
    try:
        with zipfile.ZipFile(wheel) as z:
            inside = [n for n in z.namelist() if re.match(r"imageio_ffmpeg/binaries/ffmpeg[^/]*$", n)]
            if not inside:
                raise IOError("the FFmpeg package has no ffmpeg program in it")
            tmp = folder / (P.exe("ffmpeg") + ".part")
            with z.open(inside[0]) as src, open(tmp, "wb") as out:
                shutil.copyfileobj(src, out)
            if not P.IS_WIN:
                tmp.chmod(0o755)
            tmp.replace(folder / P.exe("ffmpeg"))
    finally:
        wheel.unlink(missing_ok=True)


def download(root, say):
    """Download whatever is missing, one file at a time, each checked by size and SHA-256. Worker thread."""
    if not _download_lock.acquire(blocking=False):
        raise RuntimeError("The video files are already being downloaded.")
    try:
        todo = missing(root)
        for i, rel in enumerate(todo, 1):
            label = f"{'FFmpeg' if rel == 'ffmpeg' else Path(rel).name} ({i} of {len(todo)})"
            if rel == "ffmpeg":
                get_ffmpeg(root, lambda m, label=label: say(m.replace("FFmpeg", label, 1)))
                continue
            size, sha = U.remote_model_info(SOURCES[rel])
            if not size:
                raise IOError(f"Hugging Face didn't say how big {Path(rel).name} is; try again later.")
            dest = root / "models" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            U._download(U.HF + SOURCES[rel], dest, size, sha, say, label)
        say("The video files are ready.")
    finally:
        _download_lock.release()


def downloading():
    return _download_lock.locked()


# ---------------- sizes and time ----------------
def size_for(w, h):
    """The clip's size for a picture of w x h: the same shape (between 1:2.2 and 2.2:1), about AREA pixels, in
    multiples of 16."""
    r = max(1 / 2.2, min(2.2, w / h))
    width = max(256, round((AREA * r) ** 0.5 / 16) * 16)
    height = max(256, round((AREA / r) ** 0.5 / 16) * 16)
    return width, height


def cloud_size(w, h):
    """Google makes wide (16:9) or tall (9:16) clips only; the picture is trimmed to whichever is closer."""
    return (1280, 720) if w >= h else (720, 1280)


def picture_size(path):
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        return im.size


def base_secs(quality, frames, w, h):
    q = QUALITIES[quality]
    scale = (frames / 81) * ((w * h) / AREA) ** 1.15
    return q["base"] + (q["steps"] + q["high"]) * q["step_secs"] * scale


def estimate_secs(settings, quality, frames, w, h):
    return base_secs(quality, frames, w, h) * (settings.get("video_speed", {}).get(quality) or 1.0)


def estimate_text(settings, quality, frames, w, h):
    if is_cloud(quality):
        return CLOUD_TIME
    secs = estimate_secs(settings, quality, frames, w, h)
    if secs >= 5400:
        return f"about {secs / 3600:.1f} hours"
    return f"about {max(1, round(secs / 60))} minute{'s' if round(secs / 60) > 1 else ''}"


def learn(settings, job):
    """Remember how fast this computer makes clips (a running average)."""
    secs = job.get("engine_secs")
    if not secs:
        return
    quality = job["quality"]
    ratio = secs / base_secs(quality, job["frames"], job["w"], job["h"])
    speeds = settings.setdefault("video_speed", {})
    old = speeds.get(quality)
    speeds[quality] = round(max(0.05, min(1000.0, ratio if not old else old * 0.6 + ratio * 0.4)), 3)


def memory_need(root):
    """(GB a clip usually needs, GB the computer can promise now or None)."""
    files = sum((root / "models" / rel).stat().st_size for rel in needed() if (root / "models" / rel).exists())
    return files / 2**30 * 1.05 + 6, P.memory_free_gb()[1]


def memory_warning(root):
    need, commit = memory_need(root)
    if commit is None or commit >= need:
        return ""
    return (f"{'Windows can only promise programs' if P.IS_WIN else 'Only about'} {commit:.0f} GB more memory right "
            f"now, and a video usually needs about {need:.0f} GB, so it may fail")


# ---------------- making a clip ----------------
def video_for(path):
    """The video a still belongs to (same name, .mp4 or .webm), or None."""
    path = Path(path)
    if path.suffix.lower() != ".jpg":
        return None
    for ext in VIDEO_TYPES:
        v = path.with_suffix(ext)
        if v.exists():
            return v
    return None


def make_spec(app, src, motion, length=DEFAULT_LENGTH, quality=DEFAULT_QUALITY, label="", seed="random"):
    """A request for the queue (see moss_gui.Studio.launch)."""
    gm = G()
    motion = gm.tidy_prompt(motion or "") or DEFAULT_MOTION
    out_dir = Path(app.out_dir.get().strip() or gm.DEFAULT_OUT)
    w, h = (cloud_size if is_cloud(quality) else size_for)(*picture_size(src))
    return dict(video=True, model=f"video:{quality}", quality=quality, frames=LENGTHS[length], length=length,
                edit_src=str(src), prompt=motion, w=w, h=h, seed=seed, out_dir=str(out_dir), editing=False,
                mask=None, refs=[], label=label or f"Video: {motion[:40]}", save_txt=app.save_txt.get(),
                authors=app.authors.get().strip(), copyright=app.copyright.get().strip(),
                tags=M.split_tags(app.tags.get()), text_check=False)


def start_frame(src, w, h, dest):
    """The picture, cropped to the clip's shape from the middle and resized, as the first frame."""
    with Image.open(src) as im:
        im = R.flatten(ImageOps.exif_transpose(im))
        im = ImageOps.fit(im, (w, h), Image.Resampling.LANCZOS)
        im.info = {}                                     # no details from the picture's file go along
        im.save(dest, quality=95)                        # (quality is for JPEG; PNG ignores it)


def launch(app, spec, interactive=True):
    """Start one clip. Returns True if it started (the window's launch() hands video requests here)."""
    gm = G()
    root = gm.ROOT
    quality = spec["quality"]
    if is_cloud(quality):
        return launch_cloud(app, spec, interactive)
    why = problem(root, quality)
    if not why and not Path(spec["edit_src"]).exists():
        why = "The picture to animate is gone."
    if why:
        return app.launch_failed(spec, why, interactive)
    if interactive:
        warn = memory_warning(root)
        if warn and not gm.messagebox.askyesno("Low memory", warn + ".\n\nRestarting Windows usually helps if it "
                                               "has been running for days.\n\nTry anyway?"):
            return False
    try:
        Path(spec["out_dir"]).mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return app.launch_failed(spec, f"Can't use the output folder: {e}", interactive)
    q = QUALITIES[quality]
    w, h, frames = spec["w"], spec["h"], spec["frames"]
    seed = random.randint(0, 2**30 - 1) if spec["seed"] == "random" else int(spec["seed"])
    when = datetime.now()
    secs = round((frames - 1) / FPS)
    final = Path(spec["out_dir"]) / f"{PREFIX}_{when:%Y-%m-%d_%H-%M-%S}_{w}x{h}_{secs}s_seed{seed}.mp4"
    src_name = Path(spec["edit_src"]).name
    prof = profile(quality)
    settings = (f"{w}x{h}, seed {seed}, {frames} frames at {FPS} fps ({secs} s), steps {q['high']}+{q['steps']}, "
                f"cfg {q['cfg']}, model {prof['name']}, animated from {src_name}" + gm.X.adult_mark(spec))
    meta = dict(title="Video: " + gm.auto_title(spec["prompt"]), subject=f"Animated from {src_name}",
                comment=spec["prompt"], authors=spec["authors"], copyright=spec["copyright"], tags=spec["tags"],
                software=gm.SOFTWARE, date_taken=when.strftime("%Y:%m:%d %H:%M:%S"), settings=settings)
    job = dict(video=True, quality=quality, frames=frames, prompt=spec["prompt"], w=w, h=h, seed=seed, final=final,
               raw=final.with_name(final.stem + ".engine.mp4"), meta=meta, profile=prof, model=spec["model"],
               spec=spec, cancelled=False, when=when, save_txt=spec["save_txt"], edit_src=src_name,
               total_steps=q["steps"] + q["high"], shape="", tier="")
    job["ref_dir"] = Path(tempfile.mkdtemp(prefix="moss-video-"))
    first = job["ref_dir"] / "first.png"
    try:
        start_frame(spec["edit_src"], w, h, first)
    except Exception as e:
        shutil.rmtree(job["ref_dir"], ignore_errors=True)
        return app.launch_failed(spec, f"The picture couldn't be read: {e}", interactive)
    models = root / "models"
    prompt = spec["prompt"]
    cmd = [str(gm.SD_CLI), "-M", "vid_gen", "--diffusion-model", str(models / LOW),
           "--high-noise-diffusion-model", str(models / HIGH), "--vae", str(models / VAE), "--t5xxl", str(models / TEXT)]
    if q["loras"]:
        cmd += ["--lora-model-dir", str(models / LORA_DIR)]
        prompt += f"<lora:|high_noise|{Path(LORA_HIGH).stem}:1><lora:{Path(LORA_LOW).stem}:1>"
    else:
        cmd += ["-n", NEGATIVE]
    cmd += ["-p", prompt, "--cfg-scale", str(q["cfg"]), "--steps", str(q["steps"]), "--high-noise-steps", str(q["high"]),
            "--flow-shift", "5", "--video-frames", str(frames), "--fps", str(FPS), "--sampling-method", "euler",
            "-i", str(first), "-W", str(w), "-H", str(h), "-s", str(seed), *P.offload_args(root), "-o", str(job["raw"])]
    env = dict(os.environ, SD_FFMPEG_PATH=str(ffmpeg_path(root)))
    app.begin_ui(f"Starting a {secs}-second video, {w} x {h}, seed {seed}..." +
                 (f"  [{spec['label']}]" if spec.get("label") and spec.get("queued") else ""))
    try:
        job["t_engine"] = time.time()
        job["proc"] = subprocess.Popen(cmd, cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as e:
        shutil.rmtree(job["ref_dir"], ignore_errors=True)
        app.finish_ui()
        return app.launch_failed(spec, f"Could not start the image engine: {e}", interactive)
    app.job = job
    threading.Thread(target=app.run_job, args=(job,), daemon=True).start()
    return True


def cloud_ready(app, secs, parent=None):
    """Ask for the API key and, the first time, whether sending the picture and the price are fine."""
    gm = G()
    if not C.find_key(app.settings):
        app.edit_api_key()
        if not C.find_key(app.settings):
            return False
    if not app.settings.get("cloud_video_ok"):
        if not gm.messagebox.askokcancel(
                "Cloud video (Google)",
                f"This sends the picture and your motion text to Google, and each video is billed to your Gemini API "
                f"key (about ${C.video_price(secs):.2f} for {secs} seconds). Google still charges for a video that is "
                "cancelled after it starts.\n\nVideos from Google carry its invisible SynthID watermark. Continue? "
                "(You won't be asked again.)", parent=parent or app.root):
            return False
        app.settings["cloud_video_ok"] = True
    return True


def launch_cloud(app, spec, interactive=True):
    """Start one clip on Google's servers. Returns True if it started."""
    gm = G()
    secs = length_secs(spec["length"])
    if not Path(spec["edit_src"]).exists():
        return app.launch_failed(spec, "The picture to animate is gone.", interactive)
    if interactive and not cloud_ready(app, secs):
        return False
    api_key = C.find_key(app.settings)
    if not api_key:
        return app.launch_failed(spec, "Cloud videos need your Gemini API key.", interactive)
    if not app.settings.get("cloud_video_ok"):
        return app.launch_failed(spec, "Cloud videos haven't been confirmed in the window yet.", interactive)
    try:
        Path(spec["out_dir"]).mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return app.launch_failed(spec, f"Can't use the output folder: {e}", interactive)
    w, h, when, price = spec["w"], spec["h"], datetime.now(), C.video_price(secs)
    final = Path(spec["out_dir"]) / f"{CLOUD_PREFIX}_{when:%Y-%m-%d_%H-%M-%S}_{w}x{h}_{secs}s.mp4"
    src_name, prof = Path(spec["edit_src"]).name, profile(spec["quality"])
    settings = (f"{w}x{h}, {secs} s with sound, about ${price:.2f}, model {prof['name']}, animated from {src_name}"
                + gm.X.adult_mark(spec))
    meta = dict(title="Video: " + gm.auto_title(spec["prompt"]), subject=f"Animated from {src_name}",
                comment=spec["prompt"], authors=spec["authors"], copyright=spec["copyright"], tags=spec["tags"],
                software=gm.SOFTWARE, date_taken=when.strftime("%Y:%m:%d %H:%M:%S"), settings=settings)
    job = dict(video=True, cloud=True, quality=spec["quality"], frames=spec["frames"], secs=secs, price=price,
               prompt=spec["prompt"], w=w, h=h, seed="n/a", final=final,
               raw=final.with_name(final.stem + ".engine.mp4"), meta=meta, profile=prof, model=spec["model"],
               spec=spec, cancelled=False, when=when, save_txt=spec["save_txt"], edit_src=src_name, proc=None,
               api_key=api_key, shape="", tier="")
    job["ref_dir"] = Path(tempfile.mkdtemp(prefix="moss-video-"))
    job["first"] = job["ref_dir"] / "first.jpg"
    try:
        start_frame(spec["edit_src"], w * 3 // 2, h * 3 // 2, job["first"])      # 1080p: Google likes sharp pictures
    except Exception as e:
        shutil.rmtree(job["ref_dir"], ignore_errors=True)
        return app.launch_failed(spec, f"The picture couldn't be read: {e}", interactive)
    app.begin_ui(f"Sending the picture to Google for a {secs}-second video..." +
                 (f"  [{spec['label']}]" if spec.get("label") and spec.get("queued") else ""))
    app.job = job
    threading.Thread(target=app.run_job, args=(job,), daemon=True).start()
    return True


def run_cloud(app, job):
    """Worker thread for a cloud clip: ask Google, save the file, then finish it like a local clip."""
    def say(msg):
        if not job["cancelled"]:
            app.events.put(("status", msg))
    say(f"Waiting for Google to make the video ({CLOUD_TIME})...")
    files = error = None
    try:
        data = C.generate_video(job["api_key"], job["prompt"], job["first"].read_bytes(),
                                "16:9" if job["w"] > job["h"] else "9:16", job["secs"],
                                cancelled=lambda: job["cancelled"], say=say)
        if data and not job["cancelled"]:
            job["raw"].write_bytes(data)
            app.events.put(("saving", job))
            files = finish(job, say)
    except C.CloudError as e:
        error = str(e)
    except Exception as e:
        error = f"Google's video could not be saved: {e}"
    finally:
        shutil.rmtree(job["ref_dir"], ignore_errors=True)
    app.events.put(("done", (job, files, error)))


def on_line(app, job, line):
    """Progress from the engine. Wan 2.2 samples in two passes (high-noise, then low-noise), each counting its own
    steps; this shows them as one count. Returns True when the line was progress."""
    gm = G()
    m = gm.PROGRESS_RE.search(line)
    if not (m and ("it/s" in line or "s/it" in line)):
        if "vae" in line.lower() and "decode" in line.lower():
            app.status.configure(text="Finishing the video...")
        return False
    step, total = int(m.group(1)), int(m.group(2))
    if step < job.get("last_step", 0):                   # the second pass started
        job["done_steps"] = job.get("done_steps", 0) + job.get("last_total", 0)
    job["last_step"], job["last_total"] = step, total
    done = job.get("done_steps", 0) + step
    if app.progress.cget("mode") != "determinate":
        app.progress.stop()
        app.progress.configure(mode="determinate")
    app.progress["value"] = 100 * done / max(job["total_steps"], 1)
    app.status.configure(text=f"Animating: step {done} of {job['total_steps']}  ({m.group(3)} {m.group(4)})")
    return True


def finish(job, say):
    """Worker thread, after the engine made the clip: name it, take the still and write the details."""
    say("Saving the video...")
    final, raw = job["final"], job["raw"]
    raw.replace(final)
    still = final.with_suffix(".jpg")
    ff = ffmpeg_path(G().ROOT)
    middle = (job["frames"] - 1) / FPS / 2
    tmp = still.with_name(still.stem + ".tmp.jpg")
    if ff:
        subprocess.run([str(ff), "-y", "-loglevel", "error", "-ss", f"{middle:.2f}", "-i", str(final), "-frames:v",
                        "1", "-q:v", "2", str(tmp)], capture_output=True, timeout=120,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if not tmp.exists():                                 # fall back to the first frame
        with Image.open(job.get("first") or Path(job["ref_dir"]) / "first.png") as im:
            im.convert("RGB").save(tmp, "JPEG", quality=92)
    M.write(still, job["meta"], source=tmp, jpeg_quality=92)
    tmp.unlink(missing_ok=True)
    if job.get("save_txt"):
        lines = ["Motion prompt:", job["prompt"], "", f"Video: {final.name}", f"Still: {still.name}",
                 f"Model: {job['profile']['name']}", f"Animated from: {job['edit_src']}",
                 f"Size: {job['w']} x {job['h']}"]
        lines += ([f"Length: {job['secs']} seconds, with sound", f"Price: about ${job['price']:.2f}"]
                  if job.get("cloud") else [f"Frames: {job['frames']} at {FPS} fps", f"Seed: {job['seed']}"])
        lines.append(f"Made: {job['when']:%Y-%m-%d %H:%M:%S}")
        try:
            still.with_suffix(".txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        except OSError:
            pass
    return [still]


# ---------------- the Animate window ----------------
def open_dialog(app, picture):
    """Animate a picture: describe the motion, choose the length and quality, then make it now or queue it."""
    gm = G()
    tk, ttk, messagebox = gm.tk, gm.ttk, gm.messagebox
    root = gm.ROOT
    if not picture or not Path(picture).exists():
        messagebox.showinfo("Animate", "Show a picture first (make one, or open one from the Gallery).")
        return
    picture = Path(picture)
    if video_for(picture):
        messagebox.showinfo("Animate", "This is a still from a video. It will be animated as a picture: "
                                       "the new clip starts from this frame.")
    not_here = unsupported(root)                         # this computer can't; Google still can
    win, f = app.make_window("Animate a picture")
    try:
        with Image.open(picture) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((240, 240))
            photo = gm.ImageTk.PhotoImage(im)
    except Exception as e:
        win.destroy()
        messagebox.showerror("Animate", f"That picture couldn't be read: {e}")
        return
    full = picture_size(picture)
    top = ttk.Frame(f)
    top.pack(fill="x")
    pic = ttk.Label(top, image=photo)
    pic.image = photo
    pic.pack(side="left", anchor="n")
    side = ttk.Frame(top, padding=(12, 0, 0, 0))
    side.pack(side="left", fill="both", expand=True)
    ttk.Label(side, text=picture.name, style="Hint.TLabel").pack(anchor="w")
    ttk.Label(side, text="Describe the motion: what moves, and what the camera does. The picture itself is kept, "
                         "so there's no need to describe it again.", wraplength=420, justify="left").pack(anchor="w",
                                                                                                    pady=(6, 4))
    motion = app.make_text(side, height=5, width=56, wrap="word")
    motion.pack(fill="x")
    motion.insert("1.0", app.settings.get("video_motion") or "")
    row = ttk.Frame(side)
    row.pack(fill="x", pady=(4, 0))
    try:
        old = M.read(picture).get("comment", "")
    except Exception:
        old = ""

    def use_prompt():
        motion.delete("1.0", "end")
        motion.insert("1.0", old)
    b = ttk.Button(row, text="Start from the picture's prompt", command=use_prompt)
    b.pack(side="left")
    if not old:
        b.state(["disabled"])
    ttk.Label(row, text=f"Empty: \"{DEFAULT_MOTION}\"", style="Hint.TLabel").pack(side="left", padx=8)

    opts = ttk.Frame(f, padding=(0, 10, 0, 0))
    opts.pack(fill="x")
    length = tk.StringVar(value=app.settings.get("video_length") if app.settings.get("video_length") in LENGTHS
                          else DEFAULT_LENGTH)
    quality = tk.StringVar(value=app.settings.get("video_quality") if app.settings.get("video_quality") in QUALITIES
                           else DEFAULT_QUALITY)
    if not_here:
        quality.set("cloud")
    ttk.Label(opts, text="Length").grid(row=0, column=0, sticky="w")
    for i, name in enumerate(LENGTHS):
        ttk.Radiobutton(opts, text=name, value=name, variable=length).grid(row=0, column=1 + i, sticky="w", padx=(8, 0))
    ttk.Label(opts, text="Quality").grid(row=1, column=0, sticky="w", pady=(4, 0))
    for i, (key, q) in enumerate(QUALITIES.items()):
        b = ttk.Radiobutton(opts, text=q["name"], value=key, variable=quality)
        b.grid(row=1, column=1 + i, sticky="w", padx=(8, 0), pady=(4, 0))
        if not_here and not is_cloud(key):
            b.state(["disabled"])
    info = ttk.Label(f, text="", style="Hint.TLabel", wraplength=640, justify="left")
    info.pack(fill="x", pady=(8, 0))
    status = ttk.Label(f, text="", wraplength=640, justify="left")
    status.pack(fill="x", pady=(4, 0))
    btns = ttk.Frame(f, padding=(0, 10, 0, 0))
    btns.pack(fill="x")
    get_btn = ttk.Button(btns, text=f"Get the video files ({DOWNLOAD_TEXT})...")
    now_btn = ttk.Button(btns, text="Animate now")
    queue_btn = ttk.Button(btns, text="Add to queue")

    def refresh(*_):
        frames, key = LENGTHS[length.get()], quality.get()
        w, h = (cloud_size if is_cloud(key) else size_for)(*full)
        if is_cloud(key):
            info.configure(text=f"{w} x {h}, about ${C.video_price(length_secs(length.get())):.2f} billed to your Gemini "
                                f"API key. Takes {CLOUD_TIME}. {QUALITIES[key]['note']} The picture is trimmed to "
                                f"{'16:9' if w > h else '9:16'}."
                                + ("" if C.find_key(app.settings) else "  You'll be asked for your API key."))
        else:
            info.configure(text=f"{w} x {h}, {FPS} frames a second, {estimate_text(app.settings, key, frames, w, h)}. "
                                f"{QUALITIES[key]['note']}  Model: Wan 2.2 ({LICENSE}).")
        gone = missing(root, key)
        if downloading():
            get_btn.state(["disabled"])
        elif gone:
            get_btn.state(["!disabled"])
            if not get_btn.winfo_manager():              # Cloud had hidden it
                get_btn.pack(side="left")
        for btn in (now_btn, queue_btn):
            btn.state(["disabled"] if gone else ["!disabled"])
        if gone and not downloading():
            status.configure(text=f"The video files aren't on this computer yet: {DOWNLOAD_TEXT} to download "
                                  "(Wan 2.2 from Hugging Face and FFmpeg from PyPI), each checked as it arrives.")
        elif not gone and not downloading():
            status.configure(text=(not_here + " Google's Cloud choice works here.") if not_here else "")
            get_btn.pack_forget()

    def spec():
        app.settings.update(video_motion=motion.get("1.0", "end").strip(), video_length=length.get(),
                            video_quality=quality.get())
        app.save_settings()
        return make_spec(app, picture, motion.get("1.0", "end").strip(), length.get(), quality.get())

    def now():
        if app.job or getattr(app, "updating", False):
            messagebox.showinfo("Animate", "The computer is busy. Use Add to queue, and it starts when it's free.",
                                parent=win)
            return
        if launch(app, spec(), interactive=True):
            win.destroy()

    def add():
        if is_cloud(quality.get()) and not cloud_ready(app, length_secs(length.get()), win):
            return
        s = app.queue_add(spec(), label=f"Video: {motion.get('1.0', 'end').strip()[:40] or DEFAULT_MOTION[:40]}")
        gm.X.refresh_queue_window(app)
        if not app.job:
            app.queue_start()
        app.status.configure(text=f"Video added to the queue ({len(app.queue)} waiting)." if app.queue
                             else app.status.cget("text"))
        win.destroy()
        return s

    def get():
        get_btn.state(["disabled"])
        progress = {"text": "Starting the download..."}

        def say(msg):
            progress["text"] = msg

        def tick():
            if win.winfo_exists():
                status.configure(text=progress["text"])
                if downloading() or progress.get("busy"):
                    win.after(500, tick)

        def done(_):
            progress["busy"] = False
            if win.winfo_exists():
                refresh()
                status.configure(text="The video files are ready.")
        progress["busy"] = True
        gm.X.run_in_thread(app, lambda: download(root, say), done,
                           lambda m: (progress.update(busy=False), win.winfo_exists() and (
                               status.configure(text=f"The download stopped: {m}"), refresh())))
        tick()

    get_btn.configure(command=get)
    now_btn.configure(command=now)
    queue_btn.configure(command=add)
    get_btn.pack(side="left")
    now_btn.pack(side="right")
    queue_btn.pack(side="right", padx=6)
    length.trace_add("write", refresh)
    quality.trace_add("write", refresh)
    refresh()
    motion.focus_set()
