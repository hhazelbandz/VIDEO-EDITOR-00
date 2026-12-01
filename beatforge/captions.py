"""Caption designs: styles (JSON in /captions), animated rendering, SRT import, optional auto-captions."""
import glob
import json
import math
import os
import re
from PIL import Image, ImageDraw, ImageFont
from .paths import app_dir

DEFAULT_STYLE = {
    "name": "default", "font": "impact", "size": 0.075, "fill": "#ffffff", "stroke": "#000000",
    "stroke_w": 4, "shadow": [3, 3, "#000000"], "bg": None, "position": "bottom",
    "uppercase": True, "animation": "pop", "highlight": "#ffe600", "react": 0.0,
}
FONT_FILES = {"impact": ["impact.ttf"], "arial": ["arialbd.ttf", "arial.ttf"], "comic": ["comicbd.ttf"],
              "consolas": ["consolab.ttf"], "segoe": ["segoeuib.ttf"]}
SEARCH = ["C:/Windows/Fonts/", "/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/truetype/liberation/", ""]
_fonts = {}


def get_font(name, size):
    key = (name, size)
    if key in _fonts:
        return _fonts[key]
    f = None
    for fn in FONT_FILES.get(name, [name]) + ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"]:
        for d in SEARCH:
            try:
                f = ImageFont.truetype(d + fn, size)
                break
            except Exception:
                f = None
        if f:
            break
    _fonts[key] = f or ImageFont.load_default()
    return _fonts[key]


def load_styles():
    styles = {"default": dict(DEFAULT_STYLE)}
    for p in sorted(glob.glob(os.path.join(app_dir(), "captions", "*.json"))):
        try:
            with open(p) as f:
                d = json.load(f)
            st = dict(DEFAULT_STYLE)
            st.update(d)
            styles[st["name"]] = st
        except Exception:
            pass
    return styles


def _back(x):
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def words_of(cap):
    if cap.get("words"):
        return [(w, s, e) for w, s, e in cap["words"]]
    ws = cap["text"].split() or [" "]
    d = (cap["end"] - cap["start"]) / len(ws)
    return [(w, cap["start"] + i * d, cap["start"] + (i + 1) * d) for i, w in enumerate(ws)]


def draw_caption(frame, cap, style, t, beat=0.0):
    st = dict(DEFAULT_STYLE)
    st.update(style or {})
    W, H = frame.size
    words = words_of(cap)
    if st["uppercase"]:
        words = [(w.upper(), s, e) for w, s, e in words]
    dur = max(cap["end"] - cap["start"], 0.01)
    age = t - cap["start"]
    anim = st["animation"]
    scale = 1.0
    if anim == "pop":
        scale = 0.5 + 0.5 * _back(min(1.0, max(age, 0) / 0.18))
    scale *= 1.0 + float(st["react"]) * beat
    size = max(8, int(H * st["size"] * scale))
    font = get_font(st["font"], size)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    space = d.textlength(" ", font=font)
    lines, cur, curw = [], [], 0.0
    for idx, (w, s, e) in enumerate(words):
        ww = d.textlength(w, font=font)
        if cur and curw + space + ww > W * 0.9:
            lines.append((cur, curw))
            cur, curw = [], 0.0
        curw = ww if not cur else curw + space + ww
        cur.append((idx, w, ww))
    lines.append((cur, curw))
    lh = int(size * 1.2)
    bh = lh * len(lines)
    y0 = {"top": int(H * 0.08), "center": (H - bh) // 2}.get(st["position"], H - int(H * 0.1) - bh)
    if st["bg"]:
        mw = max(l[1] for l in lines)
        pad = int(size * 0.3)
        d.rectangle([(W - mw) / 2 - pad, y0 - pad, (W + mw) / 2 + pad, y0 + bh + pad], fill=st["bg"])
    total_chars = sum(len(w) for w, _, _ in words)
    shown = total_chars if anim != "typewriter" else int(total_chars * min(1.0, age / (dur * 0.7)))
    consumed = 0
    sw = max(0, int(st["stroke_w"] * H / 720.0))
    for li, (ln, lw) in enumerate(lines):
        x = (W - lw) / 2
        y = y0 + li * lh
        for idx, w, ww in ln:
            text = w
            if anim == "typewriter":
                k = max(0, min(len(w), shown - consumed))
                text = w[:k]
                consumed += len(w)
            off = 0
            _, ws_, we_ = words[idx]
            if anim == "bounce" and 0 <= t - ws_ < 0.25:
                off = -size * 0.35 * math.sin(math.pi * (t - ws_) / 0.25)
            fill = st["highlight"] if (anim == "word_highlight" and ws_ <= t < we_) else st["fill"]
            if text:
                if st["shadow"]:
                    d.text((x + st["shadow"][0], y + off + st["shadow"][1]), text, font=font, fill=st["shadow"][2])
                d.text((x, y + off), text, font=font, fill=fill, stroke_width=sw, stroke_fill=st["stroke"])
            x += ww + space
    return Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")


def parse_srt(path):
    txt = open(path, encoding="utf-8-sig").read()
    caps = []
    pat = r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)"
    for blk in re.split(r"\n\s*\n", txt.strip()):
        lines = blk.strip().splitlines()
        for i, l in enumerate(lines):
            m = re.match(pat, l)
            if m:
                g = [int(x) for x in m.groups()]
                caps.append({"text": " ".join(lines[i + 1:]).strip(),
                             "start": g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000.0,
                             "end": g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000.0, "style": "default"})
                break
    return caps


def transcribe(path, translate=False, model_size="small", group=4):
    """Auto-captions with Whisper (optional install). translate=True gives English from any language."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise RuntimeError("Auto-captions need faster-whisper (pip install faster-whisper, newer Python "
                           "than Windows 7 supports). Use Import SRT instead on this PC.")
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segs, _ = model.transcribe(path, task="translate" if translate else "transcribe", word_timestamps=True)
    words = []
    for s in segs:
        for w in (s.words or []):
            words.append([w.word.strip(), w.start, w.end])
    caps = []
    for i in range(0, len(words), group):
        g = words[i:i + group]
        caps.append({"text": " ".join(x[0] for x in g), "start": g[0][1], "end": g[-1][2], "words": g, "style": "default"})
    return caps


def shift(caps, offset, lo, hi):
    """Map media-time captions to timeline time, keeping only those inside [lo, hi] of the media."""
    out = []
    for c in caps:
        if c["end"] < lo or c["start"] > hi:
            continue
        n = dict(c)
        n["start"], n["end"] = c["start"] + offset, c["end"] + offset
        if c.get("words"):
            n["words"] = [[w, s + offset, e + offset] for w, s, e in c["words"]]
        out.append(n)
    return out
