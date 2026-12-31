"""Extra windows for MOSS Image Studio: enhancer, upscaling, wallpaper (and wallpaper of the day), queue and
compare, gallery, paint-to-edit, MOSS layout boxes, advanced settings and phone access.

Every function takes the running Studio window (`app`) and uses its settings, models and job runner.
"""
import functools
import json
import os
import queue
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

import moss_cloud as C
import moss_describe as D
import moss_google as N
import moss_meta as M
import moss_platform as P
import moss_refs as R

SAMPLERS = ["", "euler", "euler_a", "heun", "dpm2", "dpm++2s_a", "dpm++2m", "dpm++2mv2", "ipndm", "ipndm_v",
            "lcm", "ddim_trailing", "tcd"]
MOSS_NEGATIVE = "nsfw, worst quality, bad anatomy, watermark, jpeg artifact"    # MOSS's own recommendation


def G():
    """The main module (imported lazily to avoid a circular import)."""
    return sys.modules.get("moss_gui") or sys.modules["__main__"]


def run_in_thread(app, work, done, error=None):
    """Run work() in a thread; call done(result) or error(message) back on the window's thread."""
    q = queue.Queue()

    def worker():
        try:
            q.put(("ok", work()))
        except Exception as e:
            q.put(("err", str(e)))

    def poll():
        try:
            kind, value = q.get_nowait()
        except queue.Empty:
            app.root.after(150, poll)
            return
        if kind == "ok":
            done(value)
        elif error:
            error(value)
        else:
            messagebox.showerror("MOSS Image Studio", value)

    threading.Thread(target=worker, daemon=True).start()
    app.root.after(150, poll)


def gpu_free(app, what):
    if getattr(app, "updating", False) and not app.job:
        messagebox.showinfo("MOSS Image Studio", f"The graphics card is busy (an upscale, a word fix or a phone "
                                                 f"request); {what} needs it too. Try again when it's done.")
        return False
    if app.job:
        messagebox.showinfo("MOSS Image Studio", f"A picture is being made right now; {what} needs the graphics "
                                                 "card too. Try again when it's done.")
        return False
    return True


def base_spec(app, model, prompt, w, h, screen=None, shape="", tier="", label="", seed="random"):
    """A request built from settings rather than the window (wallpaper of the day, phone access)."""
    s = app.settings
    return dict(model=model, editing=False, mask=None, prompt=prompt, w=w, h=h, seed=seed, edit_src=None,
                out_dir=s.get("out_dir") or str(G().DEFAULT_OUT), fmt=s.get("fmt", "png"),
                save_txt=s.get("save_txt", True), authors=s.get("authors", ""), copyright=s.get("copyright", ""),
                tags=M.split_tags(s.get("tags", "MOSS-Image")), screen=screen, shape=shape, tier=tier,
                upscale=bool(screen), split=bool(screen) and len(screen["parts"]) > 1,
                ai_upscale=bool(screen) and G().UPSCALER.exists(), adv=app.advanced_for(model), label=label,
                text_check=s.get("text_check", True) and bool(D.quoted_text(prompt)))


def size_for(app, model, shape_or_screen, tier_index):
    """(w, h, screen option or None) for a model, a shape name (or screen option label) and a size tier."""
    gm = G()
    align = gm.PROFILES[model]["align"]
    if shape_or_screen in app.screen_opts:
        o = app.screen_opts[shape_or_screen]
        w, h = gm.fit_size(o["W"], o["H"], gm.TIER_PIXELS[tier_index], align=align)
        return w, h, o
    w, h = gm.ASPECTS.get(shape_or_screen, gm.ASPECTS["16:9 wide"])[tier_index]
    w, h = (w + align // 2) // align * align, (h + align // 2) // align * align
    if w * h > gm.MAX_PIXELS or max(w, h) > gm.MAX_SIDE:
        w, h = w // align * align, h // align * align
    return w, h, None


# ---------------- prompt enhancer ----------------

def open_enhance(app):
    idea = app.prompt.get("1.0", "end").strip()
    win, f = app.make_window("Improve the prompt")
    ttk.Label(f, text="Turns a short idea into a detailed prompt (subject, setting, lighting, mood and style). "
                      "Longer prompts usually give better pictures, especially with MOSS.",
              wraplength=560, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(f, text="Idea").grid(row=1, column=0, sticky="nw", pady=(10, 0))
    src = app.make_text(f, height=3, width=66, wrap="word", font=(P.UI_FONT, 10))
    src.grid(row=1, column=1, columnspan=2, sticky="we", pady=(10, 0))
    src.insert("1.0", idea)
    app.apply_theme_to_text(src)
    options = [(label + " (private, free)", "local", m) for label, m in D.enhance_options(G().ROOT)]
    key_note = "" if C.find_key(app.settings) else ", needs API key"
    options.append((f"Google Gemini 3.5 Flash-Lite (cloud, about $0.001{key_note})", "cloud", None))
    ttk.Label(f, text="Using").grid(row=2, column=0, sticky="w", pady=(8, 0))
    who = ttk.Combobox(f, state="readonly", width=52, values=[o[0] for o in options])
    who.grid(row=2, column=1, columnspan=2, sticky="w", pady=(8, 0))
    who.current(0)
    length = tk.StringVar(value=app.settings.get("describe_length", "Detailed"))
    lf = ttk.Frame(f)
    lf.grid(row=3, column=1, columnspan=2, sticky="w", pady=(6, 0))
    for opt in ("Detailed", "Short"):
        ttk.Radiobutton(lf, text=opt, value=opt, variable=length).pack(side="left", padx=(0, 12))
    go = ttk.Button(f, text="Improve", style="Go.TButton")
    go.grid(row=4, column=0, columnspan=2, sticky="w", pady=(10, 0))
    status = ttk.Label(f, text="" if options[0][1] == "local" else
                       "Tip: the local enhancer needs llama.cpp; get it from 'From a picture...' first.",
                       style="Hint.TLabel", wraplength=380)
    status.grid(row=4, column=2, sticky="w", pady=(10, 0))
    out = app.make_text(f, height=8, width=66, wrap="word", font=(P.UI_FONT, 10))
    out.grid(row=5, column=0, columnspan=3, sticky="nsew", pady=(10, 0))
    app.apply_theme_to_text(out)
    f.columnconfigure(2, weight=1)
    f.rowconfigure(5, weight=1)

    def improve():
        text = src.get("1.0", "end").strip()
        if not text:
            return
        label, kind, model = options[who.current()]
        if kind == "local" and not gpu_free(app, "the enhancer"):
            return
        if kind == "cloud" and not C.find_key(app.settings):
            app.edit_api_key()
            if not C.find_key(app.settings):
                return
        go.state(["disabled"])
        status.configure(text="Writing...")
        t0 = time.time()
        style = length.get()
        work = (lambda: D.enhance_local(G().ROOT, model, text, style)) if kind == "local" else \
               (lambda: D.enhance_cloud(C.find_key(app.settings), text, style))

        def done(result):
            go.state(["!disabled"])
            out.delete("1.0", "end")
            out.insert("1.0", result)
            status.configure(text=f"Done in {time.time() - t0:.0f} s. Edit it if you like, then Use.")

        def fail(msg):
            go.state(["!disabled"])
            status.configure(text="")
            messagebox.showerror("Improve the prompt", msg, parent=win)
        run_in_thread(app, work, done, fail)

    def use():
        text = out.get("1.0", "end").strip()
        if text:
            app.prompt.delete("1.0", "end")
            app.prompt.insert("1.0", text)
            app.update_tokens()
            win.destroy()

    go.configure(command=improve)
    b = ttk.Frame(f)
    b.grid(row=6, column=0, columnspan=3, sticky="e", pady=(10, 0))
    ttk.Button(b, text="Use", command=use).pack(side="left")
    ttk.Button(b, text="Close", command=win.destroy).pack(side="left", padx=(6, 0))


# ---------------- AI upscaling of a finished picture ----------------

def upscale_menu(app, widget):
    if not app.current:
        return
    menu = tk.Menu(app.root, tearoff=0)
    if not G().UPSCALER.exists():
        menu.add_command(label="The AI upscaler model isn't downloaded (run download-models.ps1)", state="disabled")
    else:
        for factor in (2, 4):
            menu.add_command(label=f"Make a {factor}x bigger copy (AI upscaling)",
                             command=lambda f=factor: upscale_current(app, f))
    menu.add_separator()
    for factor in (2, 4):
        label = f"Make a {factor}x bigger copy with Google (Nano Banana 3"
        try:
            price = N.upscale_price(app.current, factor)
            menu.add_command(label=f"{label}, about ${price:.2f})",
                             command=lambda f=factor, p=price: upscale_google(app, f, p))
        except (ValueError, OSError):
            menu.add_command(label=f"{label}: picture too big)", state="disabled")
    menu.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())


def upscale_google(app, factor, price):
    """A bigger copy made by Google, billed to the user's key. The menu shows the price; the first time, ask too."""
    if not C.find_key(app.settings):
        app.edit_api_key()
        if not C.find_key(app.settings):
            return
    if not app.settings.get("cloud_upscale_ok"):
        if not messagebox.askokcancel(
                "Upscale with Google", f"This sends the picture to Google, and is billed to your Gemini API key (about "
                f"${price:.2f} for this one; the menu shows the price each time). Google redraws fine detail, so small "
                "things can change.\n\nPictures from Google carry its invisible SynthID watermark. Continue? (You won't "
                "be asked again.)"):
            return
        app.settings["cloud_upscale_ok"] = True
        app.save_settings()
    run_upscale(app, f"{factor}x with Google", lambda src, say: N.upscale_picture(
        C.find_key(app.settings), src, factor, say))


def upscale_current(app, factor):
    src = Path(app.current)
    with Image.open(src) as im:
        big = im.width * factor * im.height * factor
    if big > 200e6:
        messagebox.showinfo("Upscale", f"A {factor}x copy would be {big / 1e6:.0f} megapixels, too big to handle. "
                                       "Try 2x, or a smaller picture.")
        return
    run_upscale(app, f"{factor}x", lambda src, say: G().upscale_picture(src, factor, say))


def run_upscale(app, what, work):
    """Run work(picture, say) in the background and show the copy it makes."""
    src = Path(app.current)
    if not gpu_free(app, "AI upscaling"):
        return
    app.status.configure(text=f"AI upscaling {what}...")
    app.progress.configure(mode="indeterminate")
    app.progress.start(12)
    app.updating = True

    def done(out):
        app.updating = False
        app.progress.stop()
        app.status.configure(text=f"Saved a bigger copy: {out.name}")
        app.show_picture(out)

    def fail(msg):
        app.updating = False
        app.progress.stop()
        app.status.configure(text="Upscaling failed.")
        messagebox.showerror("Upscale", msg)
    run_in_thread(app, lambda: work(src, lambda m: app.events.put(("status", m))), done, fail)


# ---------------- fix the words in a finished picture ----------------

def fix_words_dialog(app):
    """Redraw just the misspelled words in the shown picture (a new copy is saved; the original is kept)."""
    gm = G()
    if not app.current:
        messagebox.showinfo("Fix words", "Open or make a picture first.")
        return
    if not D.text_reader(gm.ROOT) or not gm.fixer_profile():
        messagebox.showinfo("Fix words", "Fixing words needs Qwen Image (or another image model) and its Qwen3-VL "
                                         "files on this PC. Run download-models.ps1 to get them.")
        return
    src = Path(app.current)
    try:
        prompt = M.read(src).get("comment", "")
    except Exception:
        prompt = ""
    win, f = app.make_window("Fix words")
    ttk.Label(f, text="What should the words say? One line for each piece of text, exactly as it should read. "
                      "Only the wrong words are redrawn; the rest of the picture stays exactly as it is, and the "
                      "result is saved as a new copy.", wraplength=520, justify="left").pack(anchor="w")
    box = app.make_text(f, height=5, width=60, wrap="word", font=(P.UI_FONT, 10))
    box.pack(fill="x", pady=(8, 0))
    box.insert("1.0", "\n".join(D.quoted_text(prompt)))
    note = ttk.Label(f, text=f"Redraws with {gm.PROFILES[gm.fixer_profile()]['name']}. About a minute for each "
                             "wrong piece of text.", style="Hint.TLabel", wraplength=520)
    note.pack(anchor="w", pady=(6, 0))
    b = ttk.Frame(f)
    b.pack(anchor="e", pady=(10, 0))

    def go():
        expected = [ln.strip() for ln in box.get("1.0", "end").splitlines() if ln.strip()]
        if not expected:
            messagebox.showinfo("Fix words", "Type the words the picture should show.", parent=win)
            return
        if not gpu_free(app, "fixing words"):
            return
        win.destroy()
        out = gm.fix_name(src)
        app.updating = True
        app.progress.configure(mode="indeterminate")
        app.progress.start(12)
        say = lambda m: app.events.put(("status", m))  # noqa: E731

        def work():
            gm.fix_words(src, expected, say, out, prompt=prompt)
            reader = D.text_reader(gm.ROOT)
            seen = D.read_text_local(gm.ROOT, reader[0], reader[1], out)
            return D.text_score(expected, seen) + (seen,)

        def done(result):
            ok, _score, _details, seen = result
            app.updating = False
            app.progress.stop()
            app.status.configure(text=f"Saved {out.name}. " + ("Words checked: correct." if ok else
                                 "Some words are still not right: it reads " + " / ".join(seen)[:100]))
            app.show_picture(out)

        def fail(msg):
            app.updating = False
            app.progress.stop()
            app.status.configure(text="Fixing words didn't work.")
            messagebox.showinfo("Fix words", msg)
        run_in_thread(app, work, done, fail)

    ttk.Button(b, text="Fix the words", command=go).pack(side="left")
    ttk.Button(b, text="Cancel", command=win.destroy).pack(side="left", padx=(6, 0))


# ---------------- wallpaper ----------------

def _wallpaper():
    if P.IS_MAC:
        import moss_wallpaper_mac
        return moss_wallpaper_mac
    import moss_wallpaper
    return moss_wallpaper


ADULT = re.compile(r"adults[- ]only", re.I)
NO_WALLPAPER = "Pictures from an adults-only model can't be set as wallpaper."


@functools.lru_cache(maxsize=20000)
def _adult_details(path, _mtime):
    try:
        return bool(ADULT.search(M.read(path).get("settings", "")))
    except Exception:
        return False


def adult_picture(path):
    """Made by an adults-only model, or from such a picture (its details say so). These stay off the picture wall and
    wallpapers."""
    path = Path(path)
    if path.name.startswith(tuple(p["prefix"] + "_" for p in G().PROFILES.values() if p.get("adult"))):
        return True
    try:
        return _adult_details(str(path), path.stat().st_mtime_ns)
    except OSError:
        return False


def adult_mark(spec):
    """What to add to a new picture's details when it's made from an adults-only picture (see adult_picture)."""
    made_from = [spec.get("edit_src")] + list(spec.get("refs") or [])
    return ", made from an adults-only picture" if any(p and adult_picture(p) for p in made_from) else ""


def screen_parts(path):
    """Per-screen files made with a screen picture: {screen short name: path}."""
    path = Path(path)
    stem = path.stem
    parts = {}
    for p in path.parent.glob(f"{stem}_part*-*{path.suffix}"):
        name = p.stem.rsplit("-", 1)[-1]
        parts[name] = p
    return parts


def backup_wallpaper(app):
    if "wallpaper_backup" not in app.settings:
        try:
            app.settings["wallpaper_backup"] = _wallpaper().current()
            app.save_settings()
        except Exception:
            pass


def apply_wallpaper(app, path, how, screen=None):
    """how: 'per-screen', 'span', 'all', or 'one' (with screen). Returns a short description."""
    path = Path(path).resolve()
    if adult_picture(path):
        raise RuntimeError(NO_WALLPAPER)
    W = _wallpaper()
    backup_wallpaper(app)
    if how == "per-screen":
        parts = screen_parts(path)
        rects = {s["short"]: (s["x"], s["y"], s["w"], s["h"]) for s in app.screens}
        pictures = {rects[n]: str(p) for n, p in parts.items() if n in rects}
        if not pictures:
            raise RuntimeError("This picture's per-screen files don't match the screens connected now.")
        n = W.set_per_monitor(pictures, "fill")
        return f"Set one picture on each of {n} screens."
    if how == "span":
        W.set_span(str(path))
        return "Spanned across all screens."
    if how == "one":
        W.set_per_monitor({(screen["x"], screen["y"], screen["w"], screen["h"]): str(path)}, "fill")
        return f"Set on the {screen['name']} screen."
    W.set_all(str(path), "fill")
    return "Set on every screen."


def wallpaper_menu(app, widget):
    if not app.current:
        return
    path = Path(app.current)
    menu = tk.Menu(app.root, tearoff=0)

    def do(how, screen=None):
        try:
            app.status.configure(text=apply_wallpaper(app, path, how, screen))
        except Exception as e:
            messagebox.showerror("Wallpaper", str(e))

    parts = screen_parts(path)
    if parts:
        menu.add_command(label=f"One per screen ({len(parts)} pictures, sharpest)", command=lambda: do("per-screen"))
    if len(app.screens) > 1:
        menu.add_command(label="Span this picture across all screens", command=lambda: do("span"))
    menu.add_command(label="Same picture on every screen", command=lambda: do("all"))
    if len(app.screens) > 1:
        for s in app.screens:
            menu.add_command(label=f"Only on the {s['name']} screen", command=lambda s=s: do("one", s))
    if "wallpaper_backup" in app.settings:
        menu.add_separator()
        menu.add_command(label="Put my previous wallpaper back", command=lambda: restore_wallpaper(app))
    menu.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())


def restore_wallpaper(app):
    try:
        _wallpaper().restore(app.settings["wallpaper_backup"])
        app.settings.pop("wallpaper_backup", None)
        app.save_settings()
        app.status.configure(text="Your previous wallpaper is back.")
    except Exception as e:
        messagebox.showerror("Wallpaper", str(e))


# ---------------- wallpaper of the day ----------------

def wotd_settings(app):
    d = dict(enabled=False, time="08:00", prompts="A sweeping panoramic landscape at golden hour, mist in the valleys",
             vary=True, model="flux2-klein-4b", tier=2, how="per-screen")
    d.update(app.settings.get("wotd", {}))
    return d


def task_args():
    """What the daily task runs: this app with --wallpaper-of-the-day."""
    gm = G()
    if gm.FROZEN:
        return [sys.executable, "--wallpaper-of-the-day"]
    python = Path(sys.executable)
    if P.IS_WIN and python.with_name("pythonw.exe").exists():
        python = python.with_name("pythonw.exe")             # no console window
    return [str(python), str(Path(gm.__file__).resolve()), "--wallpaper-of-the-day"]


def schedule_task(enabled, at):
    """Create or remove the daily task (only when the user turns it on or off)."""
    P.schedule_daily(enabled, at, task_args())


def open_wotd(app):
    gm = G()
    cfg = wotd_settings(app)
    win, f = app.make_window("Wallpaper of the day")
    ttk.Label(f, text="Makes a fresh wallpaper every day at the time you choose, from one of your prompts (taking "
                      "them in turn), and sets it on your screens. Your computer needs to be on and you signed in.",
              wraplength=560, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")
    enabled = tk.BooleanVar(value=cfg["enabled"])
    ttk.Checkbutton(f, text="Make a new wallpaper every day at", variable=enabled).grid(
        row=1, column=0, sticky="w", pady=(10, 0))
    at = tk.StringVar(value=cfg["time"])
    ttk.Entry(f, textvariable=at, width=7).grid(row=1, column=1, sticky="w", pady=(10, 0))
    ttk.Label(f, text="Prompts (one per line)").grid(row=2, column=0, sticky="nw", pady=(8, 0))
    prompts = app.make_text(f, height=6, width=60, wrap="word", font=(P.UI_FONT, 10))
    prompts.grid(row=2, column=1, columnspan=2, sticky="we", pady=(8, 0))
    prompts.insert("1.0", cfg["prompts"])
    app.apply_theme_to_text(prompts)
    vary = tk.BooleanVar(value=cfg["vary"])
    ttk.Checkbutton(f, text="Vary each prompt with the local enhancer, so no two days look the same",
                    variable=vary).grid(row=3, column=1, columnspan=2, sticky="w", pady=(4, 0))
    keys = [k for k in gm.PROFILES if not gm.PROFILES[k].get("cloud") and not gm.PROFILES[k].get("adult")]
    ttk.Label(f, text="Model").grid(row=4, column=0, sticky="w", pady=(8, 0))
    model = ttk.Combobox(f, state="readonly", width=30, values=[gm.PROFILES[k]["name"] for k in keys])
    model.grid(row=4, column=1, columnspan=2, sticky="w", pady=(8, 0))
    model.current(keys.index(cfg["model"]) if cfg["model"] in keys else 0)
    ttk.Label(f, text="Size").grid(row=5, column=0, sticky="w", pady=(6, 0))
    tier = ttk.Combobox(f, state="readonly", width=30, values=gm.TIERS)
    tier.grid(row=5, column=1, columnspan=2, sticky="w", pady=(6, 0))
    tier.current(cfg["tier"])
    how = tk.StringVar(value=cfg["how"] if len(app.screens) > 1 else "all")
    hf = ttk.Frame(f)
    hf.grid(row=6, column=1, columnspan=2, sticky="w", pady=(6, 0))
    if len(app.screens) > 1:
        ttk.Radiobutton(hf, text="One panorama across all screens (a slice on each)", value="per-screen",
                        variable=how).pack(anchor="w")
    ttk.Radiobutton(hf, text="The same picture on every screen", value="all", variable=how).pack(anchor="w")
    status = ttk.Label(f, text="", style="Hint.TLabel", wraplength=560)
    status.grid(row=7, column=0, columnspan=3, sticky="w", pady=(8, 0))

    def collect():
        return dict(enabled=enabled.get(), time=at.get().strip(), prompts=prompts.get("1.0", "end").strip(),
                    vary=vary.get(), model=keys[model.current()], tier=tier.current(), how=how.get())

    def save():
        new = collect()
        try:
            datetime.strptime(new["time"], "%H:%M")
        except ValueError:
            messagebox.showinfo("Wallpaper of the day", "Use a time like 08:00 or 17:30.", parent=win)
            return
        if not [p for p in new["prompts"].splitlines() if p.strip()]:
            messagebox.showinfo("Wallpaper of the day", "Add at least one prompt.", parent=win)
            return
        was = app.settings.get("wotd", {})
        if new["enabled"] != was.get("enabled", False) or (new["enabled"] and new["time"] != was.get("time")):
            try:
                schedule_task(new["enabled"], new["time"])
            except Exception as e:
                messagebox.showerror("Wallpaper of the day", f"{P.OS_NAME} couldn't schedule it:\n{e}", parent=win)
                return
        app.settings["wotd"] = new
        app.save_settings()
        status.configure(text=("Scheduled daily at " + new["time"] + ".") if new["enabled"] else
                         "Saved. It isn't scheduled; use Make one now to try it.")

    def now():
        current = collect()
        current["enabled"] = app.settings.get("wotd", {}).get("enabled", False)
        app.settings["wotd"] = current
        app.save_settings()
        status.configure(text="Making today's wallpaper...")
        run_wotd(app, lambda msg: status.configure(text=msg) if win.winfo_exists() else None)

    b = ttk.Frame(f)
    b.grid(row=8, column=0, columnspan=3, sticky="e", pady=(10, 0))
    ttk.Button(b, text="Save", command=save).pack(side="left")
    ttk.Button(b, text="Make one now", command=now).pack(side="left", padx=6)
    ttk.Button(b, text="Close", command=win.destroy).pack(side="left")


def run_wotd(app, on_done):
    """Make one wallpaper-of-the-day picture through the queue; on_done(message) when it's set (or failed)."""
    gm = G()
    cfg = wotd_settings(app)
    lines = [p.strip() for p in cfg["prompts"].splitlines() if p.strip()]
    if not lines:
        on_done("No prompts to use.")
        return
    index = app.settings.get("wotd_index", 0) % len(lines)
    app.settings["wotd_index"] = index + 1
    app.save_settings()
    prompt = lines[index]
    model = cfg["model"] if cfg["model"] in gm.PROFILES and not gm.PROFILES[cfg["model"]].get("adult") \
        else "flux2-klein-4b"
    multi = len(app.screens) > 1 and cfg["how"] == "per-screen"
    if multi:
        shape = next((k for k in app.screen_opts if k.startswith("Screens: all")), "16:9 wide")
    else:
        shape = next((k for k in app.screen_opts if k.startswith("Screen")), "16:9 wide")

    def go(final_prompt):
        w, h, screen = size_for(app, model, shape, cfg["tier"])
        spec = base_spec(app, model, final_prompt, w, h, screen=screen, shape=shape,
                         tier=gm.TIERS[cfg["tier"]], label="wallpaper of the day")
        gid = f"wotd-{time.time():.0f}"
        app.wotd_callbacks = getattr(app, "wotd_callbacks", {})
        app.wotd_callbacks[gid] = ("per-screen" if multi else "all", on_done)
        app.queue_add(spec, label="wallpaper of the day", group=gid)
        app.queue_start()

    if cfg["vary"] and D.enhance_options(gm.ROOT) and not app.job:
        enh_model = D.enhance_options(gm.ROOT)[0][1]
        run_in_thread(app, lambda: D.enhance_local(gm.ROOT, enh_model, prompt, "Detailed"), go,
                      lambda msg: go(prompt))
    else:
        go(prompt)


# ---------------- queue, variations and compare ----------------

def queue_menu(app, widget):
    menu = tk.Menu(app.root, tearoff=0)
    menu.add_command(label="Add to the queue", command=lambda: add_current(app))
    menu.add_command(label="Make 4 variations (different seeds)", command=lambda: variations(app, 4))
    menu.add_command(label="Compare models with this prompt...", command=lambda: compare_dialog(app))
    menu.add_separator()
    menu.add_command(label=f"Show the queue ({len(app.queue)} waiting)...", command=lambda: open_queue_window(app))
    menu.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())


def auto_label(spec):
    name = (G().PROFILES.get(spec["model"]) or {}).get("name") or G().V.model_name(spec["model"]) or spec["model"]
    return f"{name}: {spec['prompt'][:40]}"


def add_current(app):
    spec = app.collect_spec()
    if spec:
        app.queue_add(spec, label=auto_label(spec))
        app.status.configure(text=f"Added to the queue ({len(app.queue)} waiting).")
        open_queue_window(app)


def variations(app, n):
    gm = G()
    spec = app.collect_spec()
    if not spec:
        return
    cloud = gm.PROFILES[spec["model"]].get("cloud")
    if cloud and not messagebox.askokcancel(
            "Variations", f"That's {n} Nano Banana pictures, each billed to your API key. Continue?"):
        return
    gid = f"var-{time.time():.0f}"
    for i in range(n):
        app.queue_add(dict(spec, seed=spec["seed"] if cloud else "random"),
                      label=f"variation {i + 1} of {n}", group=gid)
    app.groups[gid]["title"] = f"{n} variations"
    app.queue_start()


def compare_dialog(app):
    gm = G()
    base = app.collect_spec()
    if not base:
        return
    if base["editing"]:
        messagebox.showinfo("Compare models", "Compare works with new pictures. Switch to New picture first.")
        return
    win, f = app.make_window("Compare models")
    ttk.Label(f, text="Makes the same prompt, at the same shape and size, with each model you tick, then shows "
                      "the results side by side.", wraplength=480, justify="left").grid(row=0, column=0, sticky="w")
    picks = []
    refs = base.get("refs") or []
    for key, p in gm.PROFILES.items():
        usable = bool(C.find_key(app.settings)) if p.get("cloud") else not app.missing_files(key, edit=bool(refs))
        why = "not available"
        if usable and gm.refs_problem(p, len(refs)):
            usable, why = False, ("can't use reference pictures" if not R.limits(p) else
                                  f"takes up to {R.limits(p)['max']} reference pictures")
        if usable and gm.adult_problem(p, base["prompt"]):
            usable, why = False, "adults only: the prompt mentions someone under 18"
        var = tk.BooleanVar(value=usable and not p.get("cloud") and not p.get("adult"))
        cb = ttk.Checkbutton(f, text=p["name"] + ("" if usable else f"  ({why})"), variable=var)
        cb.grid(row=len(picks) + 1, column=0, sticky="w", pady=(4, 0))
        if not usable:
            cb.state(["disabled"])
        picks.append((key, var))

    def go():
        chosen = [k for k, v in picks if v.get()]
        if len(chosen) < 2:
            messagebox.showinfo("Compare models", "Tick at least two models.", parent=win)
            return
        uses_cloud = any(gm.PROFILES[k].get("cloud") for k in chosen)
        if uses_cloud and not app.settings.get("cloud_ok") and not messagebox.askokcancel(
                "Compare models", "Nano Banana sends the prompt to Google and is billed to your API key. "
                                  "Continue?", parent=win):
            return
        if uses_cloud:
            app.settings["cloud_ok"] = True
        gid = f"cmp-{time.time():.0f}"
        tier = gm.TIERS.index(base["tier"]) if base["tier"] in gm.TIERS else 0
        for k in chosen:
            if base["shape"] in app.screen_opts or base["shape"] in gm.ASPECTS:
                w, h, screen = size_for(app, k, base["shape"], tier)
            else:
                a = gm.PROFILES[k]["align"]
                w, h, screen = base["w"] // a * a, base["h"] // a * a, None
            spec = dict(base, model=k, w=w, h=h, screen=screen, adv=app.advanced_for(k),
                        seed="n/a" if gm.PROFILES[k].get("cloud") else "random",
                        upscale=bool(screen) and base["upscale"], split=bool(screen) and base["split"],
                        ai_upscale=bool(screen) and base["ai_upscale"])
            app.queue_add(spec, label=gm.PROFILES[k]["name"], group=gid)
        app.groups[gid]["title"] = "Model comparison"
        win.destroy()
        app.queue_start()

    b = ttk.Frame(f)
    b.grid(row=len(picks) + 2, column=0, sticky="e", pady=(10, 0))
    ttk.Button(b, text="Compare", command=go).pack(side="left")
    ttk.Button(b, text="Cancel", command=win.destroy).pack(side="left", padx=(6, 0))


def show_group(app, gid):
    group = app.groups.get(gid)
    if not group:
        return
    if gid.startswith("wotd-"):
        how, on_done = getattr(app, "wotd_callbacks", {}).pop(gid, ("all", lambda m: None))
        spec, file, error = group["results"][-1]
        if file:
            try:
                on_done("Wallpaper set. " + apply_wallpaper(app, file, how))
            except Exception as e:
                on_done(f"The picture was made, but the wallpaper couldn't be set: {e}")
        else:
            on_done(f"No wallpaper today: {error}")
        return
    win, f = app.make_window(group.get("title", "Results"))
    keep = []
    results = group["results"]
    cols = 2 if len(results) <= 4 else 3
    for i, (spec, file, error) in enumerate(results):
        cell = ttk.Frame(f, padding=6)
        cell.grid(row=i // cols, column=i % cols, sticky="n")
        if file and Path(file).exists():
            with Image.open(file) as im:
                im = R.shown(im, (420, 300))
                photo = ImageTk.PhotoImage(im)
            keep.append(photo)
            lbl = ttk.Label(cell, image=photo, cursor="hand2")
            lbl.pack()
            lbl.bind("<Button-1>", lambda e, p=file: app.show_picture(p))
            ttk.Label(cell, text=spec.get("label", ""), style="Status.TLabel").pack()
            ttk.Label(cell, text=Path(file).name, style="Hint.TLabel").pack()
        else:
            ttk.Label(cell, text=f"{spec.get('label', '')}\nNo picture: {error}", wraplength=400).pack()
    ttk.Label(f, text="Click a picture to open it in the main window.", style="Hint.TLabel").grid(
        row=99, column=0, columnspan=cols, sticky="w", pady=(6, 0))
    win.keep = keep


def open_queue_window(app):
    if getattr(app, "queue_win", None) and app.queue_win.winfo_exists():
        app.queue_win.lift()
        refresh_queue_window(app)
        return
    win, f = app.make_window("Queue")
    app.queue_win = win
    ttk.Label(f, text="Waiting", style="Status.TLabel").grid(row=0, column=0, sticky="w")
    waiting = tk.Listbox(f, height=8, width=80, activestyle="none", selectmode="extended")
    waiting.grid(row=1, column=0, sticky="we")
    ttk.Label(f, text="Finished, newest first (double-click to open)", style="Status.TLabel").grid(
        row=2, column=0, sticky="w", pady=(8, 0))
    finished = tk.Listbox(f, height=8, width=80, activestyle="none")
    finished.grid(row=3, column=0, sticky="we")
    win.lists = (waiting, finished)
    c = app.colors
    for lb in win.lists:
        lb.configure(background=c["text_bg"], foreground=c["text_fg"], selectbackground=c["select"],
                     highlightthickness=1, highlightbackground=c["border"], borderwidth=0)

    def remove():
        for i in reversed(list(waiting.curselection())):
            if i < len(app.queue):
                spec = app.queue.pop(i)
                if spec.get("group") in app.groups:
                    app.groups[spec["group"]]["total"] -= 1
        refresh_queue_window(app)

    def open_finished(_):
        sel = finished.curselection()
        done = list(reversed(app.queue_done))
        if sel and sel[0] < len(done) and done[sel[0]][1]:
            app.show_picture(done[sel[0]][1])

    finished.bind("<Double-Button-1>", open_finished)
    b = ttk.Frame(f)
    b.grid(row=4, column=0, sticky="e", pady=(10, 0))
    ttk.Button(b, text="Run the queue", command=app.queue_start).pack(side="left")
    ttk.Button(b, text="Stop after this picture",
               command=lambda: setattr(app, "queue_running", False)).pack(side="left", padx=6)
    ttk.Button(b, text="Remove selected", command=remove).pack(side="left")
    ttk.Button(b, text="Close", command=win.destroy).pack(side="left", padx=(6, 0))
    refresh_queue_window(app)


def refresh_queue_window(app):
    win = getattr(app, "queue_win", None)
    if not win or not win.winfo_exists():
        return
    waiting, finished = win.lists
    waiting.delete(0, "end")
    for spec in app.queue:
        waiting.insert("end", spec.get("label") or auto_label(spec))
    finished.delete(0, "end")
    for spec, file, error in reversed(app.queue_done):
        finished.insert("end", (spec.get("label") or auto_label(spec)) + ": " +
                        (Path(file).name if file else f"failed ({error})"))


# ---------------- paint an area to change (inpainting) ----------------

def open_mask_painter(app):
    if not app.edit_src or not Path(app.edit_src).exists():
        messagebox.showinfo("Paint an area", "Choose the picture to edit first.")
        return
    src = Path(app.edit_src)
    with Image.open(src) as im:
        picture = R.flatten(im)
    W, H = picture.size
    scale = min(900 / W, 620 / H, 1.0)
    cw, ch = max(1, int(W * scale)), max(1, int(H * scale))
    mask = Image.new("L", (W, H), 0)
    if app.edit_mask and Path(app.edit_mask).exists():
        with Image.open(app.edit_mask) as m:
            mask = m.convert("L").resize((W, H))
    win, f = app.make_window("Paint the area to change")
    ttk.Label(f, text="Paint over the part of the picture to change. Right mouse button, or Shift while "
                      "painting, erases. "
                      "Then describe what should be there instead and click Edit picture.",
              wraplength=cw, justify="left").grid(row=0, column=0, columnspan=4, sticky="w")
    canvas = tk.Canvas(f, width=cw, height=ch, highlightthickness=0, cursor="crosshair")
    canvas.grid(row=1, column=0, columnspan=4, pady=(8, 0))
    state = dict(photo=None)
    brush = tk.IntVar(value=max(8, int(min(W, H) / 25)))

    def redraw():
        tint = Image.new("RGB", (W, H), (255, 40, 40))
        alpha = mask.point(lambda v: int(v * 0.5))
        over = picture.copy()
        over.paste(tint, (0, 0), alpha)
        state["photo"] = ImageTk.PhotoImage(over.resize((cw, ch), Image.Resampling.BILINEAR))
        canvas.delete("all")
        canvas.create_image(0, 0, anchor="nw", image=state["photo"])

    def paint(e, value):
        x, y, r = e.x / scale, e.y / scale, brush.get()
        ImageDraw.Draw(mask).ellipse((x - r, y - r, x + r, y + r), fill=value)
        rr = r * scale
        canvas.create_oval(e.x - rr, e.y - rr, e.x + rr, e.y + rr, outline="", fill="#ff3030" if value else "#202020",
                           stipple="gray50")

    canvas.bind("<B1-Motion>", lambda e: paint(e, 255))
    canvas.bind("<Button-1>", lambda e: paint(e, 255))
    canvas.bind("<Shift-B1-Motion>", lambda e: paint(e, 0))
    canvas.bind("<Shift-Button-1>", lambda e: paint(e, 0))
    canvas.bind("<ButtonRelease-1>", lambda e: redraw())
    for b in ("3",) if P.IS_WIN else ("2", "3"):             # the right button is Button-2 on a Mac
        canvas.bind(f"<B{b}-Motion>", lambda e: paint(e, 0))
        canvas.bind(f"<Button-{b}>", lambda e: paint(e, 0))
        canvas.bind(f"<ButtonRelease-{b}>", lambda e: redraw())
    ttk.Label(f, text="Brush size").grid(row=2, column=0, sticky="w", pady=(8, 0))
    ttk.Scale(f, from_=4, to=max(40, min(W, H) // 6), variable=brush, orient="horizontal", length=220).grid(
        row=2, column=1, sticky="w", pady=(8, 0))

    def clear():
        ImageDraw.Draw(mask).rectangle((0, 0, W, H), fill=0)
        redraw()

    def save():
        if not mask.getbbox():
            app.edit_mask = None
            app.edit_label_refresh()
            win.destroy()
            return
        folder = Path(app.out_dir.get() or G().DEFAULT_OUT) / ".masks"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{src.stem}_mask.png"
        mask.save(path)
        app.edit_mask = path
        app.edit_label_refresh()
        win.destroy()

    b = ttk.Frame(f)
    b.grid(row=2, column=2, columnspan=2, sticky="e", pady=(8, 0))
    ttk.Button(b, text="Clear", command=clear).pack(side="left")
    ttk.Button(b, text="Use this area", command=save).pack(side="left", padx=6)
    ttk.Button(b, text="Cancel", command=win.destroy).pack(side="left")
    redraw()


# ---------------- MOSS layout boxes ----------------

def compile_layout(summary, items, w, h):
    """MOSS-Image's layout JSON: boxes as [y_min, x_min, y_max, x_max] measured from the picture's centre."""
    out_items = []
    for it in items:
        x0, y0, x1, y1 = it["box"]                    # picture pixels, from the top-left
        entry = {"label": it["kind"], "caption": it["caption"] or it.get("text", "")}
        if it["kind"] == "text" and it.get("text"):
            entry["text"] = it["text"]
        entry["bbox"] = [int(round(y0 - h / 2)), int(round(x0 - w / 2)), int(round(y1 - h / 2)), int(round(x1 - w / 2))]
        out_items.append(entry)
    data = {"summary": {"meta": ["photo"], "canvas": "single", "caption": summary},
            "items": out_items, "bbox_coord_space": "abs_centralized", "bbox_format": "yxyx"}
    return json.dumps(data, ensure_ascii=False)


def open_layout(app):
    if app.model_key != "moss":
        if not messagebox.askokcancel("Layout boxes", "Layout boxes are a MOSS-Image feature; other models will "
                                                      "read them as plain text. Switch to MOSS-Image now?"):
            return
        app.select_model("moss")
    size, err = app.checked_size()
    if err:
        messagebox.showinfo("Layout boxes", err)
        return
    W, H = size
    scale = min(760 / W, 460 / H)
    cw, ch = int(W * scale), int(H * scale)
    win, f = app.make_window("Layout boxes (MOSS-Image)")
    ttk.Label(f, text=f"Drag on the canvas to draw a box for each thing you want in a specific place "
                      f"({W} x {H} picture). Pick a box in the list to describe it. Text boxes get the exact words "
                      "to write.", wraplength=cw + 300, justify="left").grid(row=0, column=0, columnspan=2, sticky="w")
    canvas = tk.Canvas(f, width=cw, height=ch, background="#30343a", highlightthickness=0, cursor="crosshair")
    canvas.grid(row=1, column=0, rowspan=6, pady=(8, 0), sticky="n")
    items, state = [], dict(start=None, rect=None, sel=None)
    side = ttk.Frame(f)
    side.grid(row=1, column=1, sticky="nw", padx=(12, 0), pady=(8, 0))
    lb = tk.Listbox(side, height=8, width=40, activestyle="none")
    lb.pack(anchor="w")
    c = app.colors
    lb.configure(background=c["text_bg"], foreground=c["text_fg"], selectbackground=c["select"], borderwidth=0)
    kind = tk.StringVar(value="object")
    kf = ttk.Frame(side)
    kf.pack(anchor="w", pady=(6, 0))
    ttk.Radiobutton(kf, text="Object", value="object", variable=kind).pack(side="left")
    ttk.Radiobutton(kf, text="Text", value="text", variable=kind).pack(side="left", padx=(8, 0))
    ttk.Label(side, text="What's in this box").pack(anchor="w", pady=(6, 0))
    caption = tk.StringVar()
    ttk.Entry(side, textvariable=caption, width=42).pack(anchor="w")
    ttk.Label(side, text="Exact text to write (text boxes)").pack(anchor="w", pady=(6, 0))
    words = tk.StringVar()
    ttk.Entry(side, textvariable=words, width=42).pack(anchor="w")
    ttk.Label(f, text="The whole picture").grid(row=7, column=0, sticky="w", pady=(10, 0))
    summary = app.make_text(f, height=3, width=90, wrap="word", font=(P.UI_FONT, 10))
    summary.grid(row=8, column=0, columnspan=2, sticky="we")
    app.apply_theme_to_text(summary)
    current = app.prompt.get("1.0", "end").strip()
    if current and not current.startswith("{"):
        summary.insert("1.0", current)

    def to_canvas(box):
        return [v * scale for v in box]

    def redraw():
        canvas.delete("box")
        for i, it in enumerate(items):
            x0, y0, x1, y1 = to_canvas(it["box"])
            color = "#4c8dff" if i == state["sel"] else ("#ffb000" if it["kind"] == "text" else "#3fae5a")
            canvas.create_rectangle(x0, y0, x1, y1, outline=color, width=2, tags="box")
            canvas.create_text(x0 + 4, y0 + 4, anchor="nw", fill=color, tags="box",
                               text=f"{i + 1}. {it.get('text') or it['caption'] or it['kind']}"[:40])
        lb.delete(0, "end")
        for i, it in enumerate(items):
            lb.insert("end", f"{i + 1}. [{it['kind']}] {it.get('text') or it['caption'] or '(describe me)'}")
        if state["sel"] is not None:
            lb.selection_set(state["sel"])

    def store():
        if state["sel"] is not None and state["sel"] < len(items):
            it = items[state["sel"]]
            it.update(kind=kind.get(), caption=caption.get().strip(), text=words.get().strip())

    def select(i):
        store()
        state["sel"] = i
        it = items[i]
        kind.set(it["kind"])
        caption.set(it["caption"])
        words.set(it.get("text", ""))
        redraw()

    def down(e):
        state["start"] = (e.x, e.y)
        state["rect"] = canvas.create_rectangle(e.x, e.y, e.x, e.y, outline="#ffffff", dash=(3, 2))

    def drag(e):
        if state["rect"]:
            x0, y0 = state["start"]
            canvas.coords(state["rect"], x0, y0, e.x, e.y)

    def up(e):
        if not state["start"]:
            return
        x0, y0 = state["start"]
        canvas.delete(state["rect"])
        state["start"] = state["rect"] = None
        x0, x1 = sorted((max(0, min(cw, x0)), max(0, min(cw, e.x))))
        y0, y1 = sorted((max(0, min(ch, y0)), max(0, min(ch, e.y))))
        if x1 - x0 < 6 or y1 - y0 < 6:
            return
        store()
        items.append(dict(kind=kind.get(), caption="", text="", box=[x0 / scale, y0 / scale, x1 / scale, y1 / scale]))
        state["sel"] = None
        select(len(items) - 1)

    canvas.bind("<Button-1>", down)
    canvas.bind("<B1-Motion>", drag)
    canvas.bind("<ButtonRelease-1>", up)
    lb.bind("<<ListboxSelect>>", lambda e: lb.curselection() and select(lb.curselection()[0]))

    def delete():
        if state["sel"] is not None and state["sel"] < len(items):
            items.pop(state["sel"])
            state["sel"] = None
            caption.set("")
            words.set("")
            redraw()

    def use():
        store()
        text = summary.get("1.0", "end").strip()
        if not text:
            messagebox.showinfo("Layout boxes", "Describe the whole picture first.", parent=win)
            return
        if not items:
            messagebox.showinfo("Layout boxes", "Draw at least one box.", parent=win)
            return
        app.prompt.delete("1.0", "end")
        app.prompt.insert("1.0", compile_layout(text, items, W, H))
        app.update_tokens()
        app.status.configure(text=f"Layout prompt with {len(items)} boxes. Keep the size at {W} x {H}.")
        win.destroy()

    b = ttk.Frame(side)
    b.pack(anchor="w", pady=(10, 0))
    ttk.Button(b, text="Save box", command=lambda: (store(), redraw())).pack(side="left")
    ttk.Button(b, text="Delete box", command=delete).pack(side="left", padx=6)
    bb = ttk.Frame(f)
    bb.grid(row=9, column=0, columnspan=2, sticky="e", pady=(10, 0))
    ttk.Button(bb, text="Use layout as prompt", command=use).pack(side="left")
    ttk.Button(bb, text="Cancel", command=win.destroy).pack(side="left", padx=(6, 0))
    redraw()


# ---------------- advanced settings ----------------

def style_loras():
    folder = G().MODELS / "loras" / "styles"
    folder.mkdir(parents=True, exist_ok=True)
    return sorted(p.name for p in folder.glob("*.safetensors"))


def open_advanced(app):
    gm = G()
    key = app.model_key
    p = gm.PROFILES[key]
    cur = app.advanced_for(key)
    win, f = app.make_window(f"Advanced settings: {p['name']}")
    if p.get("cloud"):
        ttk.Label(f, text="Nano Banana runs on Google's servers and doesn't use these settings.",
                  wraplength=420).grid(row=0, column=0, sticky="w")
        ttk.Button(f, text="Close", command=win.destroy).grid(row=1, column=0, sticky="e", pady=(10, 0))
        return
    ttk.Label(f, text=f"These apply to new pictures made with {p['name']}. Model defaults: {p['steps']} steps, "
                      f"guidance {p['cfg']}.", wraplength=520, justify="left").grid(row=0, column=0, columnspan=3,
                                                                                     sticky="w")
    steps = tk.IntVar(value=cur["steps"])
    cfg = tk.DoubleVar(value=cur["cfg"])
    rows = [("Steps", ttk.Spinbox(f, from_=1, to=150, textvariable=steps, width=8)),
            ("Guidance (CFG)", ttk.Spinbox(f, from_=0.0, to=20.0, increment=0.5, textvariable=cfg, width=8))]
    for i, (label, w) in enumerate(rows, 1):
        ttk.Label(f, text=label).grid(row=i, column=0, sticky="w", pady=(6, 0))
        w.grid(row=i, column=1, sticky="w", pady=(6, 0))
    ttk.Label(f, text="Sampler").grid(row=3, column=0, sticky="w", pady=(6, 0))
    sampler = ttk.Combobox(f, state="readonly", width=16, values=["(model default)"] + SAMPLERS[1:])
    sampler.grid(row=3, column=1, sticky="w", pady=(6, 0))
    sampler.set(cur["sampler"] or "(model default)")
    ttk.Label(f, text="Avoid (negative prompt)").grid(row=4, column=0, sticky="w", pady=(6, 0))
    negative = tk.StringVar(value=cur["negative"])
    ttk.Entry(f, textvariable=negative, width=56).grid(row=4, column=1, columnspan=2, sticky="we", pady=(6, 0))
    if key == "moss":
        ttk.Button(f, text="Use MOSS's recommended", command=lambda: negative.set(MOSS_NEGATIVE)).grid(
            row=5, column=1, sticky="w", pady=(4, 0))
    if p["cfg"] <= 1.0:
        ttk.Label(f, text="This model runs without guidance (CFG 1), so a negative prompt has little effect.",
                  style="Hint.TLabel").grid(row=5, column=2, sticky="w", pady=(4, 0))
    keep = tk.BooleanVar(value=cur["keep_breaks"])
    ttk.Checkbutton(f, text="Keep line breaks in the prompt (controls line breaks in text drawn in the picture)",
                    variable=keep).grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))
    ttk.Label(f, text="Style LoRA").grid(row=7, column=0, sticky="w", pady=(8, 0))
    loras = style_loras()
    lora = ttk.Combobox(f, state="readonly", width=40, values=["(none)"] + loras)
    lora.grid(row=7, column=1, columnspan=2, sticky="w", pady=(8, 0))
    lora.set(cur["lora"] if cur["lora"] in loras else "(none)")
    weight = tk.DoubleVar(value=cur["lora_weight"])
    ttk.Label(f, text="Strength").grid(row=8, column=0, sticky="w", pady=(6, 0))
    ttk.Spinbox(f, from_=0.0, to=2.0, increment=0.1, textvariable=weight, width=8).grid(row=8, column=1, sticky="w",
                                                                                       pady=(6, 0))
    ttk.Label(f, text="A LoRA only works with the model it was made for. Put .safetensors files in "
                      "models\\loras\\styles.", style="Hint.TLabel", wraplength=520).grid(
        row=9, column=0, columnspan=3, sticky="w", pady=(4, 0))

    def save():
        try:
            st, cf, wt = int(steps.get()), float(cfg.get()), float(weight.get())
        except (tk.TclError, ValueError):
            messagebox.showinfo("Advanced settings", "Steps, guidance and strength must be numbers.", parent=win)
            return
        app.settings.setdefault("advanced", {})[key] = dict(
            steps=st, cfg=cf, sampler="" if sampler.get() == "(model default)" else sampler.get(),
            negative=negative.get().strip(), keep_breaks=keep.get(),
            lora="" if lora.get() == "(none)" else lora.get(), lora_weight=wt)
        app.save_settings()
        app.update_size_label()
        app.refresh_advanced_note()
        win.destroy()

    def reset():
        app.settings.setdefault("advanced", {}).pop(key, None)
        app.save_settings()
        app.update_size_label()
        app.refresh_advanced_note()
        win.destroy()

    b = ttk.Frame(f)
    b.grid(row=10, column=0, columnspan=3, sticky="e", pady=(12, 0))
    ttk.Button(b, text="Open LoRA folder", command=lambda: P.open_path(gm.MODELS / "loras" / "styles")).pack(
        side="left")
    ttk.Button(b, text="Reset to defaults", command=reset).pack(side="left", padx=6)
    ttk.Button(b, text="Save", command=save).pack(side="left")
    ttk.Button(b, text="Cancel", command=win.destroy).pack(side="left", padx=(6, 0))


# ---------------- gallery ----------------

_index_lock = threading.Lock()


def gallery_items(folder):
    """Pictures in the output folder, newest first, with their prompt, model and size (cached in
    .thumbs\\index.json). The gallery, phones and the picture wall can all ask at once."""
    with _index_lock:
        return _gallery_items(Path(folder))


def _gallery_items(folder):
    thumbs = folder / ".thumbs"
    thumbs.mkdir(exist_ok=True)
    try:
        index = json.loads((thumbs / "index.json").read_text(encoding="utf-8"))
    except Exception:
        index = {}
    files = [p for p in folder.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg")
             and "_part" not in p.stem and not p.name.endswith((".engine.png", ".tmp.png"))]
    times = {}
    for p in files:
        try:
            times[p] = p.stat().st_mtime
        except OSError:                          # deleted just now
            pass
    items, changed = [], False
    for p in sorted(times, key=times.get, reverse=True):
        key, mtime = p.name, times[p]
        entry = index.get(key)
        if not entry or entry.get("mtime") != mtime or not entry.get("w"):
            try:
                with Image.open(p) as im:
                    w, h = im.size
                meta = M.read(p)
            except Exception:
                w, h, meta = 0, 0, {}
            settings = meta.get("settings", "")
            model = next((v["name"] for v in G().PROFILES.values() if f"model {v['name']}" in settings), "")
            entry = dict(mtime=mtime, prompt=meta.get("comment", ""), title=meta.get("title", ""), model=model,
                         w=w, h=h)
            changed = changed or index.get(key) != entry
            index[key] = entry
        items.append(dict(path=p, **entry))
    if changed:
        try:
            tmp = thumbs / f"index.{os.getpid()}.tmp"
            tmp.write_text(json.dumps(index), encoding="utf-8")
            os.replace(tmp, thumbs / "index.json")
        except OSError:
            pass
    return items


def thumbnail(path, size=180):
    thumbs = path.parent / ".thumbs"
    t = thumbs / (path.stem + ".jpg")
    if not t.exists() or t.stat().st_mtime < path.stat().st_mtime:
        with Image.open(path) as im:
            im.draft("RGB", (size * 2, size * 2))
            im = R.shown(im, (size, size))
            im.save(t, "JPEG", quality=85)
    return t


def open_gallery(app, phone=False):
    """phone: start with the photos sent from phones instead of the pictures made here."""
    from moss_phone import UPLOADS
    gm = G()
    made = Path(app.out_dir.get() or gm.DEFAULT_OUT)
    folders = {"Pictures made here": made, "Photos from phones": made / UPLOADS}
    if not made.exists():
        messagebox.showinfo("Gallery", "The output folder doesn't exist yet.")
        return
    win, f = app.make_window(f"Gallery: {made}")
    win.geometry("1180x780")
    top = ttk.Frame(f)
    top.pack(fill="x")
    which = ttk.Combobox(top, state="readonly", width=20, values=list(folders))
    which.current(1 if phone else 0)
    which.pack(side="left", padx=(0, 12))
    ttk.Label(top, text="Search").pack(side="left")
    search = tk.StringVar()
    ttk.Entry(top, textvariable=search, width=40).pack(side="left", padx=6)
    model = ttk.Combobox(top, state="readonly", width=30,
                         values=["All models"] + [p["name"] for p in gm.PROFILES.values()])
    model.current(0)
    model.pack(side="left", padx=6)
    count = ttk.Label(top, text="Loading...", style="Hint.TLabel")
    count.pack(side="left", padx=12)
    outer = ttk.Frame(f)
    outer.pack(fill="both", expand=True, pady=(8, 0))
    canvas = tk.Canvas(outer, highlightthickness=0, background=app.colors.get("bg") or P.WINDOW_BG)
    bar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    grid = ttk.Frame(canvas)
    canvas.create_window(0, 0, anchor="nw", window=grid)
    grid.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind_all("<MouseWheel>", lambda e: canvas.winfo_exists() and canvas.yview_scroll(P.wheel_units(e), "units"))
    state = dict(items=[], photos={}, shown=0)
    PAGE, COLS = 60, 6

    def matches(it):
        q = search.get().strip().lower()
        m = model.get()
        return (not q or q in (it["prompt"] + " " + it["title"] + " " + it["path"].name).lower()) and \
               (m == "All models" or it["model"] == m)

    def menu_for(it, widget, e):
        menu = tk.Menu(app.root, tearoff=0)
        video = G().V.video_for(it["path"])
        if video:
            menu.add_command(label="Play the video", command=lambda: P.open_path(video))
        menu.add_command(label="Show in the main window", command=lambda: app.show_picture(it["path"]))
        if not video:
            menu.add_command(label="Reuse its prompt, size and seed", command=lambda: (
                app.apply_reuse(it["path"]), app.show_picture(it["path"])))
        menu.add_command(label="Animate (make a short video)...", command=lambda: G().V.open_dialog(app, it["path"]))
        menu.add_command(label="Edit this picture", command=lambda: edit_this(app, it["path"]))
        menu.add_command(label="Use as a reference picture", command=lambda: app.add_refs([it["path"]]))
        menu.add_command(label="Write a prompt from it", command=lambda: app.open_describe(it["path"]))
        menu.add_command(label="Open the still" if video else "Open", command=lambda: P.open_path(it["path"]))
        menu.add_command(label="Show in folder", command=lambda: P.show_in_folder(it["path"]))
        menu.tk_popup(e.x_root, e.y_root)

    def render():
        for w in grid.winfo_children():
            w.destroy()
        shown = [it for it in state["items"] if matches(it)][:state["shown"] or PAGE]
        for i, it in enumerate(shown):
            cell = ttk.Frame(grid, padding=4)
            cell.grid(row=i // COLS, column=i % COLS, sticky="n")
            photo = state["photos"].get(it["path"])
            lbl = ttk.Label(cell, image=photo, text="" if photo else "...", cursor="hand2", width=24 if not photo else 0)
            lbl.pack()
            name = it["title"] or it["path"].stem
            ttk.Label(cell, text=name[:30], style="Hint.TLabel", wraplength=180).pack()
            lbl.bind("<Button-1>", lambda e, it=it: app.show_picture(it["path"]))
            for ev in P.right_click_events():
                lbl.bind(ev, lambda e, it=it, w=lbl: menu_for(it, w, e))
            it["label"] = lbl
        total = sum(1 for it in state["items"] if matches(it))
        count.configure(text=f"{min(len(shown), total)} of {total} pictures. Click to open, right-click for more."
                        if state["items"] or which.current() == 0 else
                        "None yet. In the phone app, tap Add photos.")
        if total > len(shown):
            ttk.Button(grid, text="Show more", command=lambda: (state.update(shown=len(shown) + PAGE), render())).grid(
                row=len(shown) // COLS + 1, column=0, columnspan=COLS, pady=8)
        load_thumbs(shown)

    def load_thumbs(shown):
        todo = [it for it in shown if it["path"] not in state["photos"]]

        def work():
            return [(it, thumbnail(it["path"])) for it in todo]

        def done(pairs):
            for it, t in pairs:
                try:
                    with Image.open(t) as im:
                        state["photos"][it["path"]] = ImageTk.PhotoImage(im.copy())
                    if it.get("label") and it["label"].winfo_exists():
                        it["label"].configure(image=state["photos"][it["path"]], text="", width=0)
                except Exception:
                    pass
        if todo:
            run_in_thread(app, work, done, lambda m: None)

    def load():
        folder = folders[which.get()]

        def done(items):
            if win.winfo_exists() and folder == folders[which.get()]:       # not switched meanwhile
                state.update(items=items)
                render()
        run_in_thread(app, lambda: gallery_items(folder) if folder.exists() else [], done)

    def switch():
        state.update(items=[], shown=0, listing=listing())
        canvas.yview_moveto(0)
        load()

    def listing():
        try:
            return sorted((e.name, e.stat().st_mtime) for e in os.scandir(folders[which.get()])
                          if e.is_file() and e.name.lower().endswith((".png", ".jpg", ".jpeg"))
                          and not e.name.endswith((".engine.png", ".tmp.png")) and "_part" not in e.name)
        except OSError:
            return []

    def watch():
        """New or changed pictures (made by the main window, wallpaper of the day, phone access or another
        program) show up within a few seconds."""
        if not win.winfo_exists():
            return
        now = listing()
        if now != state.get("listing"):
            if state.get("listing") is not None:
                load()
            state["listing"] = now
        win.after(4000, watch)

    search.trace_add("write", lambda *a: render())
    model.bind("<<ComboboxSelected>>", lambda e: render())
    which.bind("<<ComboboxSelected>>", lambda e: switch())
    win.bind("<Destroy>", lambda e: e.widget is win and canvas.unbind_all("<MouseWheel>"))
    load()
    watch()


def edit_this(app, path):
    app.show_picture(path)
    app.mode.set("edit")
    app.on_mode_change()
    app.set_edit_src(path)
    app.prompt.delete("1.0", "end")
    app.prompt.focus_set()


# ---------------- phone access ----------------

def route_address():
    """The address this computer uses on its network (the one a DNS record for phones should point to)."""
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))      # a documentation-only address: nothing is sent
            return s.getsockname()[0]
    except OSError:
        return None


def local_addresses():
    import socket
    found = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.add(info[4][0])
    except OSError:
        pass
    if route_address():                     # works when the above doesn't
        found.add(route_address())
    return sorted(a for a in found if not a.startswith(("127.", "169.254.")))


def sessions_file():
    return G().HERE / "phone_sessions.json"


def cert_file():
    """The certificate and key phone access uses for HTTPS: a copy, kept where only this user can read it."""
    return P.private_dir() / "phone-certificate.pem"


def _stamps(paths):
    return [Path(x).stat().st_mtime for x in paths]


def _date(t):
    return time.strftime("%d %B %Y", time.localtime(t)).lstrip("0")


def refresh_certificate(app):
    """If the certificate file(s) chosen in the Phone access window have changed (a renewal saved over them),
    use the new ones. Returns a message for the status line, or None."""
    import moss_remote as R
    cfg = app.settings.get("remote", {})
    sources = cfg.get("cert_sources") or []
    if not cfg.get("https") or not sources:
        return None
    try:
        stamps = _stamps(sources)
    except OSError:                          # moved or not available: keep using the copy
        return None
    if stamps == cfg.get("cert_stamps"):
        return None
    cfg["cert_stamps"] = stamps              # whatever happens, don't retry until the files change again
    app.save_settings()
    staged = cert_file().with_name("phone-certificate.renewed.pem")
    try:
        info = R.import_certificate(staged, sources)
        if not R.name_covered(cfg.get("https_name", ""), info["names"]):
            raise R.CertError(f"it isn't for {cfg.get('https_name')}")
        os.replace(staged, cert_file())
    except (R.CertError, OSError) as e:
        staged.unlink(missing_ok=True)
        return f"Phone access: couldn't use the changed certificate file ({e}); still using the old one."
    server = getattr(app, "remote_server", None)
    if server and server.tls:
        try:
            server.reload_certificate()
        except Exception as e:
            return f"Phone access: couldn't switch to the renewed certificate: {e}"
    return f"Phone access is using the renewed certificate (valid until {_date(info['not_after'])})."


def certificate_warning(app):
    import moss_remote as R
    cfg = app.settings.get("remote", {})
    if not (cfg.get("enabled") and cfg.get("https")) or not cert_file().exists():
        return None
    try:
        days = (R.cert_info(cert_file())["not_after"] - time.time()) / 86400
    except Exception:
        return None
    if days < 0:
        return "Phone access: the HTTPS certificate has run out. Phones can't connect until you choose a new one."
    if days < 21:
        return (f"Phone access: the HTTPS certificate runs out in {int(days)} day{'s' if int(days) != 1 else ''}. "
                "Save the renewed one over the old file, or choose it under More > Phone access.")
    return None


def watch_certificate(app):
    """Every few hours: pick up a renewed certificate, and warn when it's about to run out."""
    if getattr(app, "watching_certificate", False):
        return
    app.watching_certificate = True

    def check():
        for message in (refresh_certificate(app), certificate_warning(app)):
            if message:
                app.status.configure(text=message)
        app.root.after(6 * 3600 * 1000, check)
    app.root.after(15000, check)


def login_args():
    """How to start the app minimized at sign-in (for phone access)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--minimized"]
    python = Path(sys.executable)
    if P.IS_WIN and (python.parent / "pythonw.exe").exists():
        python = python.parent / "pythonw.exe"       # no console window
    return [str(python), str(Path(__file__).resolve().parent / "moss_gui.py"), "--minimized"]


def start_remote(app):
    import moss_phone
    import moss_remote as R
    stop_remote(app)
    cfg = app.settings.get("remote", {})
    if not cfg.get("enabled") or not cfg.get("digest"):
        return None
    host = "0.0.0.0" if cfg.get("scope") == "network" else "127.0.0.1"
    port = int(cfg.get("port", 8780))
    tls = None
    if cfg.get("https"):
        refresh_certificate(app)
        if not cert_file().exists() or not cfg.get("https_name"):
            raise OSError("HTTPS is on, but there's no certificate or address name. Open More > Phone access.")
        tls = dict(path=str(cert_file()), name=cfg["https_name"])
    bridge = moss_phone.Bridge(app)
    server = R.RemoteServer(bridge, host, port, cfg["salt"], cfg["digest"], moss_phone.web_dir(), sessions_file(),
                            tls=tls)
    server.start()
    app.remote_server = server
    bridge.tick()
    return host, port


def stop_remote(app):
    server = getattr(app, "remote_server", None)
    if server:
        try:
            server.stop()
        except Exception:
            pass
        app.remote_server = None


def phone_urls(server):
    port = server.httpd.server_address[1] if server.httpd else server.port
    if server.host == "127.0.0.1":
        return [f"http://127.0.0.1:{port}/"]
    if server.tls:
        return [f"https://{server.tls['name']}" + ("" if port == 443 else f":{port}") + "/"]
    return [f"http://{a}:{port}/" for a in local_addresses()] or [f"http://<this computer's address>:{port}/"]


def open_remote(app):
    import moss_remote as R
    from moss_wall import PORT as WALL_PORT
    cfg = dict(enabled=False, scope="network", port=8780, https=False, https_name="")
    cfg.update(app.settings.get("remote", {}))
    win, f = app.make_window("Phone access")
    ttk.Label(f, text="Use MOSS Image Studio from your phone or tablet: make and edit pictures (including photos "
                      "from the phone), watch the queue and browse the gallery in its web browser. Everything still "
                      "runs on this computer's graphics card, so the app must be open here (it can be minimized). "
                      "Use it on your home network or through your WireGuard tunnel; it isn't meant for the open "
                      "internet.", wraplength=580, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")
    enabled = tk.BooleanVar(value=cfg["enabled"])
    ttk.Checkbutton(f, text="Turn on phone access", variable=enabled).grid(row=1, column=0, columnspan=3, sticky="w",
                                                                         pady=(10, 0))
    scope = tk.StringVar(value=cfg["scope"])
    ttk.Radiobutton(f, text="Phones on my network or WireGuard can connect", value="network",
                    variable=scope).grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
    ttk.Radiobutton(f, text="Only this computer (for testing)", value="pc", variable=scope).grid(
        row=3, column=0, columnspan=3, sticky="w")
    ttk.Label(f, text="Port").grid(row=4, column=0, sticky="w", pady=(8, 0))
    port = tk.IntVar(value=cfg["port"])
    ttk.Entry(f, textvariable=port, width=8).grid(row=4, column=1, sticky="w", pady=(8, 0))
    ttk.Label(f, text="Password" + (" (leave empty to keep the current one)" if cfg.get("digest") else "")).grid(
        row=5, column=0, columnspan=3, sticky="w", pady=(8, 0))
    pw1, pw2 = tk.StringVar(), tk.StringVar()
    ttk.Entry(f, textvariable=pw1, show="*", width=30).grid(row=6, column=0, columnspan=2, sticky="w")
    ttk.Entry(f, textvariable=pw2, show="*", width=30).grid(row=7, column=0, columnspan=2, sticky="w", pady=(4, 0))
    ttk.Label(f, text="(type it twice; changing it signs out every phone)", style="Hint.TLabel").grid(
        row=7, column=2, sticky="w")

    # ---- HTTPS with the user's own certificate ----
    https = tk.BooleanVar(value=cfg["https"])
    ttk.Checkbutton(f, text="Use HTTPS with my own certificate (for a domain I own)", variable=https).grid(
        row=8, column=0, columnspan=3, sticky="w", pady=(12, 0))
    ttk.Label(f, text="Certificate").grid(row=9, column=0, sticky="nw", padx=(24, 8), pady=(4, 0))
    cert_text = ttk.Label(f, text="", wraplength=380, justify="left")
    cert_text.grid(row=9, column=1, sticky="w", pady=(4, 0))
    ttk.Label(f, text="Address").grid(row=10, column=0, sticky="w", padx=(24, 8), pady=(4, 0))
    name = tk.StringVar(value=cfg["https_name"])
    name_entry = ttk.Entry(f, textvariable=name, width=34)
    name_entry.grid(row=10, column=1, sticky="w", pady=(4, 0))
    dns_text = ttk.Label(f, text="", style="Hint.TLabel", wraplength=540, justify="left")
    dns_text.grid(row=11, column=0, columnspan=3, sticky="w", padx=(24, 0), pady=(2, 0))
    staged = cert_file().with_name("phone-certificate.chosen.pem")
    chosen = dict(sources=None, info=None)       # a newly chosen certificate, used once Save is clicked
    try:
        current = R.cert_info(cert_file()) if cert_file().exists() else None
    except Exception:
        current = None

    def show_cert():
        info = chosen["info"] or current
        if not info:
            cert_text.configure(text="None chosen yet. It needs the certificate, its private key and (if they're "
                                     "separate) the CA bundle, as text files (.pem, .crt or .key).")
            return
        days = (info["not_after"] - time.time()) / 86400
        when = (f"ran out on {_date(info['not_after'])}" if days < 0 else
                f"valid until {_date(info['not_after'])} ({int(days)} days left)")
        cert_text.configure(text=f"{', '.join(info['names'][:3])} from {info['issuer']}, {when}" +
                            (". Not saved yet." if chosen["info"] else "."))

    def choose_cert():
        paths = filedialog.askopenfilenames(
            parent=win, title="Choose the certificate, its private key and CA bundle (one file or several)",
            filetypes=[("Certificate and key files", "*.pem *.crt *.cer *.key *.txt *.ca-bundle"),
                       ("All files", "*.*")])
        if not paths:
            return
        paths = list(paths)
        while True:
            try:
                info = R.import_certificate(staged, paths)
                break
            except R.CertError as e:
                if str(e) != "need key":
                    messagebox.showinfo("Phone access", str(e), parent=win)
                    return
                if not messagebox.askokcancel("Phone access", "That has the certificate but not its private key. "
                                              "Choose the private key file next.", parent=win):
                    return
                key = filedialog.askopenfilename(parent=win, title="Choose the private key for this certificate",
                                                 filetypes=[("Key files", "*.key *.pem *.txt"), ("All files", "*.*")])
                if not key:
                    return
                paths.append(key)
            except OSError as e:
                messagebox.showinfo("Phone access", f"Couldn't read that: {e}", parent=win)
                return
        if not info["chain"]:
            messagebox.showwarning("Phone access", "That has only the certificate itself, without your provider's "
                                   "intermediate (CA bundle) certificates. Many phones, Android ones especially, "
                                   "will refuse it. Choose again and include the CA bundle file too.", parent=win)
        chosen.update(sources=[str(Path(x).resolve()) for x in paths], info=info)
        if not name.get().strip():                # suggest this computer's name, like badger.example.com
            import socket
            wild = next((n for n in info["names"] if n.startswith("*.")), None)
            here = "".join(c for c in socket.gethostname().lower() if c.isalnum() or c == "-") or "moss"
            name.set(here + wild[1:] if wild else info["names"][0])
        show_cert()
        check_dns()

    ttk.Button(f, text="Choose...", command=choose_cert).grid(row=9, column=2, sticky="nw", pady=(4, 0))

    dns_job = dict(n=0)

    def check_dns(*_):
        """Look up the address name in a thread and say whether it points to this computer."""
        import socket
        host = name.get().strip().lower().rstrip(".")
        here = route_address()
        if not https.get() or not host:
            dns_text.configure(text="A name under your domain (like badger.example.com), with a DNS record "
                                    f"pointing to {here or 'this computer'}." if https.get() else "")
            return
        dns_job["n"] += 1
        job, result = dns_job["n"], []

        def look():
            try:
                result.append(sorted({i[4][0] for i in socket.getaddrinfo(host, None, socket.AF_INET)}))
            except OSError:
                result.append([])
        threading.Thread(target=look, daemon=True).start()

        def done():
            if dns_job["n"] != job or not win.winfo_exists():
                return
            if not result:
                win.after(200, done)
                return
            ips, mine = result[0], set(local_addresses())
            record = (f"Add an A record for {host} pointing to {here}: in your Pi-hole or router's local DNS "
                      "records (for phones that use it, at home or over WireGuard), or with your domain's DNS "
                      "provider (in Cloudflare, set it to DNS only, the grey cloud).")
            if ips and set(ips) & mine:
                dns_text.configure(text=f"Good: {host} points to {', '.join(ips)}, this computer.")
            elif ips:
                dns_text.configure(text=f"{host} points to {', '.join(ips)}, not this computer. " + record)
            else:
                dns_text.configure(text=f"{host} isn't in DNS yet. " + record)
        dns_text.configure(text=f"Looking up {host}...")
        win.after(200, done)

    name_entry.bind("<FocusOut>", check_dns)
    name_entry.bind("<Return>", check_dns)
    https.trace_add("write", lambda *_: check_dns())

    at_login = tk.BooleanVar(value=P.starts_at_login())
    ttk.Checkbutton(f, text=f"Start minimized when I sign in to {P.OS_NAME}", variable=at_login).grid(
        row=12, column=0, columnspan=3, sticky="w", pady=(12, 0))
    ttk.Label(f, text="So phones can use it any time this computer is on, without opening the app first.",
              style="Hint.TLabel", wraplength=560).grid(row=13, column=0, columnspan=3, sticky="w", padx=(24, 0))
    where = ttk.Label(f, text="", wraplength=580, justify="left")
    where.grid(row=14, column=0, columnspan=3, sticky="w", pady=(10, 0))
    tip = ttk.Label(f, text="", style="Hint.TLabel", wraplength=580, justify="left")
    tip.grid(row=15, column=0, columnspan=3, sticky="w", pady=(6, 0))

    def show_where():
        server = getattr(app, "remote_server", None)
        if not server:
            where.configure(text="Phone access is off.")
            tip.configure(text="")
            return
        secure = bool(server.tls) and server.host != "127.0.0.1"
        where.configure(text=f"On{', with HTTPS' if secure else ''}. Open this on your phone (and add it to the "
                        "home screen for an app icon):\n  " + "\n  ".join(phone_urls(server)) +
                        ("\nPicture wall (same password):\n  " + "\n  ".join(wall_urls(app)) if wall_urls(app)
                         else ""))
        tip.configure(text=(
            ("If Windows asks whether to allow network access, allow it on private networks. " if P.IS_WIN else
             "If macOS asks whether to accept incoming network connections, click Allow. ")
            if server.host != "127.0.0.1" else "") +
            ("Phones that open the old http:// address are sent to this one, but sign in again there (and add it "
             "to the home screen again). " if secure else "") +
            "Phones can reach this computer only while it's awake: the app keeps it awake while a picture is being "
            f"made, but {P.OS_NAME}'s sleep settings decide the rest of the time.")

    def copy_address():
        server = getattr(app, "remote_server", None)
        if server:
            app.root.clipboard_clear()
            app.root.clipboard_append(phone_urls(server)[0])

    def sign_out_all():
        try:
            sessions_file().unlink(missing_ok=True)
        except OSError:
            pass
        if getattr(app, "remote_server", None):
            try:
                start_remote(app)
            except OSError as e:
                messagebox.showerror("Phone access", f"Couldn't restart: {e}", parent=win)
        messagebox.showinfo("Phone access", "Every phone is signed out. They'll need the password again.", parent=win)

    def save():
        nonlocal current
        new = dict(cfg, enabled=enabled.get(), scope=scope.get(), https=https.get())
        try:
            new["port"] = int(port.get())
            if not 1024 <= new["port"] <= 65535:
                raise ValueError
        except (tk.TclError, ValueError):
            messagebox.showinfo("Phone access", "Use a port between 1024 and 65535.", parent=win)
            return
        changed_password = False
        if pw1.get() or pw2.get():
            if pw1.get() != pw2.get():
                messagebox.showinfo("Phone access", "The two passwords don't match.", parent=win)
                return
            if len(pw1.get()) < 8:
                messagebox.showinfo("Phone access", "Use at least 8 characters.", parent=win)
                return
            new["salt"], new["digest"] = R.hash_password(pw1.get())
            changed_password = True
        if new["enabled"] and not new.get("digest"):
            messagebox.showinfo("Phone access", "Set a password first.", parent=win)
            return
        if new["enabled"] and new["port"] == WALL_PORT:
            messagebox.showinfo("Phone access", f"The picture wall uses port {WALL_PORT}. Choose another one.",
                                parent=win)
            return
        host = name.get().strip().lower().rstrip(".")
        new["https_name"] = host
        if new["https"]:
            info = chosen["info"] or current
            if not info:
                messagebox.showinfo("Phone access", "Choose the certificate first (or untick HTTPS).", parent=win)
                return
            if not host or not R.name_covered(host, info["names"]):
                messagebox.showinfo("Phone access", f"Type the address phones will use. The certificate is for "
                                    f"{', '.join(info['names'])}, so it must be one of those (a * stands for one "
                                    "word, like moss).", parent=win)
                return
            if info["not_after"] < time.time():
                messagebox.showinfo("Phone access", "That certificate has run out. Choose the renewed one.",
                                    parent=win)
                return
        if chosen["info"]:
            try:
                os.replace(staged, cert_file())
            except OSError as e:
                messagebox.showerror("Phone access", f"Couldn't save the certificate: {e}", parent=win)
                return
            new["cert_sources"] = chosen["sources"]
            try:
                new["cert_stamps"] = _stamps(chosen["sources"])
            except OSError:
                new["cert_stamps"] = None
            current_info = chosen["info"]
            chosen.update(sources=None, info=None)
        else:
            current_info = current
        if at_login.get() != P.starts_at_login():
            try:
                P.start_at_login(at_login.get(), login_args())
            except Exception as e:
                messagebox.showerror("Phone access", f"Couldn't change starting at sign-in: {e}", parent=win)
        app.settings["remote"] = new
        cfg.clear()
        cfg.update(new)
        app.save_settings()
        pw1.set("")
        pw2.set("")
        if changed_password:
            sessions_file().unlink(missing_ok=True)
        try:
            start_remote(app) if new["enabled"] else stop_remote(app)
        except OSError as e:
            messagebox.showerror("Phone access", f"Couldn't start: {e}\n\nIs the port already in use?", parent=win)
        sync_wall(app)
        if new["https"]:
            watch_certificate(app)
        current = current_info
        show_cert()
        show_where()

    def cleanup(event):
        if event.widget is win:
            staged.unlink(missing_ok=True)
    win.bind("<Destroy>", cleanup)

    b = ttk.Frame(f)
    b.grid(row=16, column=0, columnspan=3, sticky="we", pady=(12, 0))
    ttk.Button(b, text="Copy address", command=copy_address).pack(side="left")
    ttk.Button(b, text="Sign out all phones", command=sign_out_all).pack(side="left", padx=(6, 0))
    ttk.Button(b, text="Close", command=win.destroy).pack(side="right")
    ttk.Button(b, text="Save", command=save).pack(side="right", padx=(0, 6))
    show_cert()
    check_dns()
    show_where()


# ---------------- the picture wall website ----------------

def sync_wall(app):
    """Keep the picture wall running: start it, restart it if it stopped, and let other devices connect only while
    phone access does. Window thread, every few seconds and when phone access changes."""
    import moss_phone
    import moss_wall as W
    remote = getattr(app, "remote_server", None)
    host = "0.0.0.0" if remote and remote.host == "0.0.0.0" else "127.0.0.1"
    if app.wall is None:
        app.wall = W.Wall(app)
        app.wall.folder = app.wall_folder = Path(app.out_dir.get().strip() or G().DEFAULT_OUT)
    folder = Path(app.out_dir.get().strip() or G().DEFAULT_OUT)
    if folder == app.wall_folder:            # the same as last time, so it isn't still being typed
        app.wall.folder = folder
    app.wall_folder = folder
    server = app.wall_server
    if server and server.host == host and server.alive():
        return
    stop_wall(app)
    server = W.WallServer(app.wall, host, moss_phone.web_dir(), lambda: getattr(app, "remote_server", None))
    try:
        server.start()
    except OSError as e:
        if not app.wall_error and not app.job:         # say it once, and keep trying
            app.status.configure(text=f"The picture wall is waiting for port {W.PORT}, which another program (or "
                                      "another copy of this app) is using.")
        app.wall_error = str(e)
        return
    if app.wall_error and not app.job:
        app.status.configure(text="The picture wall is on.")
    app.wall_server, app.wall_error = server, ""


def stop_wall(app):
    server, app.wall_server = app.wall_server, None
    if server:
        try:
            server.stop()
        except Exception:
            pass


def wall_urls(app):
    """Where other devices can open the picture wall (empty if they can't)."""
    server, remote = app.wall_server, getattr(app, "remote_server", None)
    if not server or not remote or server.host == "127.0.0.1":
        return []
    if remote.tls:
        return [f"https://{remote.tls['name']}:{server.port}/"]
    return [f"http://{a}:{server.port}/" for a in local_addresses()]


def open_wall(app):
    import webbrowser
    import moss_wall as W
    sync_wall(app)
    if not app.wall_server:
        messagebox.showinfo("Picture wall", f"The picture wall can't start, because port {W.PORT} is being used by "
                            "another program (or another copy of this app). Close it, and the wall starts by itself "
                            f"a few seconds later.\n\n{app.wall_error}")
        return
    webbrowser.open(f"http://127.0.0.1:{W.PORT}/")
    urls = wall_urls(app)
    if not app.job:
        app.status.configure(text="Picture wall opened. " + (
            f"Other devices: {' or '.join(urls)} (phone access password)" if urls else
            "To see it on other devices too, turn on phone access."))


# ---------------- the "More" menu ----------------

def more_menu(app, widget):
    menu = tk.Menu(app.root, tearoff=0)
    menu.add_command(label="Gallery...", command=lambda: open_gallery(app))
    menu.add_command(label="Photos from phones...", command=lambda: open_gallery(app, phone=True))
    menu.add_command(label="Picture wall (website)", command=lambda: open_wall(app))
    menu.add_command(label=f"Queue ({len(app.queue)} waiting)...", command=lambda: open_queue_window(app))
    menu.add_command(label="Advanced settings...", command=lambda: open_advanced(app))
    menu.add_separator()
    menu.add_command(label="Wallpaper of the day...", command=lambda: open_wotd(app))
    if "wallpaper_backup" in app.settings:
        menu.add_command(label="Put my previous wallpaper back", command=lambda: restore_wallpaper(app))
    menu.add_command(label="Phone access...", command=lambda: open_remote(app))
    menu.add_command(label="Reset section heights", command=app.reset_sections)
    menu.add_separator()
    menu.add_command(label="Check for updates...", command=app.open_updates)
    menu.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() - 10)


def start_from_menu(app, widget):
    menu = tk.Menu(app.root, tearoff=0)
    menu.add_command(label="An earlier picture (its prompt, size and seed)...", command=app.reuse_from_file)
    menu.add_command(label="Write a prompt from a picture...", command=lambda: app.open_describe(None))
    menu.add_command(label="Layout boxes (MOSS: put things in exact places)...", command=lambda: open_layout(app))
    menu.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())
