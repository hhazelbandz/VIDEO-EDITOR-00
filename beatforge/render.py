"""Render image/video + audio with a Reactor applied. Highlight a range with start/end."""
import json
import subprocess
from PIL import Image
from .audio import reaction_curve
from .effects import pump, earthquake, flash

EFFECTS = {"pump": pump.apply, "earthquake": earthquake.apply, "flash": flash.apply}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".wmv", ".m4v"}


class Cancelled(Exception):
    pass


def is_video(path):
    return path[path.rfind("."):].lower() in VIDEO_EXT


def probe(path):
    """Return (width, height, fps) of the first video stream."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,r_frame_rate", "-of", "json", path],
        stdout=subprocess.PIPE, check=True).stdout
    s = json.loads(out.decode("utf8"))["streams"][0]
    n, d = s["r_frame_rate"].split("/")
    return int(s["width"]), int(s["height"]), (float(n) / float(d) if float(d) else 30.0)


def fit(w, h, max_side):
    k = min(1.0, float(max_side) / max(w, h))
    return max(2, int(w * k) // 2 * 2), max(2, int(h * k) // 2 * 2)


def apply_all(frame, reactor, amount, t):
    for fx in reactor.effects:
        fn = EFFECTS[fx["effect"]]
        params = fx.get("params", {})
        frame = fn(frame, amount, t, **params) if fx["effect"] == "earthquake" else fn(frame, amount, **params)
    return frame


def reaction_for(reactor, audio_path, fps):
    return reaction_curve(audio_path, fps, reactor.band, reactor.attack_ms,
                          reactor.release_ms, reactor.sensitivity)


def amount_at(curve, i, t, reactor, start, end):
    if i >= len(curve) or t < start or (end is not None and t > end):
        return 0.0
    a = float(curve[i])
    return 0.0 if a < reactor.threshold else a


def render(media_path, audio_path, out_path, reactor, fps=30, max_side=1080,
           start=0.0, end=None, progress=None, cancel=None):
    """media_path: image or video. audio_path: optional for video (uses its own audio)."""
    video = is_video(media_path)
    audio_path = audio_path or (media_path if video else None)
    if not audio_path:
        raise ValueError("Pick an audio file for the image.")
    curve = reaction_for(reactor, audio_path, fps)

    if video:
        w0, h0, _ = probe(media_path)
    else:
        w0, h0 = Image.open(media_path).size
    w, h = fit(w0, h0, max_side)

    dec = None
    if video:
        dec = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-i", media_path, "-vf", "fps=%s,scale=%d:%d" % (fps, w, h),
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
        total = len(curve)
    else:
        base = Image.open(media_path).convert("RGB").resize((w, h))
        total = len(curve)

    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (w, h),
         "-r", str(fps), "-i", "-", "-i", audio_path, "-map", "0:v", "-map", "1:a:0",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", out_path],
        stdin=subprocess.PIPE)
    try:
        fsize = w * h * 3
        for i in range(total):
            if cancel and cancel():
                raise Cancelled()
            t = i / float(fps)
            if video:
                buf = dec.stdout.read(fsize)
                if len(buf) < fsize:
                    break
                frame = Image.frombytes("RGB", (w, h), buf)
            else:
                frame = base
            a = amount_at(curve, i, t, reactor, start, end)
            enc.stdin.write(apply_all(frame, reactor, a, t).tobytes())
            if progress and i % 5 == 0:
                progress(i / float(total))
    finally:
        try:
            enc.stdin.close()
        except Exception:
            pass
        enc.wait()
        if dec:
            dec.kill()
    if progress:
        progress(1.0)
    return out_path


def first_frame(media_path, max_side=640):
    """PIL image used for the preview."""
    if is_video(media_path):
        w0, h0, _ = probe(media_path)
        w, h = fit(w0, h0, max_side)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", media_path, "-frames:v", "1", "-vf",
                              "scale=%d:%d" % (w, h), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             stdout=subprocess.PIPE, check=True).stdout
        return Image.frombytes("RGB", (w, h), raw)
    img = Image.open(media_path).convert("RGB")
    w, h = fit(img.width, img.height, max_side)
    return img.resize((w, h))
