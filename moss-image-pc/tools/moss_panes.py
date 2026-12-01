"""Sections stacked in a column, with a divider under each one to drag up or down.

Stack    the column. One section (the filler) takes whatever height is left; the others keep their natural height
         until a divider is dragged. Heights chosen that way are remembered, and double-clicking a divider goes
         back to automatic.
Section  a titled box whose contents scroll when it's shorter than they are. Put widgets in section.body.
"""
import tkinter as tk
from tkinter import ttk

import moss_platform as P

GRIP = 9            # height of a divider


class Section(ttk.LabelFrame):
    def __init__(self, parent, text, padding=8, fill=False):
        """fill: the contents stretch when the section is taller than they are (something in them must use it)."""
        super().__init__(parent, text=text, padding=padding)
        self.fill = fill
        self.offset = 0
        self.shown = False                  # the scroll bar
        self.placed = None
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.on_bar)
        self.clip = ttk.Frame(self)         # shows the part of the contents that fits
        self.clip.pack(side="left", fill="both", expand=True)
        self.body = ttk.Frame(self.clip)
        self.body.place(x=0, y=0, relwidth=1)
        self.clip.bind("<Configure>", lambda e: self.arrange())
        self.body.bind("<Configure>", lambda e: self.measure())
        self.tag = f"Section{id(self)}"
        self.bind_class(self.tag, "<MouseWheel>", self.on_wheel)
        self.bind_class(self.tag, "<FocusIn>", lambda e: self.see(e.widget))

    def ready(self):
        """Call once the contents are in place: lets the mouse wheel scroll over them, and keeps the box being
        typed in visible."""
        def walk(w):
            if not isinstance(w, tk.Text):          # it has its own scrolling
                w.bindtags((self.tag,) + w.bindtags())
            for child in w.winfo_children():
                walk(child)
        walk(self.body)
        self.measure()

    @property
    def content(self):
        return self.body.winfo_reqheight()

    def measure(self):
        size = (self.body.winfo_reqwidth(), self.content)
        if (int(str(self.clip.cget("width")) or 0), int(str(self.clip.cget("height")) or 0)) != size:
            self.clip.configure(width=size[0], height=size[1])
        self.arrange()

    def full_width(self):
        """The width to ask for: room for the contents and the scroll bar, so showing it never cuts anything off."""
        return self.winfo_reqwidth() + (0 if self.shown else self.bar.winfo_reqwidth() + 4)

    def least(self):
        """The shortest useful height: the title and about a line."""
        return self.winfo_reqheight() - self.content + min(self.content, 26)

    def arrange(self):
        room = self.clip.winfo_height()
        if room <= 1:                               # not on screen yet
            return
        over = self.content - room
        show = over > 1
        if show != self.shown:
            self.shown = show
            if show:
                self.bar.pack(side="right", fill="y", padx=(4, 0), before=self.clip)
            else:
                self.bar.pack_forget()
        self.offset = max(0, min(self.offset, over))
        height = room if self.fill and not show else ""
        if self.placed != (self.offset, height):
            self.placed = (self.offset, height)
            self.body.place_configure(y=-self.offset, height=height)
        total = max(self.content, 1)
        self.bar.set(self.offset / total, min(1, (self.offset + room) / total))

    def scroll_to(self, offset):
        self.offset = int(offset)
        self.arrange()

    def on_bar(self, action, amount, unit=None):
        if action == "moveto":
            self.scroll_to(float(amount) * self.content)
        else:
            step = self.clip.winfo_height() - 20 if unit == "pages" else 24
            self.scroll_to(self.offset + int(float(amount)) * max(step, 24))

    def on_wheel(self, event):
        if not self.shown:
            return None
        self.scroll_to(self.offset + P.wheel_units(event) * 24)
        return "break"                  # or the wheel would also change the choice in a drop-down list

    def see(self, widget):
        if not self.shown:
            return
        try:
            top = widget.winfo_rooty() - self.body.winfo_rooty()
            bottom = top + widget.winfo_height()
        except (tk.TclError, AttributeError):
            return
        room = self.clip.winfo_height()
        if top < self.offset:
            self.scroll_to(top - 2)
        elif bottom > self.offset + room:
            self.scroll_to(bottom - room + 2)


def fit(targets, mins, filler, room):
    """Heights for the sections in a column `room` tall: their target heights, with the filler taking the rest.
    When they don't fit, the last ones give up height first, down to their minimum."""
    heights = [max(t, m) for t, m in zip(targets, mins)]
    heights[filler] = room - sum(h for i, h in enumerate(heights) if i != filler)
    short = mins[filler] - heights[filler]
    if short > 0:
        heights[filler] = mins[filler]
        for i in reversed(range(len(heights))):
            if i != filler and short > 0:
                give = min(short, heights[i] - mins[i])
                heights[i] -= give
                short -= give
    return heights


def drag(heights, mins, k, dy):
    """Heights after moving the divider under section k by dy. The section on the side it moves towards gives up
    height, then the ones beyond it, each down to its minimum."""
    heights = list(heights)
    grows, giving = (k, range(k + 1, len(heights))) if dy > 0 else (k + 1, range(k, -1, -1))
    left = abs(dy)
    for i in giving:
        give = max(0, min(left, heights[i] - mins[i]))
        heights[i] -= give
        heights[grows] += give
        left -= give
    return heights


class Stack(ttk.Frame):
    def __init__(self, parent, saved=None, on_change=None):
        """saved: {name: height} from chosen(). on_change is called when heights were changed by hand."""
        super().__init__(parent)
        self.items = []                     # dicts: name, widget, least (a function), filler, shown, height
        self.grips = []
        self.saved = {k: v for k, v in (saved if isinstance(saved, dict) else {}).items()
                      if isinstance(v, int) and not isinstance(v, bool) and 0 < v < 10000}
        self.on_change = on_change
        self.colors = ("#a0a0a0", "#0067c0")
        self.pending = None
        self.start = None                   # while dragging
        self.moved = False
        self.bind("<Configure>", lambda e: self.relayout())

    def add(self, name, widget, least=None, filler=False, shown=True):
        """Add a section at the bottom. least() gives its smallest height (a Section knows its own)."""
        self.items.append(dict(name=name, widget=widget, least=least or widget.least, filler=filler, shown=shown,
                               height=0))
        widget.bind("<Configure>", lambda e: self.relayout_soon(), add="+")
        if isinstance(widget, Section):     # its contents can change size without the section itself changing
            widget.body.bind("<Configure>", lambda e: self.relayout_soon(), add="+")

    def show(self, name, shown=True):
        for it in self.items:
            if it["name"] == name:
                it["shown"] = shown
        self.relayout()

    def chosen(self):
        """The heights chosen by dragging, to save and pass back as saved."""
        return dict(self.saved)

    def reset(self, event=None):
        self.saved.clear()
        self.relayout()
        if self.on_change:
            self.on_change()

    def set_colors(self, normal, active):
        self.colors = (normal, active)
        for g in self.grips:
            g.mark.configure(background=normal)

    # ---------------- layout ----------------
    def relayout_soon(self):
        if not self.pending:                    # twice, so Tk has worked out the new natural sizes by then
            self.pending = self.after_idle(lambda: self.after_idle(self.relayout))

    def target(self, it):
        return self.saved.get(it["name"]) or it["widget"].winfo_reqheight()

    def relayout(self):
        self.pending = None
        items = [it for it in self.items if it["shown"]]
        if not items:
            return
        width = max(it["widget"].full_width() if isinstance(it["widget"], Section) else it["widget"].winfo_reqwidth()
                    for it in items)
        tall = sum(it["widget"].winfo_reqheight() for it in items if not it["filler"]) + 300
        if (int(str(self.cget("width")) or 0), int(str(self.cget("height")) or 0)) != (width, tall):
            self.configure(width=width, height=tall)
        room = self.winfo_height() - GRIP * (len(items) - 1)
        if self.winfo_height() <= 1:            # not on screen yet
            return
        filler = next(i for i, it in enumerate(items) if it["filler"])
        self.place_all(items, fit([self.target(it) for it in items], [it["least"]() for it in items], filler, room))

    def place_all(self, items, heights):
        while len(self.grips) < len(items) - 1:
            self.grips.append(Grip(self, len(self.grips)))
        for it in self.items:
            if not it["shown"]:
                it["widget"].place_forget()
        y = 0
        for i, (it, h) in enumerate(zip(items, heights)):
            it["height"] = h
            it["widget"].place(x=0, y=y, relwidth=1, height=max(h, 1))
            y += h
            if i < len(items) - 1:
                self.grips[i].place(x=0, y=y, relwidth=1, height=GRIP)
                y += GRIP
        for g in self.grips[len(items) - 1:]:
            g.place_forget()

    # ---------------- dragging ----------------
    def drag_start(self):
        items = [it for it in self.items if it["shown"]]
        self.start = (items, [it["height"] for it in items], [it["least"]() for it in items], dict(self.saved))
        self.moved = False

    def drag_to(self, k, dy):
        if not self.start:
            return
        items, heights, mins, saved = self.start
        if k + 1 >= len(items) or not (dy or self.moved):
            return
        self.moved = True
        new = drag(heights, mins, k, dy)
        self.saved = dict(saved)
        for it, h in zip(items, new):
            if not it["filler"] and h != self.target(it):       # moved, or squeezed by a short window
                self.saved[it["name"]] = h
        self.relayout()

    def drag_end(self):
        moved = self.start and self.start[3] != self.saved
        self.start = None
        if moved and self.on_change:
            self.on_change()


class Grip(ttk.Frame):
    """The divider between two sections: a short bar that lights up under the mouse."""

    def __init__(self, stack, k):
        super().__init__(stack, cursor="sb_v_double_arrow", height=GRIP)
        self.stack, self.k, self.y0 = stack, k, 0
        self.mark = tk.Frame(self, background=stack.colors[0], cursor="sb_v_double_arrow")
        self.mark.place(relx=0.5, rely=0.5, anchor="center", width=56, height=3)
        for w in (self, self.mark):
            w.bind("<Enter>", lambda e: self.light(True))
            w.bind("<Leave>", lambda e: self.light(False))
            w.bind("<ButtonPress-1>", self.press)
            w.bind("<B1-Motion>", lambda e: stack.drag_to(self.k, e.y_root - self.y0))
            w.bind("<ButtonRelease-1>", self.release)
            w.bind("<Double-Button-1>", stack.reset)

    def light(self, on):
        if not self.stack.start:
            self.mark.configure(background=self.stack.colors[1 if on else 0])

    def press(self, event):
        self.y0 = event.y_root
        self.light(True)
        self.stack.drag_start()

    def release(self, event):
        self.stack.drag_end()
        inside = self.winfo_containing(event.x_root, event.y_root) in (self, self.mark)
        self.light(inside)
