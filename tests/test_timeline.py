import os
import subprocess
import sys
import wave

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from beatforge import timeline as T  # noqa: E402
from beatforge.render import probe  # noqa: E402
from tests.test_audio import kick_track  # noqa: E402


def _make(tmp):
    x = (kick_track(4) * 0.8 * 32767).astype(np.int16)
    w = wave.open(str(tmp / "k.wav"), "wb")
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100); w.writeframes(x.tobytes()); w.close()
    Image.new("RGB", (200, 100), (200, 40, 80)).save(str(tmp / "a.png"))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=2:size=160x90:rate=30",
                    "-i", str(tmp / "k.wav"), "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    str(tmp / "v.mp4")], check=True)


def test_full_project_render(tmp_path):
    _make(tmp_path)
    p = T.new_project()
    p["size"] = [192, 108]
    c1 = T.make_clip(str(tmp_path / "a.png")); c1["out"] = 1.5
    c2 = T.make_clip(str(tmp_path / "v.mp4"))
    c2["transition"] = {"type": "crossfade", "duration": 0.5}
    p["clips"] = [c1, c2]
    p["music"] = {"file": str(tmp_path / "k.wav"), "offset": 0, "volume": 0.8, "duck": True}
    p["regions"] = [{"start": 0.5, "end": 2.0, "reactor": {"band": "bass", "effects": [
        {"effect": "earthquake", "params": {"max_shift": 10}}]}}]
    p["captions"] = [{"text": "HELLO BEAT WORLD", "start": 0.2, "end": 1.8, "style": "default"}]
    spans, total = T.layout(p)
    assert abs(total - 3.0) < 0.01          # 1.5 + 2.0 - 0.5 overlap
    out = str(tmp_path / "o.mp4")
    T.render_project(p, out)
    assert probe(out)[0] == 192
    T.preview_frame(p, 1.0)
