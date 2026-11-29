"""The daily jobs: seed, plan, generate, publish, stats."""
import json, datetime as dt
from zoneinfo import ZoneInfo
from . import gemini, llm, persona, store, instagram, board
from .config import MAX_ATTEMPTS, ROOT

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def now():
    return dt.datetime.now(dt.timezone.utc)


def _when(p, date, kind):
    tz = ZoneInfo(p["schedule"]["timezone"])
    hhmm = p["schedule"]["reel_time"] if kind == "reel" else p["schedule"]["feed_post_times"][0]
    h, m = map(int, hhmm.split(":"))
    return dt.datetime(date.year, date.month, date.day, h, m, tzinfo=tz).astimezone(dt.timezone.utc)


def rows_from_calendar(items, start, p):
    rows = []
    for it in items:
        date = start + dt.timedelta(days=it["day"] - 1)
        tags = list(dict.fromkeys(p["base_hashtags"] + it.get("hashtags", [])))
        rows.append({"persona": p["id"], "day": it["day"], "format": it["format"],
                     "scheduled_at": _when(p, date, it["format"]).isoformat(),
                     "title": it["title"], "caption": it["caption"], "hashtags": tags,
                     "shots": it.get("shots", []), "video": it.get("video"),
                     "platforms": it.get("platforms", ["instagram", "tiktok"])})
    return rows


def seed(path, start):
    p = persona.load()
    items = json.loads((ROOT / path).read_text())
    rows = rows_from_calendar(items, dt.date.fromisoformat(start), p)
    return store.insert("posts", rows)


PLAN_SYSTEM = """You plan one week of posts for a fictional, openly AI-generated influencer.
Rules: stay in her voice; never pretend she is human; no real people, no real brand logos,
no diet/medical/political content, no luxury flexing; every caption under 300 characters;
mix formats: 5 photo or carousel posts and 3 reels per week; build on what performed best."""


def plan(days=7):
    p = persona.load()
    latest = store.select("posts", "select=day,scheduled_at&order=scheduled_at.desc&limit=1")
    if latest and dt.datetime.fromisoformat(latest[0]["scheduled_at"]) > now() + dt.timedelta(days=10):
        return "more than 10 days already planned; skipping"
    start = (dt.datetime.fromisoformat(latest[0]["scheduled_at"]).date() + dt.timedelta(days=1)) if latest \
        else now().date() + dt.timedelta(days=1)
    first_day = (latest[0]["day"] or 0) + 1 if latest else 1
    recent = store.select("posts", "select=title,format,caption,post_stats(reach,likes,saves,shares,views)"
                                   "&status=eq.published&order=scheduled_at.desc&limit=28")
    user = (f"Persona:\n{json.dumps(p, ensure_ascii=False)}\n\nLast posts with stats:\n{json.dumps(recent)}\n\n"
            f"Plan days {first_day} to {first_day + days - 1}. Return a JSON array of objects: "
            '{"day": int, "format": "photo"|"carousel"|"reel", "title": str, "caption": str, '
            '"hashtags": [3-6 strings], "shots": [{"scene": str, "aspect": "4:5"|"9:16"}] (1 for photo, 3-5 for carousel, '
            '1 start frame for reel), "video": {"prompt": str, "seconds": 8} only for reels}. '
            "Scenes describe outfit, location, pose, expression, light and framing, never her face.")
    items = llm.ask_json(PLAN_SYSTEM, user)
    base = start - dt.timedelta(days=first_day - 1)  # so day N lands on the right date
    return store.insert("posts", rows_from_calendar(items, base, p))


def _one_image(p, shot, board_img, min_score):
    """Generate, check, retry. Returns (jpeg, qa) of the best attempt."""
    best = None
    for _ in range(MAX_ATTEMPTS):
        img = gemini.image(persona.image_prompt(p, shot["scene"], shot.get("aspect", "4:5")),
                           refs=[board_img], aspect=shot.get("aspect", "4:5"))
        qa = gemini.check(board_img, img)
        if best is None or qa["score"] > best[1]["score"]:
            best = (img, qa)
        if qa["score"] >= min_score and not qa.get("problems"):
            break
    return best


def generate(hours_ahead=48, limit=10):
    p = persona.load()
    board_img = board.load_board()
    min_score = store.setting("min_qa_score", 8)
    until = (now() + dt.timedelta(hours=hours_ahead)).isoformat()
    todo = store.select("posts", f"status=eq.planned&scheduled_at=lte.{until}&order=scheduled_at&limit={limit}")
    done = []
    for post in todo:
        store.update("posts", {"id": post["id"]}, {"status": "generating", "attempts": post["attempts"] + 1})
        try:
            urls, qas = [], []
            for i, shot in enumerate(post["shots"]):
                img, qa = _one_image(p, shot, board_img, min_score)
                qas.append(qa)
                urls.append(store.upload(f"{p['id']}/{post['id']}/{i + 1}.jpg", img, "image/jpeg"))
                if post["format"] == "reel" and i == 0:
                    vid = gemini.video(post["video"]["prompt"], img, post["video"].get("seconds", 8), "9:16")
                    urls.insert(0, store.upload(f"{p['id']}/{post['id']}/reel.mp4", vid, "video/mp4"))
            score = min(q["score"] for q in qas)
            problems = [x for q in qas for x in q.get("problems", [])]
            status = "ready" if score >= min_score and not problems else "qa_failed"
            store.update("posts", {"id": post["id"]}, {"status": status, "media_urls": urls,
                         "qa": {"score": score, "problems": problems, "per_image": qas}, "error": None})
        except Exception as e:  # keep going with the next post
            store.update("posts", {"id": post["id"]}, {"status": "planned" if post["attempts"] + 1 < MAX_ATTEMPTS
                                                       else "failed", "error": str(e)[:1000]})
        done.append(post["id"])
    return done


def publish():
    if store.setting("paused", False):
        return "paused"
    t = now().isoformat()
    due = store.select("posts", f"status=eq.approved&scheduled_at=lte.{t}&order=scheduled_at")
    if store.setting("autopilot", False):
        # Autopilot never auto-approves sponsored posts or anything the checker flagged.
        min_score = store.setting("min_qa_score", 8)
        for post in store.select("posts", f"status=eq.ready&sponsored=is.false&scheduled_at=lte.{t}"):
            qa = post.get("qa") or {}
            if qa.get("score", 0) >= min_score and not qa.get("problems"):
                due.append(post)
    results = []
    for post in due:
        if "instagram" not in post["platforms"]:
            continue
        store.update("posts", {"id": post["id"]}, {"status": "publishing"})
        try:
            media_id, link = instagram.publish(post)
            store.update("posts", {"id": post["id"]}, {"status": "published", "ig_media_id": media_id,
                                                       "ig_permalink": link, "error": None})
            results.append(link)
        except Exception as e:
            store.update("posts", {"id": post["id"]}, {"status": "failed", "error": str(e)[:1000]})
    return results


def stats():
    if now().weekday() == 0:  # Mondays: keep the Instagram token from expiring
        try:
            instagram.refresh_token()
        except Exception as e:
            print("token refresh failed:", e)
    since = (now() - dt.timedelta(days=30)).isoformat()
    rows = []
    for post in store.select("posts", f"status=eq.published&scheduled_at=gte.{since}&ig_media_id=not.is.null"):
        s = instagram.insights(post["ig_media_id"], post["format"])
        rows.append({"post_id": post["id"], "taken_at": now().date().isoformat(), **s})
    if rows:
        store.upsert("post_stats", rows)
    return rows
