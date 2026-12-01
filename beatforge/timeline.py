"""Timeline engine: clips + transitions + music (with ducking) + highlighted reactive regions + captions."""
import json
import os
import subprocess
import tempfile
import wave
from dataclasses import asdict
import numpy as np
from PIL import Image
from .audio import load_audio, SR, band_energy, reaction_from_samples
from .reactor import Reactor
from .effects import pump
from . import render as R
from . import captions as C

TRANSITIONS = ["none", "crossfade", "fade_black", "slide_left", "slide_right", "zoom_in"]
IMAGE_LEN = 5.0
_FIELDS = set(Reactor().__dict__)


def new_project():
    return {"fps": 30, "size": [1280, 720], "clips": [], "music": None, "regions": [], "captions": []}


def load_project(path):
    with open(path) as f:
        return json.load(f)


def save_project(p, path):
    with open(path, "w") as f:
        json.dump(p, f, indent=2)


def reactor_of(d):
    return Reactor(**{k: v for k, v in d.items() if k in _FIELDS})


def media_duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                          "default=nw=1:nk=1", path], stdout=subprocess.PIPE, check=True).stdout
    return float(out.decode().strip())


def make_clip(path):
    d = media_duration(path) if R.is_video(path) else IMAGE_LEN
    return {"media": path, "in": 0.0, "out": d, "transition": {"type": "none", "duration": 0.5},
            "volume": 1.0, "mute": False}


def layout(p):
    """(start, end, transition_len) per clip. A transition overlaps the clip with the previous one."""
    spans, prev_end = [], 0.0
    for i, c in enumerate(p["clips"]):
        length = max(0.1, c["out"] - c["in"])
        tr = c.get("transition", {})
        td = float(tr.get("duration", 0)) if (i > 0 and tr.get("type", "none") != "none") else 0.0
        if spans:
            td = min(td, length, spans[-1][1] - spans[-1][0])
        start = max(0.0, prev_end - td)
        spans.append((start, start + length, td))
        prev_end = start + length
    return spans, (spans[-1][1] if spans else 0.0)


# ---------------- audio ----------------
def duck_gain(clip_mix, n, floor=0.3, block=2205):
    mono = np.abs(clip_mix).mean(axis=1)
    nb = n // block + 1
    g, cur = np.ones(nb, np.float32), 1.0
    for i in range(nb):
        seg = mono[i * block:(i + 1) * block]
        target = floor if (len(seg) and seg.mean() > 0.01) else 1.0
        cur += (0.5 if target < cur else 0.08) * (target - cur)
        g[i] = cur
    xs = np.arange(nb) * block + block / 2.0
    return np.interp(np.arange(n), xs, g).astype(np.float32)


def master_audio(p, spans, total):
    """Stereo master mix (clip audio + music with optional auto-ducking) and its mono version."""
    n = int(total * SR) + 1
    clip_mix = np.zeros((n, 2), np.float32)
    for c, (s, e, _) in zip(p["clips"], spans):
        if c.get("mute") or not R.is_video(c["media"]):
            continue
        try:
            a = load_audio(c["media"], channels=2)
        except Exception:
            continue
        seg = a[int(c["in"] * SR):int(c["out"] * SR)] * float(c.get("volume", 1.0))
        i0 = int(s * SR)
        m = min(len(seg), n - i0)
        if m > 0:
            clip_mix[i0:i0 + m] += seg[:m]
    mix = clip_mix.copy()
    mu = p.get("music")
    if mu and mu.get("file"):
        try:
            a = load_audio(mu["file"], channels=2)
        except Exception:
            raise ValueError("The music file has no audio stream: " + str(mu["file"]))
        off = int(float(mu.get("offset", 0)) * SR)
        if off < 0:
            a, off = a[-off:], 0
        music = np.zeros((n, 2), np.float32)
        m = min(len(a), n - off)
        if m > 0:
            music[off:off + m] = a[:m]
        music *= float(mu.get("volume", 0.8))
        if mu.get("duck"):
            music *= duck_gain(clip_mix, n)[:, None]
        mix += music
    mix = np.clip(mix, -1.0, 1.0)
    return mix, mix.mean(axis=1)


def write_wav(path, a):
    pcm = (np.clip(a, -1, 1) * 32767).astype(np.int16)
    w = wave.open(path, "wb")
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(pcm.tobytes()); w.close()


class Analyzer:
    """Caches band energy and reaction curves so many regions stay fast."""
    def __init__(self, mono, fps):
        self.mono, self.fps, self.energy, self.curves = mono, fps, {}, {}

    def curve(self, r):
        key = (r.band, r.attack_ms, r.release_ms, r.sensitivity)
        if key not in self.curves:
            if r.band not in self.energy:
                self.energy[r.band] = band_energy(self.mono, self.fps, r.band)
            self.curves[key] = reaction_from_samples(self.mono, self.fps, r.band, r.attack_ms,
                                                     r.release_ms, r.sensitivity, energy=self.energy[r.band])
        return self.curves[key]


def analyze(p):
    spans, total = layout(p)
    mix, mono = master_audio(p, spans, total)
    return Analyzer(mono, int(p.get("fps", 30))), mix


# ---------------- video ----------------
def _canvas_size(p):
    w, h = p.get("size", [1280, 720])
    return int(w) // 2 * 2, int(h) // 2 * 2


def _letterbox(img, size):
    w, h = size
    k = min(w / float(img.width), h / float(img.height))
    img = img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))))
    can = Image.new("RGB", size)
    can.paste(img, ((w - img.width) // 2, (h - img.height) // 2))
    return can


def _vf(fps, w, h):
    return "fps=%s,scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2" % (fps, w, h, w, h)


class ClipReader:
    def __init__(self, clip, fps, size):
        self.size, self.last, self.proc = size, None, None
        self.fsize = size[0] * size[1] * 3
        if R.is_video(clip["media"]):
            self.proc = subprocess.Popen(
                ["ffmpeg", "-v", "error", "-ss", str(clip["in"]), "-t", str(clip["out"] - clip["in"]),
                 "-i", clip["media"], "-vf", _vf(fps, *size), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                stdout=subprocess.PIPE)
        else:
            self.last = _letterbox(Image.open(clip["media"]).convert("RGB"), size)

    def next(self):
        if self.proc:
            buf = self.proc.stdout.read(self.fsize)
            if len(buf) == self.fsize:
                self.last = Image.frombytes("RGB", self.size, buf)
            elif self.last is None:
                self.last = Image.new("RGB", self.size)
        return self.last

    def close(self):
        if self.proc:
            self.proc.kill()


def blend(a, b, p, kind):
    w, h = a.size
    if kind == "fade_black":
        black = Image.new("RGB", a.size)
        return Image.blend(a, black, p * 2) if p < 0.5 else Image.blend(black, b, (p - 0.5) * 2)
    if kind in ("slide_left", "slide_right"):
        out = Image.new("RGB", a.size)
        d = -1 if kind == "slide_left" else 1
        out.paste(a, (int(d * p * w), 0))
        out.paste(b, (int(d * p * w - d * w), 0))
        return out
    if kind == "zoom_in":
        return Image.blend(pump.apply(a, p, max_scale=1.5), b, p)
    return Image.blend(a, b, p)


def overlays(frame, p, t, i, curve_of, styles, beat):
    """Highlighted reactive regions, then captions. curve_of(reactor) -> array, or None for 'full strength'."""
    for reg in p.get("regions", []):
        if reg["start"] <= t <= reg["end"]:
            r = reactor_of(reg["reactor"])
            cv = curve_of(r)
            a = 1.0 if cv is None else (float(cv[i]) if i < len(cv) else 0.0)
            frame = R.apply_all(frame, r, 0.0 if a < r.threshold else a, t)
    for cap in p.get("captions", []):
        if cap["start"] <= t <= cap["end"]:
            b = float(beat[i]) if (beat is not None and i < len(beat)) else 0.0
            frame = C.draw_caption(frame, cap, styles.get(cap.get("style"), styles["default"]), t, b)
    return frame


def render_project(p, out_path, progress=None, cancel=None, max_seconds=None):
    fps = int(p.get("fps", 30))
    size = _canvas_size(p)
    spans, total = layout(p)
    if not spans:
        raise ValueError("Add at least one clip first.")
    if max_seconds:
        total = min(total, max_seconds)
    an, mix = analyze(p)
    tmp = tempfile.mkdtemp()
    wav = os.path.join(tmp, "master.wav")
    write_wav(wav, mix[:int(total * SR) + 1])
    styles = C.load_styles()
    beat = an.curve(Reactor())
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % size,
         "-r", str(fps), "-i", "-", "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", out_path], stdin=subprocess.PIPE)
    readers, n = {}, int(total * fps)
    try:
        for i in range(n):
            if cancel and cancel():
                raise R.Cancelled()
            t = i / float(fps)
            active = [k for k, (s, e, _) in enumerate(spans) if s <= t < e]
            frames = {}
            for k in active:
                if k not in readers:
                    readers[k] = ClipReader(p["clips"][k], fps, size)
                frames[k] = readers[k].next()
            for k in list(readers):
                if k not in active:
                    readers.pop(k).close()
            if not active:
                frame = Image.new("RGB", size)
            elif len(active) == 1:
                frame = frames[active[0]]
            else:
                k0, k1 = active[-2], active[-1]
                s1, _, td = spans[k1]
                pr = min(1.0, max(0.0, (t - s1) / td)) if td else 1.0
                frame = blend(frames[k0], frames[k1], pr, p["clips"][k1]["transition"]["type"])
            frame = overlays(frame, p, t, i, an.curve, styles, beat)
            enc.stdin.write(frame.tobytes())
            if progress and i % 5 == 0:
                progress(i / float(max(n, 1)))
    finally:
        for r in readers.values():
            r.close()
        try:
            enc.stdin.close()
        except Exception:
            pass
        enc.wait()
    if progress:
        progress(1.0)
    return out_path


def preview_frame(p, t, an=None, styles=None, size_cap=640):
    """One composited frame at timeline time t (full-strength reaction until audio is analyzed)."""
    fps = int(p.get("fps", 30))
    w, h = _canvas_size(p)
    k = min(1.0, size_cap / float(max(w, h)))
    size = (max(2, int(w * k) // 2 * 2), max(2, int(h * k) // 2 * 2))
    spans, total = layout(p)
    styles = styles or C.load_styles()
    frame = Image.new("RGB", size)
    for k_, (s, e, _) in enumerate(spans):
        if s <= t < e:
            c = p["clips"][k_]
            local = c["in"] + (t - s)
            if R.is_video(c["media"]):
                raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(local), "-i", c["media"], "-frames:v", "1",
                                      "-vf", _vf(fps, *size).split(",", 1)[1], "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                     stdout=subprocess.PIPE).stdout
                if len(raw) == size[0] * size[1] * 3:
                    frame = Image.frombytes("RGB", size, raw)
            else:
                frame = _letterbox(Image.open(c["media"]).convert("RGB"), size)
    i = int(t * fps)
    beat = an.curve(Reactor()) if an else None
    return overlays(frame, p, t, i, (lambda r: an.curve(r)) if an else (lambda r: None), styles, beat)
