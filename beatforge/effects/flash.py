"""Brightness flash on every hit."""
from PIL import ImageEnhance


def apply(frame, amount, max_brightness=1.8):
    return ImageEnhance.Brightness(frame).enhance(1.0 + (max_brightness - 1.0) * amount)
