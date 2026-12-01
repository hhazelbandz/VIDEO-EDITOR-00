"""Earthquake shake. Variants are just different params (see /effects/*.json)."""
import random
from PIL import Image, ImageChops


def apply(frame, amount, t, max_shift=24, rotate_deg=0.0, rgb_split=0, seed=7):
    rng = random.Random(int(t * 60) + seed)
    dx = int(rng.uniform(-1, 1) * max_shift * amount)
    dy = int(rng.uniform(-1, 1) * max_shift * amount)
    out = ImageChops.offset(frame, dx, dy)
    if rotate_deg:
        out = out.rotate(rng.uniform(-1, 1) * rotate_deg * amount, resample=Image.BILINEAR)
    if rgb_split and amount > 0.05:
        r, g, b = out.convert("RGB").split()
        sh = int(rgb_split * amount)
        r = ImageChops.offset(r, sh, 0)
        b = ImageChops.offset(b, -sh, 0)
        out = Image.merge("RGB", (r, g, b))
    return out
