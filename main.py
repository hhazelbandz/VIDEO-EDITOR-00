"""BeatForge. No arguments = open the editor.
  python main.py render project.bfp out.mp4
  python main.py media(image/video) audio out.mp4 [preset.json] [start end]   (quick one-clip render)"""
import sys
from beatforge.paths import setup_path

setup_path()

if __name__ == "__main__":
    if len(sys.argv) < 2:
        from beatforge.gui import main
        main()
    elif sys.argv[1] == "render":
        from beatforge import timeline
        timeline.render_project(timeline.load_project(sys.argv[2]), sys.argv[3])
    else:
        from beatforge.reactor import Reactor
        from beatforge.render import render
        media, aud, out = sys.argv[1:4]
        preset = sys.argv[4] if len(sys.argv) > 4 else "presets/bass_pump.json"
        start = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0
        end = float(sys.argv[6]) if len(sys.argv) > 6 else None
        render(media, aud, out, Reactor.load(preset), start=start, end=end)
