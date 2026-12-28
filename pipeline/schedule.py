"""Safe posting times for one model.

Instagram flags accounts that post in bursts, so:
  - a post never goes out more than GRACE_HOURS late. A post that missed its time (posting was paused,
    the account wasn't connected yet, it was approved after its date) moves to the next free slot instead;
  - at most one post per model per hourly run, at least MIN_GAP_HOURS apart, at most MAX_PER_DAY a day;
  - a post whose caption names a weekday ("sunday flea market mode") only moves to that weekday.
Slots come from the persona's schedule: the feed time every day (at most FEED_PER_WEEK a week) and the
reel time on reel days, in her own time zone.
"""
import re, datetime as dt
from zoneinfo import ZoneInfo
from .config import get

GRACE_HOURS = float(get("POST_GRACE_HOURS", "3"))
MIN_GAP_HOURS = float(get("POST_MIN_GAP_HOURS", "6"))
MAX_PER_DAY = int(get("POSTS_MAX_PER_DAY", "2"))
FEED_PER_WEEK = int(get("FEED_POSTS_PER_WEEK", "5"))
PER_RUN = int(get("POSTS_PER_RUN", "1"))  # per model, per hourly run

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
LIVE = ("planned", "generating", "generated", "qa_failed", "ready", "approved", "publishing", "published")


def caption_days(caption):
    """Weekdays a caption is tied to: the first weekday it names, or Sat/Sun if it opens with 'weekend'."""
    text = (caption or "").lower()
    m = re.search(r"\b(" + "|".join(WEEKDAYS) + r")\b", text)
    if m:
        return {WEEKDAYS.index(m.group(1))}
    if re.match(r"\W*weekend\b", text):
        return {5, 6}
    return None


def _kind(post):
    return "reel" if post.get("format") == "reel" else "feed"


def _at(sched, kind, date):
    tz = ZoneInfo(sched["timezone"])
    hhmm = sched["reel_time"] if kind == "reel" else sched["feed_post_times"][0]
    h, m = map(int, hhmm.split(":"))
    return dt.datetime(date.year, date.month, date.day, h, m, tzinfo=tz).astimezone(dt.timezone.utc)


def parse(ts):
    return dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))


def taken_slots(posts, skip_id=None):
    """(time, kind) of every post that holds a slot: anything not rejected or failed."""
    return [(parse(p["scheduled_at"]), _kind(p)) for p in posts
            if p.get("status") in LIVE and p.get("id") != skip_id and p.get("scheduled_at")]


def fits(when, kind, taken, tz):
    gap = dt.timedelta(hours=MIN_GAP_HOURS)
    if any(abs(t - when) < gap for t, _ in taken):
        return False
    day = when.astimezone(tz).date()
    if sum(1 for t, _ in taken if t.astimezone(tz).date() == day) >= MAX_PER_DAY:
        return False
    if kind == "feed":
        week = day.isocalendar()[:2]
        if sum(1 for t, k in taken if k == "feed" and t.astimezone(tz).date().isocalendar()[:2] == week) >= FEED_PER_WEEK:
            return False
    return True


def next_slot(persona, post, taken, after):
    """The first free slot after `after` that suits this post (its kind, and any weekday its caption names)."""
    sched = persona["schedule"]
    tz = ZoneInfo(sched["timezone"])
    kind = _kind(post)
    days = caption_days(post.get("caption"))
    reel_days = {SHORT.index(d) for d in sched.get("reel_days") or SHORT}
    if kind == "reel" and days and not days & reel_days:
        reel_days = days  # "sunday ..." reel: her day matters more than the usual reel days
    start = after.astimezone(tz).date()
    for i in range(400):
        date = start + dt.timedelta(days=i)
        if days and date.weekday() not in days:
            continue
        if kind == "reel" and date.weekday() not in reel_days:
            continue
        when = _at(sched, kind, date)
        if when > after and fits(when, kind, taken, tz):
            return when
    raise RuntimeError("no free posting slot in the next 400 days")


def respread(persona, posts, start):
    """Lay every post that is still waiting (not failed, rejected or posted) on fresh slots from `start` on, in order.
    Returns [(post, new_time)]; nothing is written here."""
    waiting = sorted((p for p in posts if p.get("status") in
                      ("planned", "generated", "qa_failed", "ready", "approved")),
                     key=lambda p: str(p["scheduled_at"]))
    ids = {p["id"] for p in waiting}
    taken = [s for p in posts if p["id"] not in ids for s in taken_slots([p])]
    moves = []
    for p in waiting:
        when = next_slot(persona, p, taken, start)
        taken.append((when, _kind(p)))
        moves.append((p, when))
    return moves
