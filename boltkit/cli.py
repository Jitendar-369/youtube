"""Command line for building videos.

    .venv/bin/python -m boltkit.cli short NAME voice          voice new/changed lines (slow: ~8x real time)
    .venv/bin/python -m boltkit.cli short NAME assemble       timeline + voice track + rules check
    .venv/bin/python -m boltkit.cli short NAME preview 1 5.5  PNG frames at those times
    .venv/bin/python -m boltkit.cli short NAME build          final MP4 in output/short_NAME/
    .venv/bin/python -m boltkit.cli short NAME all            voice + assemble + build
    .venv/bin/python -m boltkit.cli short NAME info           line timings, chapters, end screen, rules check
    .venv/bin/python -m boltkit.cli long NAME thumb           thumbnails (A/B/C) + a phone-size preview sheet

Use "long" instead of "short" for long videos (scripts in videos/).
"""
import sys

from .engine import Video


def main(argv):
    if len(argv) < 3 or argv[0] not in ("short", "long"):
        print(__doc__)
        return 1
    kind, name, cmd, *rest = argv
    v = Video(kind, name)
    if cmd in ("voice", "all"):
        v.voice()
    if cmd in ("assemble", "all"):
        v.assemble()
    if cmd == "preview":
        for p in v.preview([float(x) for x in rest]):
            print(p)
    if cmd in ("build", "all"):
        v.build()
    if cmd == "info":
        v.info()
    if cmd == "check":
        v.load()
        v.check()
    if cmd in ("thumb", "all") and v.spec.get("thumbnails"):
        v.thumbnails()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
