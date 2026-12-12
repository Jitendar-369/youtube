"""Command line for building videos.

    .venv/bin/python -m boltkit.cli short NAME voice          voice new/changed lines (slow: ~8x real time)
    .venv/bin/python -m boltkit.cli short NAME assemble       timeline + voice track
    .venv/bin/python -m boltkit.cli short NAME preview 1 5.5  PNG frames at those times
    .venv/bin/python -m boltkit.cli short NAME build          final MP4 in output/short_NAME/
    .venv/bin/python -m boltkit.cli short NAME all            voice + assemble + build

Use "long" instead of "short" for long videos (scripts in videos/).
"""
import sys

from .engine import Video


def main(argv):
    if len(argv) < 3:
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
        v.load()
        for ln in v.T.lines:
            print(f"{ln['cue']:>10} {ln['who']} {ln['start']:6.2f}-{ln['end']:6.2f} +{ln['pause']:.2f}  "
                  f"{' '.join(w[0] for w in ln['words'])}")
        print(f"total {v.T.total:.2f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
