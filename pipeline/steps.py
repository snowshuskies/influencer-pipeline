"""The daily jobs: seed, plan, generate, publish, stats."""
import json, datetime as dt
from zoneinfo import ZoneInfo
from . import gemini, llm, persona, store, instagram, tiktok, board, costs, schedule, http
from .config import MAX_ATTEMPTS, ROOT, get

REEL_LOOKAHEAD_HOURS = int(get("REEL_LOOKAHEAD_HOURS", "168"))  # photo reels: 7 days ahead
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _mine():
    """Query prefix so every step only touches the current model's posts."""
    return f"persona=eq.{persona.current()}&"


def _cfg(key, default):
    """A model's own switch (personas table), falling back to the shared settings."""
    row = store.model_row(persona.current())
    if row and row.get(key) is not None:
        return row[key]
    return store.setting(key, default)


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
mix formats: 5 photo or carousel posts and 3 reels per week; build on what performed best.
Reels: at most 1 per week is a "veo" video reel (she moves or speaks, costs money). Every other reel is a
"local" photo reel: 3 vertical stills of one moment (different framing or pose, same outfit and place) that
her laptop animates for free with gentle camera moves, so nobody speaks in it.
Audience and money: follow the persona's audience, currency and shopping fields. Captions in US English;
any price is in US dollars ($), never euros; outfits are pieces a US shopper can buy online.
Never name or tag brands or stores (brand deals are added by hand and labeled #ad)."""


def plan(days=7):
    p = persona.load()
    latest = store.select("posts", _mine() + "select=day,scheduled_at&order=scheduled_at.desc&limit=1")
    if latest and dt.datetime.fromisoformat(latest[0]["scheduled_at"]) > now() + dt.timedelta(days=10):
        return "more than 10 days already planned; skipping"
    tz = ZoneInfo(p["schedule"]["timezone"])  # her own calendar day, not the UTC one
    start = (schedule.parse(latest[0]["scheduled_at"]).astimezone(tz).date() + dt.timedelta(days=1)) if latest \
        else now().astimezone(tz).date() + dt.timedelta(days=1)
    first_day = (latest[0]["day"] or 0) + 1 if latest else 1
    recent = store.select("posts", _mine() + "select=title,format,caption,post_stats(reach,likes,saves,shares,views)"
                                   "&status=eq.published&order=scheduled_at.desc&limit=28")
    # Say which weekday and date each day number is, so a "sunday ..." caption lands on a Sunday
    # and outfits suit the season (the planner used to guess, and every weekday came out one day off).
    calendar = ", ".join(f"day {first_day + i} = {start + dt.timedelta(days=i):%A %B %-d}" for i in range(days))
    user = (f"Persona:\n{json.dumps(p, ensure_ascii=False)}\n\nLast posts with stats:\n{json.dumps(recent)}\n\n"
            f"Plan days {first_day} to {first_day + days - 1} ({calendar}). If a caption names a weekday, "
            "it must be that day's weekday. Dress for the season and weather in her city on those dates. "
            "Return a JSON array of objects: "
            '{"day": int, "format": "photo"|"carousel"|"reel", "title": str, "caption": str, '
            '"hashtags": [3-6 strings], "shots": [{"scene": str, "aspect": "4:5"|"9:16"}] (1 for photo, 3-5 for carousel, '
            '3 stills for a local reel, 1 start frame for a veo reel), "video": {"engine": "local"} or '
            '{"engine": "veo", "prompt": str, "seconds": 8} only for reels}. '
            "Scenes describe outfit, location, pose, expression, light and framing, never her face.")
    if not gemini.video_on():
        user += ' Paid video is switched off this week: every reel is {"engine": "local"}, none is "veo".'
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
        # Only pay for another try when this one is clearly off. The face check rarely scores above 7,
        # so chasing min_score on a good image just triples the cost; a 7 goes to review instead.
        if (qa["score"] >= min_score or qa["score"] >= 6) and not qa.get("problems"):
            break
    face = persona.board_dir() / "face.jpg"
    if best and face.exists():  # her established moles and freckles, same spot every photo (free)
        from . import marks
        img, best[1]["marks"] = marks.fix(face.read_bytes(), best[0])
        best = (img, best[1])
    return best


def reel_engine(post):
    """'veo' (paid video, made here) or 'local' (free photo reel made by the laptop Reel Maker)."""
    return ((post.get("video") or {}).get("engine") or "local").lower()


def has_video(post):
    return any(u.lower().split("?")[0].endswith(".mp4") for u in post.get("media_urls") or [])


def generate(hours_ahead=48, limit=10):
    p = persona.load()
    board_img = board.load_board()
    min_score = _cfg("min_qa_score", 8)
    until = (now() + dt.timedelta(hours=hours_ahead)).isoformat()
    todo = store.select("posts", _mine() + f"status=eq.planned&scheduled_at=lte.{until}&order=scheduled_at&limit={limit}")
    # Photo reels start a week early: the laptop makes several free versions to pick from, so a
    # buffer is always ready. Same stills, same cost, just sooner.
    reel_until = (now() + dt.timedelta(hours=max(hours_ahead, REEL_LOOKAHEAD_HOURS))).isoformat()
    seen = {t["id"] for t in todo}
    for r in store.select("posts", _mine() + f"status=eq.planned&format=eq.reel&scheduled_at=lte.{reel_until}&order=scheduled_at"):
        if r["id"] not in seen and reel_engine(r) == "local" and len(todo) < limit:
            todo.append(r)
    if not gemini.video_on():  # paid video is off: don't pay for a start frame that can't become a reel
        for post in [x for x in todo if x["format"] == "reel" and reel_engine(x) == "veo"]:
            todo.remove(post)
            if not post.get("error"):
                store.update("posts", {"id": post["id"]}, {"error": "paid video reels are off (no working video "
                             "model yet): reject it, or use a ready-made reel for it"})
    done = []
    for post in todo:
        store.update("posts", {"id": post["id"]}, {"status": "generating", "attempts": post["attempts"] + 1})
        try:
            urls, qas = [], []
            for i, shot in enumerate(post["shots"]):
                img, qa = _one_image(p, shot, board_img, min_score)
                qas.append(qa)
                urls.append(store.upload(f"{p['id']}/{post['id']}/{i + 1}.jpg", img, "image/jpeg"))
                if post["format"] == "reel" and i == 0 and reel_engine(post) == "veo":
                    vid = gemini.video(post["video"]["prompt"], img, post["video"].get("seconds", 8), "9:16")
                    urls.insert(0, store.upload(f"{p['id']}/{post['id']}/reel.mp4", vid, "video/mp4"))
            score = min(q["score"] for q in qas)
            problems = [x for q in qas for x in q.get("problems", [])]
            status = "ready" if score >= min_score and not problems else "qa_failed"
            if post["format"] == "reel" and reel_engine(post) == "local" and status == "ready":
                status = "generated"  # stills are fine; the laptop Reel Maker adds the video and sets it ready
            store.update("posts", {"id": post["id"]}, {"status": status, "media_urls": urls,
                         "qa": {"score": score, "problems": problems, "per_image": qas}, "error": None})
        except costs.BudgetReached:
            store.update("posts", {"id": post["id"]}, {"status": "planned", "attempts": post["attempts"]})
            raise  # stop this model's run; the post stays planned for when there's budget
        except Exception as e:  # keep going with the next post
            store.update("posts", {"id": post["id"]}, {"status": "planned" if post["attempts"] + 1 < MAX_ATTEMPTS
                                                       else "failed", "error": str(e)[:1000]})
        done.append(post["id"])
    return done


def publish():
    # The shared "paused" setting pauses every model; each model can also be paused alone.
    if store.setting("paused", False) or (store.model_row(persona.current()) or {}).get("paused"):
        return "paused"
    t_now = now()
    t = t_now.isoformat()
    due = store.select("posts", _mine() + f"status=eq.approved&scheduled_at=lte.{t}&order=scheduled_at")
    if _cfg("autopilot", False):
        # Autopilot never auto-approves sponsored posts or anything the checker flagged.
        min_score = _cfg("min_qa_score", 8)
        for post in store.select("posts", _mine() + f"status=eq.ready&sponsored=is.false&scheduled_at=lte.{t}"):
            qa = post.get("qa") or {}
            if qa.get("score", 0) >= min_score and not qa.get("problems"):
                due.append(post)
    # manual: you post it from the TikTok tab; drafts/direct: sent by the API once her TikTok is connected
    tt = tiktok.mode() if tiktok.connected() else "manual"
    results = []
    # Never post in a burst (Instagram flags that): see pipeline/schedule.py.
    p = persona.load()
    tz = ZoneInfo(p["schedule"]["timezone"])
    everything = store.select("posts", _mine() + "select=id,status,format,caption,scheduled_at")
    sent = [schedule.parse(x["scheduled_at"]) for x in everything if x["status"] in ("publishing", "published")]
    moved, posted_now = [], 0
    for post in sorted(due, key=lambda x: str(x["scheduled_at"])):
        late = t_now - schedule.parse(post["scheduled_at"])
        recent = [s for s in sent if t_now - s < dt.timedelta(hours=24)]
        too_soon = any(abs(t_now - s) < dt.timedelta(hours=schedule.MIN_GAP_HOURS) for s in sent)
        if late > dt.timedelta(hours=schedule.GRACE_HOURS) or posted_now >= schedule.PER_RUN or too_soon or \
                len(recent) >= schedule.MAX_PER_DAY:
            taken = [x for x in schedule.taken_slots(everything, skip_id=post["id"])
                     if x[0] > t_now - dt.timedelta(days=1)]
            when = schedule.next_slot(p, post, taken, t_now)
            note = ("missed its time" if late > dt.timedelta(hours=schedule.GRACE_HOURS)
                    else "too close to another post")
            store.update("posts", {"id": post["id"]}, {"scheduled_at": when.isoformat(), "error":
                         f"Moved to {when.astimezone(tz):%a %b %-d, %-I:%M %p} ({note}; no posting in bursts)"})
            for x in everything:
                if x["id"] == post["id"]:
                    x["scheduled_at"] = when.isoformat()
            moved.append(post["id"])
            continue
        if _send(post, tt, results, t_now):
            posted_now += 1
            sent.append(t_now)
    if moved:
        print(f"moved {len(moved)} post(s) to later slots instead of posting them late or in a burst")
    _check_tiktok(tt)
    return results


def _send(post, tt, results, t_now):
    """Post one approved post. Returns True if it went out (or was tried) on a platform."""
    want_ig = "instagram" in post["platforms"] and not post.get("ig_media_id")
    want_tt = ("tiktok" in post["platforms"] and tt != "manual" and not post.get("tiktok_done")
               and not post.get("tt_publish_id"))
    if not want_ig and not want_tt:
        if "instagram" in post["platforms"] or tt != "manual":
            store.update("posts", {"id": post["id"]}, {"status": "published"})
        return False  # TikTok by hand only: it waits in the TikTok tab
    if post["format"] == "reel" and not has_video(post):
        store.update("posts", {"id": post["id"]}, {"error": "waiting for the laptop reel (run Make reels.bat)"})
        return False
    # scheduled_at becomes the real posting time, so the gap to the next post is measured exactly
    store.update("posts", {"id": post["id"]}, {"status": "publishing", "scheduled_at": t_now.isoformat()})
    fields, errors = {}, []
    if want_ig:
        try:
            media_id, link = instagram.publish(post)
            fields.update({"ig_media_id": media_id, "ig_permalink": link})
            results.append(link)
        except Exception as e:
            errors.append(f"Instagram: {e}")
    if want_tt:
        try:
            pub_id, st, tt_post = tiktok.publish(post, tt)
            fields.update({"tt_publish_id": pub_id, "tt_status": st, "tt_post_id": tt_post,
                           "tiktok_done": st == "posted"})
            results.append(f"tiktok:{st}")
        except (Exception, SystemExit) as e:
            fields["tt_status"] = "failed"
            errors.append(f"TikTok: {e}")
    fields.update({"status": "failed" if errors else "published",
                   "error": " | ".join(errors)[:1000] if errors else None})
    store.update("posts", {"id": post["id"]}, fields)
    return True


def _check_tiktok(tt):
    """TikTok sends still in progress, and drafts waiting in her inbox: did they go up?"""
    if tt == "manual":
        return
    for post in store.select("posts", _mine() + "tt_status=in.(sending,in_drafts)&tiktok_done=is.false"):
        try:
            ch = tiktok.check(post)
            if ch:
                store.update("posts", {"id": post["id"]}, ch)
        except Exception as e:
            print("TikTok check skipped:", e)


def video_test(post_id, prompt, seconds=6):
    """One paid test clip from a post's first approved still. Saves out/video-test.mp4 and uploads it
    to media/<model>/video-test/<post id>.mp4. Nothing is posted and the post isn't changed."""
    if not gemini.video_on():
        raise SystemExit("Set VIDEO_MODEL first (e.g. gemini-omni-1.1-flash).")
    post = store.select("posts", _mine() + f"id=eq.{post_id}")[0]
    still = next(u for u in post["media_urls"] if u.lower().split("?")[0].endswith((".jpg", ".jpeg", ".png")))
    frame = gemini.to_jpeg(http.ok(http.request("GET", still)).content)
    vid = gemini.video(prompt, frame, seconds, "9:16")
    out = ROOT / "out"; out.mkdir(exist_ok=True)
    (out / "video-test.mp4").write_bytes(vid)
    url = store.upload(f"{persona.current()}/video-test/{post_id}.mp4", vid, "video/mp4")
    return {"url": url, "bytes": len(vid), "cost": costs.summary()}


def respread(start):
    """Move every post that hasn't gone out onto fresh, safe slots from `start` (a date) on.
    Captions that name a weekday keep that weekday."""
    p = persona.load()
    tz = ZoneInfo(p["schedule"]["timezone"])
    begin = dt.datetime.combine(dt.date.fromisoformat(start), dt.time(0), tzinfo=tz)
    posts = store.select("posts", _mine() + "select=id,status,format,caption,scheduled_at&order=scheduled_at")
    out = []
    for post, when in schedule.respread(p, posts, max(begin, now())):
        if schedule.parse(post["scheduled_at"]) != when:
            store.update("posts", {"id": post["id"]}, {"scheduled_at": when.isoformat()})
        out.append(f"{when.astimezone(tz):%a %b %d %H:%M} {post['format']}: {(post.get('caption') or '')[:50]}")
    return out


def stats():
    if now().weekday() == 0:  # Mondays: keep the Instagram token from expiring
        try:
            instagram.refresh_token()
        except Exception as e:
            print("token refresh failed:", e)
    if tiktok.connected():  # keeps her TikTok sign-in fresh (it lasts a year) and her post options current
        try:
            tiktok.refresh()
            tiktok.creator_info()
        except Exception as e:
            print("TikTok refresh failed:", e)
    try:  # follower count for the hub's growth plan (Money tab); never breaks the stats run
        n = instagram.followers()
        if n is not None:
            store.upsert("account_stats", [{"persona": persona.current(), "taken_on": now().date().isoformat(),
                                             "followers": int(n)}])
    except Exception as e:
        print("follower count skipped:", e)
    since = (now() - dt.timedelta(days=30)).isoformat()
    rows = []
    for post in store.select("posts", _mine() + f"status=eq.published&scheduled_at=gte.{since}&ig_media_id=not.is.null"):
        s = instagram.insights(post["ig_media_id"], post["format"])
        rows.append({"post_id": post["id"], "taken_at": now().date().isoformat(), **s})
    if rows:
        store.upsert("post_stats", rows)
    return rows


NEW_MODEL_SYSTEM = """You design a fictional, openly AI-generated adult influencer (21 or older) for Instagram and TikTok.
She is invented: never base her on, or name, a real person. Fashion, lifestyle, travel, fitness or food niches only;
no adult content. Return one JSON object with exactly the same keys and structure as the example persona,
with every value rewritten for the new model. Keep the disclosure lines (bio must say she is AI-generated,
disclosure_tag "#aigenerated", base_hashtags start with "#aigenerated"). Keep never_talk_about and negative
at least as strict as the example. Pick posting times that differ from the times already taken."""


def new_model(pid, name, brief):
    """Draft persona/<id>.yaml for a new model from a short description, and add her to the hub."""
    import yaml
    if not persona.ID_RE.match(pid or ""):
        raise SystemExit(f"Bad model id {pid!r}: use lowercase letters, numbers, - or _ (e.g. sofia).")
    path = ROOT / "persona" / f"{pid}.yaml"
    if path.exists():
        raise SystemExit(f"persona/{pid}.yaml already exists.")
    example = persona.load(persona.all_ids()[0]) if persona.all_ids() else {}
    taken = sorted({t for i in persona.all_ids() for t in persona.load(i).get("schedule", {}).get("feed_post_times", [])})
    user = (f"Example persona:\n{json.dumps(example, ensure_ascii=False)}\n\nNew model id: {pid}\nName: {name}\n"
            f"Description from the owner: {brief}\nPosting times already taken: {taken}")
    from . import costs
    costs.model = pid  # what her profile costs belongs to her, not to the model the run started with
    try:
        p = llm.ask_json(NEW_MODEL_SYSTEM, user)
    finally:
        costs.model = None
    p["id"], p["name"] = pid, name
    p.pop("board_dir", None)
    if "#aigenerated" not in p.get("base_hashtags", []):
        p["base_hashtags"] = ["#aigenerated"] + p.get("base_hashtags", [])
    p["disclosure_tag"] = "#aigenerated"
    p["budget"] = {"monthly_target_usd": 12, "monthly_max_usd": 50}
    if int(p.get("age", 0)) < 21:
        p["age"] = 24
    for key in ("look", "schedule", "bio", "voice", "negative"):
        if key not in p:
            raise SystemExit(f"The draft is missing '{key}'. Run the workflow again.")
    path.write_text("# Drafted by the New model workflow. Edit freely before building her board.\n"
                    + yaml.safe_dump(p, sort_keys=False, allow_unicode=True))
    try:
        # Her life story: cheap (one Claude call), so every new model gets one straight away.
        from . import portfolio, archive
        archive.record("new profile", pid, name=name, brief=brief, file=f"persona/{pid}.yaml")
        costs.model = pid
        try:
            portfolio.background(persona.load(pid), pid=pid)
        finally:
            costs.model = None
    except Exception as e:  # the profile still counts; the portfolio step writes the story later
        print(f"Background story skipped: {e}")
    try:
        # Off until her board is built and her Instagram is warmed up; switch her on in the hub.
        store.upsert("personas", [{"id": pid, "name": name.split()[0], "active": False}])
    except SystemExit:
        pass  # no database yet; the file is enough
    return path
