import os
import sys
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from beatforge.audio import band_energy, envelope, auto_normalize  # noqa: E402
from beatforge.reactor import Reactor  # noqa: E402

SR = 44100


def kick_track(seconds=6, bpm=120):
    t = np.arange(SR * seconds) / SR
    x = np.zeros_like(t)
    for b in np.arange(0, seconds, 60.0 / bpm):
        m = t >= b
        tt = t[m] - b
        x[m] += np.exp(-tt * 12) * np.sin(2 * np.pi * (55 + 60 * np.exp(-tt * 30)) * tt)
    return (x / np.abs(x).max()).astype(np.float32)


def test_reaction_peaks_on_beats():
    fps = 30
    e = auto_normalize(envelope(band_energy(kick_track(), fps), fps), fps=fps)
    assert e.max() > 0.9
    assert e[15] > 0.8          # kick at 0.5s


def test_quiet_track_reacts_like_loud_track():
    fps = 30
    loud = auto_normalize(envelope(band_energy(kick_track(), fps), fps), fps=fps)
    quiet = auto_normalize(envelope(band_energy(kick_track() * 0.05, fps), fps), fps=fps)
    assert abs(float(loud.max()) - float(quiet.max())) < 0.1


def test_reactor_roundtrip(tmp_path):
    p = tmp_path / "r.json"
    Reactor(name="x", band="mids").save(str(p))
    assert Reactor.load(str(p)).band == "mids"
