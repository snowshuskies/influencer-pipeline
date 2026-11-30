"""What each model costs to make. Every paid AI call adds a line to persona/<id>/costs.jsonl
(the development workflows commit it), so it's always clear what a model cost to get working.

Prices are list prices in USD and only estimates: Google and Anthropic billing pages are the truth.
Change them here if prices move.
"""
import datetime as dt, json, os
from collections import defaultdict
from . import persona

PRICES = {
    "image": {"1K": 0.067, "2K": 0.101, "4K": 0.151},       # Gemini Flash Image, per image
    "gemini_text": {"in": 0.30, "out": 2.50},              # Gemini Flash, per million tokens (face check)
    "claude": {"in": 3.00, "out": 15.00},                  # Claude Sonnet, per million tokens
    "video_per_second": 0.15,                              # Veo fast, per second of video
}

stage = "other"   # set by the command that is running (profile, face and board, portfolio, daily content)
model = None      # set when the cost belongs to a model other than the current one (new model drafts)

# Hard spending caps, in USD per run (per model for daily runs). A run stops before the call that would go
# over and spends nothing more; it needs a new run with a higher "budget" (Doc's OK) to continue.
# The workflow's "budget" box (env RUN_BUDGET_USD) overrides these.
CAPS = {"profile": 0.50, "face and board": 1.50, "portfolio": 6.00, "daily content": 4.00, "setup": 0.50, "other": 1.00}
spent = 0.0       # spent so far in this run (for this model)


class BudgetReached(SystemExit):
    pass


def cap():
    v = os.environ.get("RUN_BUDGET_USD", "").strip().lstrip("$")
    try:
        return float(v) if v else CAPS.get(stage, CAPS["other"])
    except ValueError:
        return CAPS.get(stage, CAPS["other"])


def guard(next_usd):
    """Call before every paid request. Stops the run instead of going over the cap."""
    if spent + next_usd > cap() + 1e-9:
        raise BudgetReached(f"Budget reached: this run spent ${spent:.2f} of its ${cap():.2f} limit, and the next step "
                            f"would cost about ${next_usd:.2f}. Nothing more was spent. To continue, run it again "
                            "with a higher budget.")


def reset():
    global spent
    spent = 0.0


def _path(pid):
    from .archive import model_dir
    return model_dir(pid) / "costs.jsonl"


def add(kind, usd, **detail):
    """Log one paid call. Never breaks a run."""
    global spent
    spent += usd
    try:
        pid = model or persona.current()
        line = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "stage": stage,
                "kind": kind, "usd": round(usd, 5), **detail}
        with open(_path(pid), "a") as f:
            f.write(json.dumps(line) + "\n")
    except Exception as e:  # pragma: no cover
        print(f"Cost log skipped: {e}")


def image(size):
    add("image", PRICES["image"].get(size, PRICES["image"]["2K"]), size=size)


def tokens(kind, usage_in, usage_out, model_name):
    p = PRICES["claude" if kind == "claude" else "gemini_text"]
    add(kind, (usage_in * p["in"] + usage_out * p["out"]) / 1e6, model=model_name, tokens_in=usage_in, tokens_out=usage_out)


def video(seconds):
    add("video", seconds * PRICES["video_per_second"], seconds=seconds)


def load(pid=None):
    f = _path(pid or persona.current())
    return [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []


def summary(pid=None):
    rows = load(pid)
    by = defaultdict(float)
    for r in rows:
        by[r.get("stage", "other")] += r["usd"]
    return {"total_usd": round(sum(by.values()), 2), "by_stage": {k: round(v, 2) for k, v in by.items()},
            "calls": len(rows)}


def report(pid=None):
    """COSTS.md for her rebuild kit."""
    pid = pid or persona.current()
    rows, s = load(pid), summary(pid)
    kinds = defaultdict(lambda: [0, 0.0])
    for r in rows:
        k = kinds[(r.get("stage", "other"), r["kind"])]
        k[0] += 1; k[1] += r["usd"]
    out = [f"# What {persona.load(pid)['name']} cost to make\n",
           f"**Total so far: ${s['total_usd']:.2f}** across {s['calls']} paid AI calls (estimates at list prices).\n",
           "| Stage | What | Calls | Cost |", "|---|---|---|---|"]
    out += [f"| {st} | {k} | {n} | ${usd:.2f} |" for (st, k), (n, usd) in sorted(kinds.items())]
    out += ["", "Daily posting costs after she goes live show in Google AI Studio and Claude console billing.",
            "Lines marked `estimate` in costs.jsonl were filled in afterwards from the run history."]
    return "\n".join(out) + "\n"
