"""Bass-bump: scale an image up on every hit."""
from PIL import Image


def apply(frame, amount, max_scale=1.12):
    """frame: PIL image. amount: 0..1 reaction. Returns same-size frame zoomed from center."""
    s = 1.0 + (max_scale - 1.0) * amount
    w, h = frame.size
    cw, ch = w / s, h / s
    box = ((w - cw) / 2, (h - ch) / 2, (w + cw) / 2, (h + ch) / 2)
    return frame.resize((w, h), Image.BILINEAR, box=box)
