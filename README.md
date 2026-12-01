# BeatForge (working title)

Video editor for fast content creation. Audio drives effects automatically: **no keyframes**.

## Core idea
`audio -> band filter -> envelope (attack/release) -> auto-normalize -> 0..1 reaction per frame -> effect parameters`

A **Reactor** (JSON preset in `/presets`) saves the whole setup so you can reuse or randomize it.

## Roadmap


## Install
GitHub > Actions > latest run > Artifacts > **BeatForge-Installer** > unzip > run `BeatForge-Setup.exe`.
(Tagging a version, e.g. `git tag v0.3.0 && git push --tags`, also posts the installer under Releases.)

From source: Python 3.8+, FFmpeg on PATH, `pip install -r requirements.txt`, then `python main.py`.
Headless: `python main.py render project.bfp out.mp4`

## What it does
- Timeline: multiple clips, split, trim, 5 transitions, music track with auto-ducking
- Drag on the HIGHLIGHT FX lane: that section reacts to the audio (no keyframes). Effects/presets in `/effects`, `/presets`
- Captions: drag on the CAPTIONS lane, 6 designs in `/captions`, SRT import, optional Whisper auto-captions + translate to English
- Windows 7/8: Python 3.8 + Tkinter. If the bundled ffmpeg.exe will not start on Windows 7, replace it with an older build.
