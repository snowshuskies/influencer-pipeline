"""Command line entry point.

  python -m pipeline.run board [--pick N [--touchup "change"]]
  python -m pipeline.run seed content/calendar.json --start 2026-12-01
  python -m pipeline.run plan | generate | publish | stats
"""
import argparse, json
from . import steps, board


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("board"); b.add_argument("--pick", type=int); b.add_argument("--touchup")
    s = sub.add_parser("seed"); s.add_argument("path"); s.add_argument("--start", required=True)
    sub.add_parser("plan"); sub.add_parser("generate"); sub.add_parser("publish"); sub.add_parser("stats")
    a = ap.parse_args(argv)
    if a.cmd == "board":
        if a.touchup and not a.pick:
            raise SystemExit("Touch-up needs a face number to edit.")
        out = board.touchup(a.pick, a.touchup) if a.touchup else board.build(a.pick) if a.pick else board.candidates()
    elif a.cmd == "seed":
        out = steps.seed(a.path, a.start)
        out = f"{len(out)} posts added"
    else:
        out = getattr(steps, a.cmd)()
    print(out if isinstance(out, str) else json.dumps(out, default=str, indent=1)[:4000])


if __name__ == "__main__":
    main()
