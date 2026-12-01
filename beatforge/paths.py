import os
import sys


def app_dir():
    """Folder holding presets/effects: next to the .exe when packaged, repo root otherwise."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def setup_path():
    """Let the app find ffmpeg.exe / ffprobe.exe sitting next to it."""
    os.environ["PATH"] = app_dir() + os.pathsep + os.environ.get("PATH", "")
