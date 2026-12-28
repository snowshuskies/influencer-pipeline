"""What each model costs to make. Every paid AI call adds a line to persona/<id>/costs.jsonl
(the development workflows commit it), so it's always clear what a model cost to get working.

Prices are list prices in USD and only estimates: Google and Anthropic billing pages are the truth.
Change them here if prices move.
"""
import datetime as dt, json, os
from collections import defaultdict
from . import persona

PRICES = {
    # Per image, standard (instant) price. Batch is half. Nano Banana 2.1 has no published price yet
    # (third-party lists say about half of this); until Google's bill confirms it, these are used as a ceiling
    # so caps never undercount.
    "image": {"1K": 0.067, "2K": 0.101, "4K": 0.151},
    "batch_discount": 0.5,
    "gemini_text": {"in": 0.30, "out": 2.50},              # Gemini Flash, per million tokens (face check)
    "claude": {"in": 3.00, "out": 15.00},                  # Claude Sonnet, per million tokens
    "video_per_second": 0.15,                              # old Veo fast ids, per second of video
    # Gemini Omni Flash bills video as output tokens: $17.50 per million, 5,792 tokens per second at 720p
    # (about $0.10/s). Per-second figures are for the cost check before a call; the log uses the billed tokens.
    "omni_output_per_m": 17.50,
    "omni_per_second": {"360p": 0.034, "720p": 0.102, "1080p": 0.152, "4k": 0.304},
}

stage = "other"   # set by the command that is running (profile, face and board, portfolio, daily content)
model = None      # set when the cost belongs to a model other than the current one (new model drafts)

# Two hard limits. A run stops before the call that would break either one, spends nothing more,
# and needs Doc's OK (a new run with a higher budget, or a higher monthly limit) to continue.
#  1. Monthly, per model: everything she costs in a calendar month (UTC). Default $50 max, $12 target;
#     set per model in persona/<id>.yaml under budget: {monthly_max_usd, monthly_target_usd}.
#  2. Per run, for one-off building steps. The workflow's "budget" box (env RUN_BUDGET_USD) overrides these.
#     Daily runs have no per-run cap; the monthly limit covers them.
CAPS = {"profile": 0.50, "face and board": 1.50, "portfolio": 6.00, "setup": 0.50, "other": 1.00}
MONTHLY_MAX, MONTHLY_TARGET = 50.0, 12.0
spent = 0.0       # spent so far in this run (for this model)


class BudgetReached(SystemExit):
    pass


def cap():
    """This run's limit in USD, or None when only the monthly limit applies."""
    v = os.environ.get("RUN_BUDGET_USD", "").strip().lstrip("$")
    try:
        if v:
            return float(v)
    except ValueError:
        pass
    return CAPS.get(stage) if stage != "daily content" else None


def monthly(pid=None):
    """(max, target) in USD for this model."""
    b = {}
    try:
        b = persona.load(pid or model or persona.current()).get("budget") or {}
    except Exception:
        pass
    return float(b.get("monthly_max_usd", MONTHLY_MAX)), float(b.get("monthly_target_usd", MONTHLY_TARGET))


def month_spent(pid=None, month=None):
    month = month or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m")
    return round(sum(r["usd"] for r in load(pid or model or persona.current()) if r.get("at", "").startswith(month)), 4)


def guard(next_usd):
    """Call before every paid request. Stops the run instead of going over a limit."""
    c = cap()
    if c is not None and spent + next_usd > c + 1e-9:
        raise BudgetReached(f"Budget reached: this run spent ${spent:.2f} of its ${c:.2f} limit, and the next step "
                            f"would cost about ${next_usd:.2f}. Nothing more was spent. To continue, run it again "
                            "with a higher budget.")
    mx, _ = monthly()
    m = month_spent()
    if m + next_usd > mx + 1e-9:
        raise BudgetReached(f"Monthly budget reached: {persona.current()} has spent ${m:.2f} of her ${mx:.2f} limit "
                            "this month. Nothing more was spent. Raise budget.monthly_max_usd in her profile to go on.")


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


def image_price(size, batch=False):
    return PRICES["image"].get(size, PRICES["image"]["2K"]) * (PRICES["batch_discount"] if batch else 1)


def image(size, batch=False):
    add("image", image_price(size, batch), size=size, **({"batch": True} if batch else {}))


def tokens(kind, usage_in, usage_out, model_name):
    p = PRICES["claude" if kind == "claude" else "gemini_text"]
    add(kind, (usage_in * p["in"] + usage_out * p["out"]) / 1e6, model=model_name, tokens_in=usage_in, tokens_out=usage_out)


def video(seconds):
    add("video", seconds * PRICES["video_per_second"], seconds=seconds)


def load(pid=None):
    f = _path(pid or model or persona.current())
    return [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []


def summary(pid=None):
    rows = load(pid)
    by = defaultdict(float)
    for r in rows:
        by[r.get("stage", "other")] += r["usd"]
    mx, target = monthly(pid)
    return {"total_usd": round(sum(by.values()), 2), "by_stage": {k: round(v, 2) for k, v in by.items()},
            "calls": len(rows), "this_month_usd": round(month_spent(pid), 2),
            "monthly_target_usd": target, "monthly_max_usd": mx}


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
           f"This month: ${s['this_month_usd']:.2f} (target ${s['monthly_target_usd']:.0f}, hard limit ${s['monthly_max_usd']:.0f}).\n",
           "| Stage | What | Calls | Cost |", "|---|---|---|---|"]
    out += [f"| {st} | {k} | {n} | ${usd:.2f} |" for (st, k), (n, usd) in sorted(kinds.items())]
    out += ["", "Daily posting costs are logged here too (the daily runs save costs.jsonl).",
            "Lines marked `estimate` in costs.jsonl were filled in afterwards from the run history."]
    return "\n".join(out) + "\n"
