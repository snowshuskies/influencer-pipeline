"""Command line entry point.

  python -m pipeline.run [--persona ID] board [--pick N [--touchup "change"]]
  python -m pipeline.run [--persona ID] portfolio [--only front,laugh] [--redo] [--retell] [--estimate]
  python -m pipeline.run [--persona ID] marks     (lock her moles/freckles on existing photos; no AI calls)
  python -m pipeline.run [--persona ID] cutouts   (photos with no background, for 3D tools; no AI calls)
  python -m pipeline.run [--persona ID] archive   (her rebuild kit zip; no AI calls)
  python -m pipeline.run [--persona ID] seed content/calendar.json --start 2026-12-01
  python -m pipeline.run [--persona ID] plan | generate | publish | stats
  python -m pipeline.run --persona ID videotest --post POST_ID --prompt "..." [--seconds 6]   (one paid test clip)
  python -m pipeline.run --persona ID respread --start 2027-01-04   (move unposted posts to fresh, safe dates; free)
  python -m pipeline.run alerts     (phone alerts to the team; free, runs after each hourly post run)
  python -m pipeline.run newmodel --id sofia --name "Sofia Ruiz" --brief "yoga and slow travel in Seville"

Without --persona, plan/generate/publish/stats run for every model switched on in the hub.
"""
import argparse, json, sys
from . import steps, board, persona, store, portfolio, archive, costs, alerts

LOOPED = ("plan", "generate", "publish", "stats")


def models_to_run():
    on = store.active_models()
    ids = persona.all_ids()
    return [i for i in on if i in ids] if on is not None else [persona.current()]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pipeline")
    ap.add_argument("--persona", help="model id (persona/<id>.yaml)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("board"); b.add_argument("--pick", type=int); b.add_argument("--touchup")
    pf = sub.add_parser("portfolio"); pf.add_argument("--only", default="")
    pf.add_argument("--redo", action="store_true"); pf.add_argument("--retell", action="store_true")
    pf.add_argument("--estimate", action="store_true")
    sub.add_parser("archive")
    sub.add_parser("alerts")
    sub.add_parser("marks")
    co = sub.add_parser("cutouts"); co.add_argument("--only", default=""); co.add_argument("--redo", action="store_true")  # re-apply the mark lock to her existing portfolio photos (free)
    vt = sub.add_parser("videotest"); vt.add_argument("--post", required=True); vt.add_argument("--prompt", required=True)
    vt.add_argument("--seconds", type=int, default=6)
    rs = sub.add_parser("respread"); rs.add_argument("--start", required=True)
    s = sub.add_parser("seed"); s.add_argument("path"); s.add_argument("--start", required=True)
    n = sub.add_parser("newmodel"); n.add_argument("--id", required=True); n.add_argument("--name", required=True)
    n.add_argument("--brief", required=True)
    for c in LOOPED:
        sub.add_parser(c)
    a = ap.parse_args(argv)
    if a.persona:
        persona.use(a.persona)
    costs.stage = {"newmodel": "profile", "board": "face and board", "portfolio": "portfolio",
                   "seed": "setup", "plan": "daily content", "generate": "daily content"}.get(a.cmd, "other")
    failed = False
    if a.cmd == "board":
        if a.touchup and not a.pick:
            raise SystemExit("Touch-up needs a face number to edit.")
        out = board.touchup(a.pick, a.touchup) if a.touchup else board.build(a.pick) if a.pick else board.candidates()
    elif a.cmd == "portfolio":
        only = [x.strip() for x in a.only.replace(" ", ",").split(",") if x.strip()]
        out = portfolio.estimate(only) if a.estimate else portfolio.build(only=only, redo=a.redo, retell=a.retell)
        if isinstance(out, dict) and "made" in out:
            out["cost_so_far"] = costs.summary()
    elif a.cmd == "cutouts":
        from . import cutout
        out = cutout.build(only={x.strip() for x in a.only.split(",") if x.strip()} or None, redo=a.redo)
    elif a.cmd == "marks":
        done = portfolio.relock()
        archive.build()
        out = {"photos": len(done), "applied": sum(1 for i in done.values() if i.get("applied")),
               "details": done}
    elif a.cmd == "alerts":
        try:  # alerts never fail the posting job (e.g. before the Team database update)
            out = alerts.run()
        except Exception as e:
            out = f"alerts skipped: {e}"[:300]
    elif a.cmd == "archive":
        out = str(archive.build())
    elif a.cmd == "seed":
        out = f"{len(steps.seed(a.path, a.start))} posts added"
    elif a.cmd == "videotest":
        out = steps.video_test(a.post, a.prompt, a.seconds)
    elif a.cmd == "respread":
        out = steps.respread(a.start)
    elif a.cmd == "newmodel":
        out = str(steps.new_model(a.id, a.name, a.brief))
    elif a.persona:
        out = getattr(steps, a.cmd)()
    else:
        out = {}
        for pid in models_to_run():
            persona.use(pid)
            costs.reset()  # each model gets its own daily budget
            try:
                out[pid] = getattr(steps, a.cmd)()
            except (Exception, SystemExit) as e:  # one model's problem never stops the others
                out[pid] = f"FAILED: {e}"
                failed = True
    print(out if isinstance(out, str) else json.dumps(out, default=str, indent=1)[:4000])
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
