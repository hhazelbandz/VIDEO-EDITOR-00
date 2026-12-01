"""Audio analysis: audio file -> one 0..1 'reaction' value per video frame. No keyframes."""
import subprocess
import numpy as np

SR = 44100
BANDS = {"bass": (60, 250), "mids": (250, 2000), "highs": (2000, 12000), "full": (20, 16000)}


def load_audio(path, sr=SR, channels=1):
    """Decode any audio/video file to float32 using ffmpeg. channels=2 returns shape (n, 2)."""
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vn", "-f", "f32le", "-ac", str(channels), "-ar", str(sr), "-"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout
    a = np.frombuffer(raw, dtype=np.float32)
    return a.reshape(-1, 2) if channels == 2 else a


def band_energy(samples, fps, band="bass", sr=SR, win=2048):
    """Energy of one frequency band, measured around each video frame."""
    lo, hi = BANDS[band] if isinstance(band, str) else band
    freqs = np.fft.rfftfreq(win, 1.0 / sr)
    mask = (freqs >= lo) & (freqs <= hi)
    window = np.hanning(win)
    n_frames = int(len(samples) / sr * fps)
    padded = np.pad(samples, (win // 2, win // 2))
    out = np.zeros(n_frames, dtype=np.float32)
    for i in range(n_frames):
        c = int(i / fps * sr)
        chunk = padded[c:c + win]
        if len(chunk) < win:
            break
        out[i] = np.abs(np.fft.rfft(chunk * window))[mask].sum()
    return out


def envelope(x, fps, attack_ms=30.0, release_ms=180.0):
    """Fast attack, slower release: snaps on the hit, settles smoothly."""
    a = 1.0 - np.exp(-1000.0 / (fps * max(attack_ms, 1.0)))
    r = 1.0 - np.exp(-1000.0 / (fps * max(release_ms, 1.0)))
    y = np.zeros_like(x)
    v = 0.0
    for i, s in enumerate(x):
        v += (a if s > v else r) * (s - v)
        y[i] = v
    return y


def auto_normalize(x, window_s=4.0, fps=30, floor=0.02):
    """Scale to the track's own dynamics (rolling) so quiet and loud songs both react fully."""
    w = max(int(window_s * fps), 1)
    lo, hi = np.zeros_like(x), np.zeros_like(x)
    for i in range(len(x)):
        seg = x[max(0, i - w):i + w]
        lo[i], hi[i] = np.percentile(seg, 10), np.percentile(seg, 98)
    span = np.maximum(hi - lo, floor * max(float(x.max()), 1e-9))
    return np.clip((x - lo) / span, 0.0, 1.0)


def reaction_from_samples(samples, fps, band="bass", attack_ms=30.0, release_ms=180.0,
                          sensitivity=1.0, energy=None):
    e = energy if energy is not None else band_energy(samples, fps, band)
    e = envelope(e, fps, attack_ms, release_ms)
    e = auto_normalize(e, fps=fps)
    return np.clip(e * sensitivity, 0.0, 1.0)


def reaction_curve(path, fps, band="bass", attack_ms=30.0, release_ms=180.0, sensitivity=1.0):
    return reaction_from_samples(load_audio(path), fps, band, attack_ms, release_ms, sensitivity)
