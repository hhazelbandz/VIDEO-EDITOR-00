"""Chicago Beats Studio (BeatForge engine): timeline editor UI (Tkinter: ships with Python, works on Windows 7/8)."""
import glob
import json
import os
import queue
import threading
import tkinter as tk
from dataclasses import asdict
from tkinter import ttk, filedialog, messagebox

from PIL import ImageTk

from .audio import BANDS
from .paths import app_dir
from .reactor import Reactor
from . import render as R, timeline as T, captions as C, theme as TH

MEDIA = [("Video or image", "*.mp4 *.mov *.mkv *.avi *.webm *.wmv *.m4v *.png *.jpg *.jpeg *.bmp"), ("All", "*.*")]
AUDIO = [("Audio", "*.mp3 *.wav *.flac *.m4a *.aac *.ogg"), ("All", "*.*")]
COL = {"clip": "#1b5e8a", "region": TH.ACCENT, "cap": "#8a6d0b", "music": "#1f8a3c"}
EDGE = {"clip": TH.CYAN, "region": "#FF6B88", "cap": TH.GOLD, "music": TH.GREEN}
RULER_H, LANE_H, LEFT = 24, 36, 6
LANES = ["VIDEO", "HIGHLIGHT FX", "CAPTIONS", "MUSIC"]


def load_json_folder(name):
    out = {}
    for p in sorted(glob.glob(os.path.join(app_dir(), name, "*.json"))):
        try:
            with open(p) as f:
                d = json.load(f)
            out[d.get("name", os.path.basename(p))] = (p, d)
        except Exception:
            pass
    return out


class App(tk.Tk):
    def __init__(self):
        tk.Tk.__init__(self)
        self.title("Chicago Beats Studio")
        self.geometry("1280x780")
        self.minsize(1100, 680)
        TH.apply_theme(self)
        self.p = T.new_project()
        self.path = None
        self.sel = None
        self.pps = 60.0
        self.playhead = 0.0
        self.an = None
        self.drag = None
        self.after_id = None
        self.cancel_flag = False
        self.q = queue.Queue()
        self.styles = C.load_styles()
        self.presets = load_json_folder("presets")
        self.effects = load_json_folder("effects")
        self._photo = None
        self._build()
        self._poll()
        self.show_inspector()
        self.redraw()

    # ---------------- layout ----------------
    def _build(self):
        head = ttk.Frame(self)
        head.pack(fill="x", padx=10, pady=(8, 2))
        ttk.Label(head, text="Chicago ", style="Brand.TLabel").pack(side="left")
        ttk.Label(head, text="Beats ", style="BrandRed.TLabel").pack(side="left")
        ttk.Label(head, text="Studio", style="Brand.TLabel").pack(side="left")
        ttk.Button(head, text="EXPORT MP4", style="Accent.TButton", command=self.export).pack(side="right")
        ttk.Button(head, text="Cancel", command=lambda: setattr(self, "cancel_flag", True)).pack(side="right", padx=6)
        ttk.Button(head, text="Analyze audio (Beat Sync)", command=self.run_analyze).pack(side="right", padx=6)
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=10, pady=4)
        groups = [
            [("Open", self.open_project), ("Save", self.save_project)],
            [("Add clips", self.add_clips), ("Add music", self.add_music)],
            [("Split at playhead", self.split_clip)],
            [("New caption", self.new_caption), ("Auto-captions", self.auto_captions), ("Import SRT", self.import_srt)],
            [("Zoom +", lambda: self.zoom(1.4)), ("Zoom -", lambda: self.zoom(0.7))],
        ]
        for gi, grp in enumerate(groups):
            if gi:
                tk.Frame(bar, width=1, bg=TH.BORDER).pack(side="left", fill="y", padx=6, pady=2)
            for text, fn in grp:
                ttk.Button(bar, text=text, command=fn).pack(side="left", padx=2)
        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True, padx=10)
        self.prev = tk.Label(mid, text="Preview", bg="#000000", fg=TH.MUTED, font=TH.FONT,
                            width=60, height=18, highlightthickness=1, highlightbackground=TH.ACCENT)
        self.prev.pack(side="left", padx=4, anchor="n")
        self.insp = ttk.LabelFrame(mid, text=" Inspector ", padding=8)
        self.insp.pack(side="left", fill="both", expand=True, padx=8)
        tl = ttk.Frame(self)
        tl.pack(fill="x", padx=10, pady=4)
        self.tl = tk.Canvas(tl, height=RULER_H + LANE_H * len(LANES) + 8, bg=TH.BG, highlightthickness=1, highlightbackground=TH.ACCENT)
        sb = ttk.Scrollbar(tl, orient="horizontal", command=self.tl.xview)
        self.tl.configure(xscrollcommand=sb.set)
        self.tl.pack(fill="x")
        sb.pack(fill="x")
        self.tl.bind("<Button-1>", self.on_press)
        self.tl.bind("<B1-Motion>", self.on_motion)
        self.tl.bind("<ButtonRelease-1>", self.on_release)
        self.tl.bind("<Delete>", lambda e: self.delete_sel())
        self.bar = ttk.Progressbar(self, maximum=1.0)
        self.bar.pack(fill="x", padx=10)
        self.status = ttk.Label(self, style="Status.TLabel", text="Add clips, then drag on the HIGHLIGHT FX lane to pick a section that reacts to the audio.")
        self.status.pack(anchor="w", padx=8, pady=2)

    # ---------------- helpers ----------------
    def X(self, t):
        return LEFT + t * self.pps

    def say(self, msg):
        self.status.config(text=msg)

    def run_bg(self, fn, done):
        def work():
            try:
                self.q.put(("done", done, fn()))
            except R.Cancelled:
                self.q.put(("msg", "Cancelled."))
            except Exception as ex:
                self.q.put(("err", str(ex)))
        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                m = self.q.get_nowait()
                if m[0] == "done":
                    m[1](m[2])
                elif m[0] == "prog":
                    self.bar["value"] = m[1]
                elif m[0] == "msg":
                    self.say(m[1])
                elif m[0] == "err":
                    self.say("Error")
                    messagebox.showerror("Chicago Beats Studio", m[1])
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def default_reactor(self):
        if self.presets:
            d = dict(self.presets[sorted(self.presets)[0]][1])
        else:
            d = asdict(Reactor())
        return asdict(T.reactor_of(d))

    def effect_name(self, reactor):
        fx = reactor.get("effects") or [{}]
        for name, (_, m) in self.effects.items():
            if m["effect"] == fx[0].get("effect") and m.get("params", {}) == fx[0].get("params", {}):
                return name
        return "(custom)"

    # ---------------- project actions ----------------
    def add_clips(self):
        for path in filedialog.askopenfilenames(filetypes=MEDIA):
            try:
                if not self.p["clips"]:
                    w, h, _ = R.probe(path) if R.is_video(path) else (*__import__("PIL.Image", fromlist=["x"]).open(path).size, 0)
                    self.p["size"] = list(R.fit(w, h, 1280))
                self.p["clips"].append(T.make_clip(path))
            except Exception as ex:
                messagebox.showerror("Chicago Beats Studio", "%s\n\n%s" % (path, ex))
        self.an = None
        self.redraw()
        self.update_preview()

    def add_music(self):
        f = filedialog.askopenfilename(filetypes=AUDIO)
        if f:
            try:
                dur = T.media_duration(f)
            except Exception:
                dur = 30.0
            self.p["music"] = {"file": f, "offset": 0.0, "volume": 0.8, "duck": True, "dur": dur}
            self.an = None
            self.sel = ("music", 0)
            self.show_inspector()
            self.redraw()

    def new_caption(self, start=None, end=None):
        s = self.playhead if start is None else start
        self.p["captions"].append({"text": "New caption", "start": s, "end": end or s + 2.0, "style": "Bold Pop"})
        self.sel = ("cap", len(self.p["captions"]) - 1)
        self.show_inspector()
        self.redraw()

    def clip_at_playhead(self):
        spans, _ = T.layout(self.p)
        for i, (s, e, _) in enumerate(spans):
            if s <= self.playhead < e:
                return i, s
        return None, 0

    def auto_captions(self):
        i = self.sel[1] if self.sel and self.sel[0] == "clip" else self.clip_at_playhead()[0]
        if i is None:
            return messagebox.showinfo("Chicago Beats Studio", "Click a clip (or put the playhead on one) first.")
        c = self.p["clips"][i]
        s = T.layout(self.p)[0][i][0]
        tr = messagebox.askyesno("Translate", "Translate speech to English?\n(No = captions in the spoken language)")
        self.say("Transcribing (first run downloads a model, this can take a while)...")
        self.run_bg(lambda: C.shift(C.transcribe(c["media"], translate=tr), s - c["in"], c["in"], c["out"]),
                    self.captions_ready)

    def captions_ready(self, caps):
        for c in caps:
            c["style"] = "Karaoke Yellow"
        self.p["captions"].extend(caps)
        self.say("Added %d captions." % len(caps))
        self.redraw()

    def import_srt(self):
        f = filedialog.askopenfilename(filetypes=[("Subtitles", "*.srt")])
        if f:
            caps = C.parse_srt(f)
            for c in caps:
                c["style"] = "Bold Pop"
            self.p["captions"].extend(caps)
            self.say("Imported %d captions." % len(caps))
            self.redraw()

    def split_clip(self):
        i, s = self.clip_at_playhead()
        if i is None:
            return
        c = self.p["clips"][i]
        local = c["in"] + (self.playhead - s)
        if not (c["in"] + 0.1 < local < c["out"] - 0.1):
            return
        b = json.loads(json.dumps(c))
        b["in"], b["transition"] = local, {"type": "none", "duration": 0.5}
        c["out"] = local
        self.p["clips"].insert(i + 1, b)
        self.sel = ("clip", i)
        self.show_inspector()
        self.redraw()

    def delete_sel(self):
        if not self.sel:
            return
        k, i = self.sel
        if k == "clip":
            del self.p["clips"][i]
        elif k == "region":
            del self.p["regions"][i]
        elif k == "cap":
            del self.p["captions"][i]
        else:
            self.p["music"] = None
        self.sel = None
        self.an = None if k in ("clip", "music") else self.an
        self.show_inspector()
        self.redraw()

    def move_clip(self, d):
        k, i = self.sel
        j = i + d
        if 0 <= j < len(self.p["clips"]):
            cl = self.p["clips"]
            cl[i], cl[j] = cl[j], cl[i]
            self.sel = ("clip", j)
            self.an = None
            self.show_inspector()
            self.redraw()

    def open_project(self):
        f = filedialog.askopenfilename(filetypes=[("BeatForge project", "*.bfp *.json")])
        if f:
            self.p, self.path, self.sel, self.an = T.load_project(f), f, None, None
            self.show_inspector()
            self.redraw()
            self.update_preview()

    def save_project(self):
        f = self.path or filedialog.asksaveasfilename(defaultextension=".bfp", filetypes=[("BeatForge project", "*.bfp")])
        if f:
            T.save_project(self.p, f)
            self.path = f
            self.say("Saved " + f)

    def run_analyze(self):
        if not self.p["clips"]:
            return
        self.say("Analyzing audio...")
        self.run_bg(lambda: T.analyze(self.p)[0], self.analyzed)

    def analyzed(self, an):
        self.an = an
        self.say("Audio analyzed. The pink line in the HIGHLIGHT lane shows the beat. Preview now reacts to the audio.")
        self.redraw()
        self.update_preview()

    def export(self):
        if not self.p["clips"]:
            return messagebox.showinfo("Chicago Beats Studio", "Add a clip first.")
        out = filedialog.asksaveasfilename(defaultextension=".mp4", filetypes=[("MP4", "*.mp4")])
        if not out:
            return
        self.cancel_flag = False
        self.say("Rendering...")
        prog = lambda v: self.q.put(("prog", v))
        self.run_bg(lambda: T.render_project(self.p, out, progress=prog, cancel=lambda: self.cancel_flag),
                    lambda o: (self.say("Done: " + o), messagebox.showinfo("Chicago Beats Studio", "Saved:\n" + o)))

    def zoom(self, k):
        self.pps = max(8.0, min(400.0, self.pps * k))
        self.redraw()

    # ---------------- preview ----------------
    def set_playhead(self, t):
        self.playhead = max(0.0, t)
        self.redraw()
        if self.after_id:
            self.after_cancel(self.after_id)
        self.after_id = self.after(250, self.update_preview)

    def update_preview(self):
        if not self.p["clips"]:
            return
        t, an = self.playhead, self.an
        self.run_bg(lambda: T.preview_frame(self.p, t, an, self.styles), self.show_preview)

    def show_preview(self, img):
        self._photo = ImageTk.PhotoImage(img)
        self.prev.config(image=self._photo)

    # ---------------- timeline drawing ----------------
    def items(self, lane):
        if lane == 0:
            return [("clip", i, s, e) for i, (s, e, _) in enumerate(T.layout(self.p)[0])]
        if lane == 1:
            return [("region", i, r["start"], r["end"]) for i, r in enumerate(self.p["regions"])]
        if lane == 2:
            return [("cap", i, c["start"], c["end"]) for i, c in enumerate(self.p["captions"])]
        m = self.p.get("music")
        return [("music", 0, m["offset"], m["offset"] + m.get("dur", 30))] if m and m.get("file") else []

    def label(self, kind, i):
        if kind == "clip":
            return os.path.basename(self.p["clips"][i]["media"])
        if kind == "region":
            return self.effect_name(self.p["regions"][i]["reactor"])
        if kind == "cap":
            return self.p["captions"][i]["text"]
        return os.path.basename(self.p["music"]["file"])

    def redraw(self):
        c = self.tl
        c.delete("all")
        total = T.layout(self.p)[1]
        width = int(self.X(max(total, 10) + 5))
        c.configure(scrollregion=(0, 0, width, RULER_H + LANE_H * len(LANES) + 8))
        step = 1 if self.pps >= 40 else 5 if self.pps >= 12 else 15
        for s in range(0, int(width / self.pps) + 1, step):
            c.create_line(self.X(s), 0, self.X(s), RULER_H, fill=TH.BORDER)
            c.create_text(self.X(s) + 3, 8, text="%d:%02d" % (s // 60, s % 60), anchor="w", fill=TH.MUTED, font=("Segoe UI", 8))
        for lane, name in enumerate(LANES):
            y = RULER_H + lane * LANE_H
            c.create_rectangle(0, y, width, y + LANE_H - 2, fill=TH.PANEL, outline="")
            c.create_text(4, y + 3, text=name, anchor="nw", fill=TH.MUTED, font=("Segoe UI", 8, "bold"))
            kind = ["clip", "region", "cap", "music"][lane]
            for k, i, s, e in self.items(lane):
                sel = self.sel == (k, i)
                c.create_rectangle(self.X(s), y + 12, self.X(e), y + LANE_H - 4, fill=COL[k],
                                   outline="white" if sel else EDGE[k], width=2)
                c.create_text(self.X(s) + 4, y + 22, text=self.label(k, i), anchor="w", fill="white", font=("Segoe UI", 9, "bold"))
        if self.an is not None:
            curve = self.an.curve(Reactor())
            fps = int(self.p.get("fps", 30))
            st = max(1, len(curve) // 2000)
            y0 = RULER_H + LANE_H
            pts = []
            for i in range(0, len(curve), st):
                pts += [self.X(i / float(fps)), y0 + LANE_H - 6 - float(curve[i]) * (LANE_H - 12)]
            if len(pts) >= 4:
                c.create_line(*pts, fill=TH.CYAN)
        if self.drag and self.drag.get("kind") == "new":
            a, b = sorted((self.drag["t0"], self.drag["t1"]))
            y = RULER_H + self.drag["lane"] * LANE_H
            c.create_rectangle(self.X(a), y + 12, self.X(b), y + LANE_H - 4, outline="white", dash=(3, 2))
        c.create_line(self.X(self.playhead), 0, self.X(self.playhead), RULER_H + LANE_H * len(LANES), fill=TH.ACCENT, width=2)

    # ---------------- mouse ----------------
    def pos(self, ev):
        x, y = self.tl.canvasx(ev.x), self.tl.canvasy(ev.y)
        return x, y, max(0.0, (x - LEFT) / self.pps)

    def on_press(self, ev):
        self.tl.focus_set()
        x, y, t = self.pos(ev)
        if y < RULER_H:
            self.drag = {"kind": "scrub"}
            return self.set_playhead(t)
        lane = int((y - RULER_H) // LANE_H)
        if lane >= len(LANES):
            return
        for k, i, s, e in self.items(lane):
            near_l, near_r = abs(x - self.X(s)) < 6, abs(x - self.X(e)) < 6
            if s <= t <= e or near_l or near_r:
                mode = "move" if k in ("clip", "music") else ("l" if near_l else "r" if near_r else "move")
                self.sel = (k, i)
                self.drag = {"kind": mode, "item": (k, i), "t0": t, "orig": (s, e)}
                self.show_inspector()
                return self.redraw()
        self.sel = None
        self.drag = {"kind": "new", "lane": lane, "t0": t, "t1": t} if lane in (1, 2) else None
        self.show_inspector()
        self.redraw()

    def on_motion(self, ev):
        d = self.drag
        if not d:
            return
        x, y, t = self.pos(ev)
        if d["kind"] == "scrub":
            return self.set_playhead(t)
        if d["kind"] == "new":
            d["t1"] = t
            return self.redraw()
        k, i = d["item"]
        if k == "clip":
            return
        s, e = d["orig"]
        dt = t - d["t0"]
        if d["kind"] == "move":
            ns = max(0.0, s + dt)
            ne = ns + (e - s)
        elif d["kind"] == "l":
            ns, ne = max(0.0, min(s + dt, e - 0.1)), e
        else:
            ns, ne = s, max(e + dt, s + 0.1)
        if k == "music":
            self.p["music"]["offset"] = ns
            self.an = None
        elif k == "region":
            self.p["regions"][i]["start"], self.p["regions"][i]["end"] = ns, ne
        else:
            self.p["captions"][i]["start"], self.p["captions"][i]["end"] = ns, ne
        self.redraw()

    def on_release(self, ev):
        d, self.drag = self.drag, None
        if not d:
            return
        if d["kind"] == "new" and abs(d["t1"] - d["t0"]) > 0.2:
            a, b = sorted((d["t0"], d["t1"]))
            if d["lane"] == 1:
                self.p["regions"].append({"start": a, "end": b, "reactor": self.default_reactor()})
                self.sel = ("region", len(self.p["regions"]) - 1)
                self.say("Highlighted %.1fs-%.1fs. Pick an effect in the inspector." % (a, b))
            else:
                return self.new_caption(a, b)
            self.show_inspector()
        elif d["kind"] in ("move", "l", "r"):
            self.show_inspector()
        elif d["kind"] == "scrub":
            self.update_preview()
        self.redraw()

    # ---------------- inspector ----------------
    def clear_insp(self):
        for w in self.insp.winfo_children():
            w.destroy()
        self._r = 0

    def row(self, label, var, values=None):
        ttk.Label(self.insp, text=label).grid(row=self._r, column=0, sticky="w", padx=4, pady=2)
        if values:
            w = ttk.Combobox(self.insp, textvariable=var, values=values, state="readonly", width=24)
        else:
            w = ttk.Entry(self.insp, textvariable=var, width=26)
        w.grid(row=self._r, column=1, sticky="w")
        self._r += 1
        return w

    def slider(self, label, var, lo, hi):
        ttk.Label(self.insp, text=label).grid(row=self._r, column=0, sticky="w", padx=4)
        txt = tk.StringVar(value="%.2f" % var.get())
        ttk.Scale(self.insp, variable=var, from_=lo, to=hi, length=200,
                  command=lambda v: txt.set("%.2f" % float(v))).grid(row=self._r, column=1, sticky="w")
        ttk.Label(self.insp, textvariable=txt, width=6).grid(row=self._r, column=2)
        self._r += 1

    def buttons(self, apply_fn, extra=()):
        f = ttk.Frame(self.insp)
        f.grid(row=self._r, column=0, columnspan=3, pady=6, sticky="w")
        ttk.Button(f, text="Apply", command=apply_fn).pack(side="left", padx=2)
        for text, fn in extra:
            ttk.Button(f, text=text, command=fn).pack(side="left", padx=2)
        ttk.Button(f, text="Delete", command=self.delete_sel).pack(side="left", padx=2)

    def show_inspector(self):
        self.clear_insp()
        if not self.sel:
            self.insp.config(text=" Project ")
            self.fps_v = tk.StringVar(value=str(self.p["fps"]))
            self.w_v = tk.StringVar(value=str(self.p["size"][0]))
            self.h_v = tk.StringVar(value=str(self.p["size"][1]))
            self.row("FPS", self.fps_v)
            self.row("Width", self.w_v)
            self.row("Height", self.h_v)

            def ap():
                self.p["fps"], self.p["size"] = int(self.fps_v.get()), [int(self.w_v.get()), int(self.h_v.get())]
                self.an = None
                self.update_preview()
            ttk.Button(self.insp, text="Apply", command=ap).grid(row=self._r, column=0, pady=6)
            ttk.Label(self.insp, text="Tip: drag on the HIGHLIGHT FX lane to pick a section that reacts to the audio.\n"
                                      "Drag on CAPTIONS to add text. Click the ruler to move the playhead.",
                      wraplength=420, justify="left").grid(row=self._r + 1, column=0, columnspan=3, sticky="w", padx=4)
            return
        k, i = self.sel
        getattr(self, "insp_" + k)(i)

    def insp_clip(self, i):
        c = self.p["clips"][i]
        self.insp.config(text="Clip: " + os.path.basename(c["media"]))
        v = {"in": tk.StringVar(value="%.2f" % c["in"]), "out": tk.StringVar(value="%.2f" % c["out"]),
             "tt": tk.StringVar(value=c["transition"]["type"]), "td": tk.StringVar(value=str(c["transition"]["duration"])),
             "vol": tk.StringVar(value=str(c.get("volume", 1.0))), "mute": tk.BooleanVar(value=c.get("mute", False))}
        self.row("In (s)", v["in"])
        self.row("Out (s)", v["out"])
        self.row("Transition into clip", v["tt"], T.TRANSITIONS)
        self.row("Transition length", v["td"])
        self.row("Volume", v["vol"])
        ttk.Checkbutton(self.insp, text="Mute clip audio", variable=v["mute"]).grid(row=self._r, column=1, sticky="w")
        self._r += 1

        def ap():
            c["in"], c["out"] = float(v["in"].get()), float(v["out"].get())
            c["transition"] = {"type": v["tt"].get(), "duration": float(v["td"].get())}
            c["volume"], c["mute"] = float(v["vol"].get()), bool(v["mute"].get())
            self.an = None
            self.redraw()
            self.update_preview()
        self.buttons(ap, [("Move <", lambda: self.move_clip(-1)), ("Move >", lambda: self.move_clip(1))])

    def insp_region(self, i):
        reg = self.p["regions"][i]
        r = reg["reactor"]
        self.insp.config(text="Highlight effect (audio-reactive, no keyframes)")
        v = {"s": tk.StringVar(value="%.2f" % reg["start"]), "e": tk.StringVar(value="%.2f" % reg["end"]),
             "preset": tk.StringVar(value=r.get("name", "")), "fx": tk.StringVar(value=self.effect_name(r)),
             "band": tk.StringVar(value=r.get("band", "bass"))}
        s = {k: tk.DoubleVar(value=r.get(k, d)) for k, d in
             [("attack_ms", 30.0), ("release_ms", 180.0), ("sensitivity", 1.0), ("threshold", 0.0)]}
        self.row("Start (s)", v["s"])
        self.row("End (s)", v["e"])
        pc = self.row("Load preset", v["preset"], sorted(self.presets))
        pc.bind("<<ComboboxSelected>>", lambda e: self.load_preset(i, v["preset"].get()))
        self.row("Effect", v["fx"], sorted(self.effects))
        self.row("Reacts to", v["band"], list(BANDS))
        self.slider("Attack ms", s["attack_ms"], 5, 150)
        self.slider("Release ms", s["release_ms"], 40, 600)
        self.slider("Sensitivity", s["sensitivity"], 0.3, 2.0)
        self.slider("Threshold", s["threshold"], 0.0, 0.8)

        def ap():
            reg["start"], reg["end"] = float(v["s"].get()), float(v["e"].get())
            r["band"] = v["band"].get()
            for k in s:
                r[k] = round(float(s[k].get()), 2)
            if v["fx"].get() in self.effects:
                m = self.effects[v["fx"].get()][1]
                r["effects"] = [{"effect": m["effect"], "params": m.get("params", {})}]
            self.redraw()
            self.update_preview()

        def rnd():
            n = T.reactor_of(r).randomized()
            reg["reactor"] = asdict(n)
            self.show_inspector()
            self.redraw()

        def save():
            ap()
            f = filedialog.asksaveasfilename(initialdir=os.path.join(app_dir(), "presets"), defaultextension=".json")
            if f:
                n = dict(r)
                n["name"] = os.path.splitext(os.path.basename(f))[0]
                json.dump(n, open(f, "w"), indent=2)
                self.presets = load_json_folder("presets")
        self.buttons(ap, [("Randomize", rnd), ("Save as preset", save)])

    def load_preset(self, i, name):
        if name in self.presets:
            self.p["regions"][i]["reactor"] = asdict(T.reactor_of(self.presets[name][1]))
            self.show_inspector()
            self.redraw()
            self.update_preview()

    def insp_cap(self, i):
        c = self.p["captions"][i]
        self.insp.config(text="Caption")
        v = {"t": tk.StringVar(value=c["text"]), "s": tk.StringVar(value="%.2f" % c["start"]),
             "e": tk.StringVar(value="%.2f" % c["end"]), "st": tk.StringVar(value=c.get("style", "default"))}
        self.row("Text", v["t"])
        self.row("Start (s)", v["s"])
        self.row("End (s)", v["e"])
        self.row("Design", v["st"], sorted(self.styles))

        def ap():
            c["text"], c["start"], c["end"], c["style"] = v["t"].get(), float(v["s"].get()), float(v["e"].get()), v["st"].get()
            c.pop("words", None) if c["text"] != " ".join(w[0] for w in c.get("words", [])) else None
            self.redraw()
            self.update_preview()
        self.buttons(ap)

    def insp_music(self, i):
        m = self.p["music"]
        self.insp.config(text="Music: " + os.path.basename(m["file"]))
        v = {"o": tk.StringVar(value="%.2f" % m["offset"]), "v": tk.StringVar(value=str(m["volume"])),
             "d": tk.BooleanVar(value=m.get("duck", False))}
        self.row("Starts at (s)", v["o"])
        self.row("Volume", v["v"])
        ttk.Checkbutton(self.insp, text="Auto-duck under clip audio/speech", variable=v["d"]).grid(row=self._r, column=1, sticky="w")
        self._r += 1

        def ap():
            m["offset"], m["volume"], m["duck"] = float(v["o"].get()), float(v["v"].get()), bool(v["d"].get())
            self.an = None
            self.redraw()
        self.buttons(ap)


def main():
    App().mainloop()
