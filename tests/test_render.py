import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from beatforge.reactor import Reactor  # noqa: E402
from beatforge.render import render, probe  # noqa: E402
from tests.test_audio import kick_track  # noqa: E402,F401
import numpy as np  # noqa: E402
import wave  # noqa: E402


def _wav(path, seconds=2):
    x = (kick_track(seconds) * 0.8 * 32767).astype(np.int16)
    w = wave.open(path, "wb")
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
    w.writeframes(x.tobytes()); w.close()


def test_image_render(tmp_path):
    from PIL import Image
    Image.new("RGB", (64, 64), (200, 50, 80)).save(str(tmp_path / "a.png"))
    _wav(str(tmp_path / "a.wav"))
    out = str(tmp_path / "o.mp4")
    render(str(tmp_path / "a.png"), str(tmp_path / "a.wav"), out, Reactor(), max_side=64)
    assert os.path.getsize(out) > 1000


def test_video_render_uses_own_audio(tmp_path):
    src = str(tmp_path / "s.mp4")
    _wav(str(tmp_path / "a.wav"))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=2:size=128x96:rate=30",
                    "-i", str(tmp_path / "a.wav"), "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", src], check=True)
    out = str(tmp_path / "o.mp4")
    render(src, "", out, Reactor.load(os.path.join(os.path.dirname(os.path.dirname(__file__)), "presets", "hard_quake.json")),
           start=0.5, end=1.5)
    assert probe(out)[0] == 128
