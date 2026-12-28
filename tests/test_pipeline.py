"""End-to-end run with every outside service faked: no keys, no money, no network.
Run: python -m pytest -q   (or: python -m unittest)"""
import base64, io, json, os, re, shutil, tempfile, unittest, uuid, datetime as dt
from urllib.parse import urlparse, parse_qs, unquote
from unittest import mock
from PIL import Image

os.environ.update({"RUN_BUDGET_USD": "1000", "ANTHROPIC_API_KEY": "x", "GEMINI_API_KEY": "x", "SUPABASE_URL": "https://fake.supabase.co",
                   "SUPABASE_SERVICE_KEY": "x", "IG_USER_ID": "1784", "IG_ACCESS_TOKEN": "x"})
from pipeline import steps, board, persona, http, store  # noqa: E402


def png(color=(200, 150, 120)):
    b = io.BytesIO(); Image.new("RGB", (64, 80), color).save(b, "PNG"); return b.getvalue()


class Resp:
    def __init__(self, url, status=200, body=None, content=b""):
        self.url, self.status_code, self._b, self.content, self.request = url, status, body, content, None
        self.text = json.dumps(body) if body is not None else ""
    def json(self): return self._b


class Fake:
    """A tiny stand-in for Supabase, Gemini, Veo, Claude and the Instagram API."""
    def __init__(self):
        self.tables = {"posts": [], "post_stats": [], "account_stats": [], "settings": [
            {"key": "autopilot", "value": False}, {"key": "paused", "value": False}, {"key": "min_qa_score", "value": 8}]}
        self.files, self.ig, self.check_scores, self.calls = {}, [], [], []

    def _filter(self, rows, q):
        for k, vals in q.items():
            if k in ("select", "order", "limit"):
                continue
            op, _, v = vals[0].partition(".")
            def ok(r, k=k, op=op, v=v):
                x = r.get(k)
                if op == "eq": return str(x).lower() == v.lower() if isinstance(x, bool) else str(x) == v
                if op == "in": return str(x) in v.strip("()").split(",")
                if op == "is": return (x is None) if v == "null" else (x is (v == "true"))
                if op == "not": return x is not None
                if op == "lte": return str(x) <= v
                if op == "gte": return str(x) >= v
                return True
            rows = [r for r in rows if ok(r)]
        if "order" in q:
            f = q["order"][0].split(".")
            rows = sorted(rows, key=lambda r: str(r.get(f[0])), reverse=len(f) > 1 and f[1] == "desc")
        if "limit" in q:
            rows = rows[: int(q["limit"][0])]
        return rows

    def __call__(self, method, url, **kw):
        self.calls.append((method, url))
        u = urlparse(url); q = parse_qs(u.query)
        if "supabase.co/rest/v1/" in url:
            t = u.path.split("/")[-1]; rows = self.tables[t]
            if method == "GET":
                out = self._filter(rows, q)
                if "post_stats(" in q.get("select", [""])[0]:
                    out = [dict(r, post_stats=[s for s in self.tables["post_stats"] if s["post_id"] == r["id"]]) for r in out]
                return Resp(url, body=out)
            if method == "POST":
                new = kw["json"] if isinstance(kw["json"], list) else [kw["json"]]
                for n in new:
                    if t == "posts":
                        n = {"id": str(uuid.uuid4()), "status": "planned", "attempts": 0, "media_urls": [], "qa": None,
                             "sponsored": False, "ig_media_id": None, "tiktok_done": False, **n}
                    rows.append(n)
                return Resp(url, 201, new)
            if method == "PATCH":
                hit = self._filter(rows, q)
                for r in hit: r.update(kw["json"])
                return Resp(url, body=hit)
        if "/storage/v1/object/media/" in url:
            self.files[url] = kw["data"]; return Resp(url, body={})
        if "anthropic.com" in url:
            plan = [{"day": d, "format": "photo", "title": f"Planned {d}", "caption": "test caption",
                     "hashtags": ["#x"], "shots": [{"scene": "cafe", "aspect": "4:5"}]} for d in range(31, 38)]
            return Resp(url, body={"content": [{"type": "text", "text": json.dumps(plan)}]})
        if url.endswith("/models?pageSize=1000"):
            return Resp(url, body={"models": [{"name": "models/gemini-3.1-flash", "supportedGenerationMethods": ["generateContent"]}]})
        if ":batchGenerateContent" in url:  # half-price batch: finishes at once in the fake
            reqs = kw["json"]["batch"]["input_config"]["requests"]["requests"]
            self.batches = getattr(self, "batches", 0) + 1
            img = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": base64.b64encode(png()).decode()}}]}}]}
            return Resp(url, body={"name": "batches/b1", "done": True, "metadata": {"state": "BATCH_STATE_SUCCEEDED"},
                                   "response": {"inlinedResponses": {"inlinedResponses": [
                                       {"response": img, "metadata": r["metadata"]} for r in reqs]}}})
        if ":generateContent" in url and any(k in url.split("models/")[1].split(":")[0] for k in ("image", "banana")):
            return Resp(url, body={"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": base64.b64encode(png()).decode()}}]}}]})
        if ":generateContent" in url:  # quality check
            sc = self.check_scores.pop(0) if self.check_scores else 9
            return Resp(url, body={"candidates": [{"content": {"parts": [{"text": json.dumps({"same_person": sc, "quality": 9, "problems": []})}]}}]})
        if url.endswith("/v1beta/interactions"):
            self.omni = kw.get("json")
            return Resp(url, body={"id": "v1_x", "status": "completed", "usage": {"total_output_tokens": 34752},
                                   "steps": [{"type": "model_output", "content": [
                                       {"type": "video", "mime_type": "video/mp4",
                                        "data": base64.b64encode(b"MP4").decode()}]}]})
        if ":predictLongRunning" in url:
            return Resp(url, body={"name": "operations/v1", "done": False})
        if url.endswith("operations/v1"):
            return Resp(url, body={"name": "operations/v1", "done": True, "response": {"generateVideoResponse": {"generatedSamples": [{"video": {"uri": "https://gen.example/video.mp4"}}]}}})
        if url == "https://gen.example/video.mp4":
            return Resp(url, content=b"MP4DATA")
        if "open.tiktokapis.com" in url or url.startswith("https://upload.tiktok.example/"):
            self.tt = getattr(self, "tt", [])
            self.tt.append((u.path, kw.get("json") or kw.get("data"), kw.get("headers") or {}))
            if method == "PUT":
                return Resp(url, 201, {})
            if u.path.endswith("/oauth/token/"):
                return Resp(url, body={"access_token": "tt-new", "expires_in": 86400, "refresh_token": "r2",
                                       "refresh_expires_in": 31536000, "scope": "video.publish,video.upload"})
            if u.path.endswith("/creator_info/query/"):
                return Resp(url, body={"data": {"creator_nickname": "Mara", "creator_username": "mara.vance42",
                                                "privacy_level_options": ["PUBLIC_TO_EVERYONE", "SELF_ONLY"],
                                                "comment_disabled": False, "duet_disabled": False,
                                                "stitch_disabled": True, "max_video_post_duration_sec": 600},
                                       "error": {"code": "ok"}})
            if u.path.endswith("/status/fetch/"):
                st = getattr(self, "tt_status", "PUBLISH_COMPLETE")
                return Resp(url, body={"data": {"status": st, "publicaly_available_post_id": [7351] if st == "PUBLISH_COMPLETE" else []},
                                       "error": {"code": "ok"}})
            if u.path.endswith("/init/"):
                return Resp(url, body={"data": {"publish_id": f"v_pub_{len(self.tt)}",
                                                "upload_url": "https://upload.tiktok.example/up?x=1"}, "error": {"code": "ok"}})
        if url.startswith("https://fake.supabase.co/storage/v1/object/public/media/"):
            return Resp(url, content=png() if url.endswith(".jpg") else b"MP4" * 100)
        if "graph.instagram.com" in url or "graph.facebook.com" in url:
            if "refresh_access_token" in url:
                return Resp(url, body={"access_token": "new", "expires_in": 5184000})
            data = kw.get("data") or kw.get("params") or {}
            if method == "POST" and u.path.endswith("/media"):
                self.ig.append(dict(data)); return Resp(url, body={"id": f"c{len(self.ig)}"})
            if method == "POST" and u.path.endswith("/media_publish"):
                return Resp(url, body={"id": "m" + data["creation_id"]})
            if "/insights" in u.path:
                return Resp(url, body={"data": [{"name": n, "values": [{"value": 10}]} for n in data["metric"].split(",")]})
            if data.get("fields") == "status_code":
                return Resp(url, body={"status_code": "FINISHED"})
            if data.get("fields") == "followers_count":
                return Resp(url, body={"followers_count": 137, "id": "1"})
            if data.get("fields") == "permalink":
                return Resp(url, body={"permalink": "https://instagram.com/p/abc"})
        raise AssertionError(f"unexpected call {method} {url}")


class _Base(unittest.TestCase):
    def setUp(self):
        self.fake = Fake()
        self.p1 = mock.patch.object(http.session, "request", side_effect=self.fake)
        self.p2 = mock.patch("time.sleep")
        self.p1.start(); self.p2.start()
        self.tmp = tempfile.mkdtemp()
        self.p3 = mock.patch.object(persona, "board_dir", return_value=__import__("pathlib").Path(self.tmp))
        self.p3.start()
        from pipeline import archive
        self.p4 = mock.patch.object(archive, "model_dir", side_effect=lambda pid=None: __import__("pathlib").Path(self.tmp))
        self.p4.start()
        from pipeline import costs, marks
        costs.reset()
        self.p5 = mock.patch.object(marks, "fix", side_effect=lambda face, img: (img, {"applied": False}))
        self.p5.start()

    def tearDown(self):
        mock.patch.stopall(); shutil.rmtree(self.tmp)

    def no_pacing(self):
        """For tests about what gets posted, not when: switch off the anti-burst pacing."""
        from pipeline import schedule
        mock.patch.multiple(schedule, GRACE_HOURS=1e9, MIN_GAP_HOURS=0, MAX_PER_DAY=999, PER_RUN=999).start()

class PipelineTest(_Base):
    def test_board(self):
        paths = board.candidates(2)
        self.assertEqual(len(paths), 2)
        out = board.build(1)
        im = Image.open(out)
        self.assertEqual(im.size, (1920, 1080))

    def _seed_and_board(self):
        board.candidates(1); board.build(1)
        rows = steps.seed("content/calendar.json", (steps.now().date() - dt.timedelta(days=2)).isoformat())
        self.assertEqual(len(rows), 30)
        # Make timing deterministic: days 1-3 are due (day 1 earliest), the rest are 5+ days out.
        for i, r in enumerate(self.fake.tables["posts"]):
            delta = dt.timedelta(hours=-3 + i) if i < 3 else dt.timedelta(days=5 + i)
            r["scheduled_at"] = (steps.now() + delta).isoformat()
        return rows

    def test_full_flow(self):
        self.no_pacing()
        self._seed_and_board()
        posts = self.fake.tables["posts"]
        self.assertTrue(all("#aigenerated" in p["hashtags"] for p in posts))
        done = steps.generate(hours_ahead=0)
        self.assertEqual(len(done), 3)  # days 1-3 are due
        # The day-2 reel has no engine set, so it's a free laptop photo reel: stills only, no Veo call.
        reel = next(p for p in posts if p["format"] == "reel" and p["day"] == 2)
        self.assertEqual(reel["status"], "generated")
        self.assertFalse(any(":predictLongRunning" in u for _, u in self.fake.calls))
        self.assertFalse(steps.has_video(reel))
        ready = [p for p in posts if p["status"] == "ready"]
        self.assertEqual(len(ready), 2)
        carousel = next(p for p in posts if p["format"] == "carousel" and p["status"] == "ready")
        self.assertEqual(len(carousel["media_urls"]), 3)

        # Month 1: nothing posts until approved.
        self.assertEqual(steps.publish(), [])
        reel["status"] = "approved"  # approved before the laptop made its video: it waits
        for p in ready: p["status"] = "approved"
        self.assertEqual(len(steps.publish()), 2)
        self.assertEqual(reel["status"], "approved")
        self.assertIn("laptop", reel["error"])
        # The laptop Reel Maker attaches its video (what tools/reelmaker does through Supabase).
        reel["media_urls"].insert(0, "https://fake.supabase.co/storage/v1/object/public/media/mara/x/reel.mp4")
        links = steps.publish()
        self.assertEqual(len(links), 1)
        ready.append(reel)
        self.assertTrue(all(p["status"] == "published" for p in ready))
        parents = [c for c in self.fake.ig if c.get("caption")]
        self.assertTrue(parents and all(c["is_ai_generated"] == "true" for c in parents))
        self.assertTrue(any(c.get("media_type") == "REELS" for c in self.fake.ig))
        self.assertTrue(any(c.get("media_type") == "CAROUSEL" for c in self.fake.ig))
        # carousel children must not carry the AI flag (the API rejects it there)
        self.assertTrue(all("is_ai_generated" not in c for c in self.fake.ig if c.get("is_carousel_item")))

        with mock.patch.object(steps, "now", return_value=dt.datetime(2026, 12, 7, 12, tzinfo=dt.timezone.utc)):
            rows = steps.stats()  # a Monday: also refreshes the token
        self.assertTrue(any(s["key"] == "ig_token" and s["value"] == "new" for s in self.fake.tables["settings"]))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["likes"], 10)
        self.assertEqual(self.fake.tables["account_stats"],
                         [{"persona": "mara", "taken_on": "2026-12-07", "followers": 137}])

    def test_photo_reels_start_a_week_early(self):
        self._seed_and_board()
        posts = self.fake.tables["posts"]
        early, veo = posts[4], posts[8]  # day 5 and day 9 reels
        for r in (early, veo):
            r["scheduled_at"] = (steps.now() + dt.timedelta(days=5)).isoformat()
        veo["video"] = dict(veo.get("video") or {}, engine="veo")
        done = steps.generate(hours_ahead=0)
        self.assertIn(early["id"], done)
        self.assertEqual(early["status"], "generated")  # stills ready for the laptop's versions
        self.assertNotIn(veo["id"], done)  # paid video keeps the normal 48-hour window
        self.assertEqual(posts[5]["status"], "planned")  # other posts too

    def test_veo_reel_waits_while_paid_video_is_off(self):
        self._seed_and_board()
        reel = next(p for p in self.fake.tables["posts"] if p["format"] == "reel" and p["day"] == 2)
        reel["video"] = dict(reel["video"], engine="veo")
        steps.generate(hours_ahead=0)
        self.assertEqual(reel["status"], "planned")  # nothing paid for
        self.assertIn("paid video", reel["error"])
        self.assertFalse(any(":predictLongRunning" in u for _, u in self.fake.calls))

    def test_omni_video_uses_interactions_and_logs_billed_tokens(self):
        from pipeline import gemini, costs
        mock.patch.object(gemini, "VIDEO_MODEL", "gemini-omni-1.1-flash").start()
        vid = gemini.video("she walks", png(), 6, "9:16")
        self.assertEqual(vid, b"MP4")
        b = self.fake.omni
        self.assertEqual(b["model"], "gemini-omni-1.1-flash")
        self.assertEqual([i["type"] for i in b["input"]], ["image", "text"])
        self.assertEqual(b["response_format"], {"type": "video", "aspect_ratio": "9:16", "resolution": "720p"})
        self.assertAlmostEqual(costs.spent, 34752 * 17.5 / 1e6, places=4)  # 6 s at 720p, about $0.61

    def test_veo_reel_is_made_in_the_cloud(self):
        from pipeline import gemini
        mock.patch.object(gemini, "VIDEO_MODEL", "a-video-model").start()
        self._seed_and_board()
        reel = next(p for p in self.fake.tables["posts"] if p["format"] == "reel" and p["day"] == 2)
        reel["video"] = dict(reel["video"], engine="veo")
        steps.generate(hours_ahead=0)
        self.assertEqual(reel["status"], "ready")
        self.assertTrue(reel["media_urls"][0].endswith("reel.mp4"))
        self.assertTrue(any(":predictLongRunning" in u for _, u in self.fake.calls))

    def test_retry_then_flag(self):
        self._seed_and_board()
        self.fake.check_scores = [3, 4, 5]  # day 1: all three attempts look like someone else
        steps.generate(hours_ahead=-2.5)  # only day 1 is due
        p = self.fake.tables["posts"][0]
        self.assertEqual(p["status"], "qa_failed")
        self.assertEqual(p["qa"]["score"], 5)

    def test_autopilot_and_pause(self):
        self._seed_and_board()
        steps.generate(hours_ahead=0)
        sett = {s["key"]: s for s in self.fake.tables["settings"]}
        self.fake.tables["posts"][0]["sponsored"] = True
        sett["autopilot"]["value"] = True
        sett["paused"]["value"] = True
        self.assertEqual(steps.publish(), "paused")
        sett["paused"]["value"] = False
        # sponsored one still waits, and so does the photo reel until the laptop adds its video
        self.assertEqual(len(steps.publish()), 1)
        self.assertEqual(self.fake.tables["posts"][0]["status"], "ready")

    def test_plan_skips_when_queue_full_and_plans_when_low(self):
        self._seed_and_board()
        self.assertIn("skipping", steps.plan())
        for p in self.fake.tables["posts"]:
            p["scheduled_at"] = (steps.now() + dt.timedelta(days=p["day"] / 10)).isoformat()
        self.fake.tables["posts"][-1]["day"] = 30
        new = steps.plan()
        self.assertEqual(len(new), 7)
        self.assertEqual(new[0]["day"], 31)


class MultiModelTest(_Base):
    """Two models share one database; each keeps her own queue, switches and Instagram login."""
    def setUp(self):
        super().setUp()
        self.no_pacing()
        import yaml
        from pipeline.config import ROOT
        self.lena = ROOT / "persona" / "lena.yaml"
        p = yaml.safe_load((ROOT / "persona" / "mara.yaml").read_text())
        p.update(id="lena", name="Lena Test"); p.pop("board_dir")
        self.lena.write_text(yaml.safe_dump(p))
        self.fake.tables["personas"] = [
            {"id": "mara", "name": "Mara", "active": True, "paused": False, "autopilot": False, "min_qa_score": 8},
            {"id": "lena", "name": "Lena", "active": True, "paused": False, "autopilot": False, "min_qa_score": 8}]
        self.fake.tables["persona_secrets"] = [{"persona": "lena", "ig_user_id": "999", "ig_token": "lena-token"}]

    def tearDown(self):
        self.lena.unlink(missing_ok=True)
        persona._current = None
        from pipeline import instagram; instagram._tokens.clear()
        super().tearDown()

    def _due(self, pid, n=2):
        for i in range(n):
            self.fake.tables["posts"].append({
                "id": f"{pid}{i}", "persona": pid, "day": i + 1, "format": "photo", "platforms": ["instagram"],
                "scheduled_at": (steps.now() - dt.timedelta(hours=1)).isoformat(), "title": "t", "caption": "c",
                "hashtags": ["#aigenerated"], "shots": [{"scene": "cafe"}], "status": "approved", "attempts": 0,
                "media_urls": ["https://x/1.jpg"], "qa": None, "sponsored": False, "ig_media_id": None, "tiktok_done": False})

    def test_each_model_posts_only_her_own_posts_with_her_own_login(self):
        from pipeline import run
        self._due("mara"); self._due("lena")
        self.fake.tables["personas"][0]["paused"] = True  # Mara paused alone
        with mock.patch("builtins.print"):
            run.main(["publish"])
        posts = {p["id"]: p["status"] for p in self.fake.tables["posts"]}
        self.assertEqual(posts, {"mara0": "approved", "mara1": "approved", "lena0": "published", "lena1": "published"})
        ig_calls = [u for m, u in self.fake.calls if "graph.instagram.com" in u and m == "POST"]
        self.assertTrue(ig_calls and all("/999/" in u for u in ig_calls))

    def test_inactive_model_is_skipped_and_shared_pause_stops_all(self):
        from pipeline import run
        self._due("mara"); self._due("lena")
        self.fake.tables["personas"][1]["active"] = False
        with mock.patch("builtins.print"):
            run.main(["publish"])
        self.assertTrue(all(p["status"] == ("published" if p["persona"] == "mara" else "approved") for p in self.fake.tables["posts"]))
        self._due("lena", 1); self.fake.tables["personas"][1]["active"] = True
        self.fake.tables["posts"][-1]["id"] = "lena9"
        next(s for s in self.fake.tables["settings"] if s["key"] == "paused")["value"] = True
        with mock.patch("builtins.print"):
            run.main(["publish"])
        self.assertEqual(next(p for p in self.fake.tables["posts"] if p["id"] == "lena9")["status"], "approved")

    def test_model_without_login_fails_alone(self):
        from pipeline import run
        self.fake.tables["persona_secrets"] = []
        self._due("mara", 1); self._due("lena", 1)
        with mock.patch("builtins.print"), self.assertRaises(SystemExit):
            run.main(["publish"])  # exits non-zero so the run shows red...
        st = {p["persona"]: p["status"] for p in self.fake.tables["posts"]}
        self.assertEqual(st["mara"], "published")  # ...but Mara still posted (env login)

    def test_new_model_draft(self):
        from pipeline import llm
        from pipeline.config import ROOT
        draft = dict(persona.load("mara"), age=19)
        out = ROOT / "persona" / "sofia.yaml"
        try:
            with mock.patch.object(llm, "ask_json", return_value=draft):
                steps.new_model("sofia", "Sofia Ruiz", "yoga in Seville")
            import yaml
            p = yaml.safe_load(out.read_text())
            self.assertEqual((p["id"], p["name"], p["age"]), ("sofia", "Sofia Ruiz", 24))
            self.assertNotIn("board_dir", p)
            self.assertIn("#aigenerated", p["base_hashtags"])
            self.assertTrue(any(r["id"] == "sofia" and r["active"] is False for r in self.fake.tables["personas"]))
            self.assertTrue((ROOT / "persona" / "sofia" / "portfolio" / "background.md").exists())
            with self.assertRaises(SystemExit):
                steps.new_model("sofia", "Again", "x")
        finally:
            out.unlink(missing_ok=True)
            shutil.rmtree(ROOT / "persona" / "sofia", ignore_errors=True)


class PortfolioTest(_Base):
    def test_portfolio(self):
        from pipeline import portfolio
        import zipfile
        root = __import__("pathlib").Path(self.tmp) / "model"
        with mock.patch.object(portfolio, "out_dir", side_effect=lambda pid=None: (root / "pictures").mkdir(parents=True, exist_ok=True) or root):
            board.candidates(1); board.build(1)
            self.assertTrue((__import__("pathlib").Path(self.tmp) / "face.jpg").exists())
            shots = portfolio.SHOTS[:3]
            with mock.patch.object(portfolio, "SHOTS", shots):
                self.assertEqual(portfolio.estimate()["shots"], 3)
                self.fake.check_scores = [3, 9, 3, 9, 3, 3]  # batch rounds: shot 1 passes in round 2; shot 3 never passes
                out = portfolio.build()
                self.assertEqual((out["made"], out["total"], out["needs_review"]), (3, 3, [shots[2][0]]))
                self.assertTrue((root / "background.md").exists())
                self.assertTrue((root / "contact-sheet.jpg").exists())
                names = zipfile.ZipFile(root / "mara-portfolio.zip").namelist()
                self.assertIn("Mara/Pictures/front.jpg", names)
                for n in ("Mara/Profile/background.md", "Mara/Profile/mara.yaml", "Mara/Creation/prompts.md",
                          "Mara/Creation/creation-log.jsonl", "Mara/Character board/face.jpg", "Mara/Face options/face-1.jpg",
                          "Mara/Portfolio/portfolio.json", "Mara/README.md", "Mara/Content/calendar.json"):
                    self.assertIn(n, names)
                self.assertIn("Mara/Creation/COSTS.md", names)
                # The laptop sync copies the kit file by file from kit/sync.json; it must land the same files as the zip.
                kit = json.loads((root / "kit" / "sync.json").read_text())
                got = {f"{kit['name']}/{arc}" for src, arc in kit["files"] if __import__("pathlib").Path(src).exists()}
                for src, arc, pat in kit["folders"]:
                    got |= {f"{kit['name']}/{arc}/{f.name}" for f in __import__("pathlib").Path(src).glob(pat) if f.is_file()}
                self.assertEqual(got, set(names))
                from pipeline import costs
                s = costs.summary()
                self.assertEqual(s["by_stage"].get("other", 0) > 0, True)
                self.assertGreater(s["total_usd"], 0.5)  # 1 face + 5 board views + 6 portfolio tries + checks
                log = (__import__("pathlib").Path(self.tmp) / "creation-log.jsonl").read_text()
                self.assertIn('"step": "character board"', log)
                self.assertIn("prompt", json.loads((root / "portfolio.json").read_text())["front"])
                n = len(self.fake.calls)
                portfolio.build()  # nothing missing: no new images
                self.assertFalse(any("image" in u or "banana" in u for _, u in self.fake.calls[n:]))
                portfolio.build(only=["front"])
                with self.assertRaises(SystemExit):
                    portfolio.build(only=["nope"])


class BudgetTest(_Base):
    def test_portfolio_stops_at_budget_and_keeps_progress(self):
        from pipeline import portfolio, costs
        root = __import__("pathlib").Path(self.tmp) / "model"
        with mock.patch.object(portfolio, "out_dir", side_effect=lambda pid=None: (root / "pictures").mkdir(parents=True, exist_ok=True) or root):
            board.candidates(1); board.build(1)
            costs.reset()
            with mock.patch.dict(os.environ, {"RUN_BUDGET_USD": "0.35"}), mock.patch.object(portfolio, "SHOTS", portfolio.SHOTS[:8]):
                self.fake.check_scores = [9] * 10
                with self.assertRaises(costs.BudgetReached):
                    portfolio.build(story=False)
                self.assertLessEqual(costs.spent, 0.35)
                saved = list((root / "pictures").glob("*.jpg"))
                self.assertEqual(len(saved), 6)  # 6 batch images at $0.0505 fit in $0.35; the rest wait for the next run
                self.assertTrue((root / "mara-portfolio.zip").exists())


    def test_monthly_limit_stops_daily_run(self):
        from pipeline import costs
        costs.stage = "daily content"
        try:
            with mock.patch.dict(os.environ, {"RUN_BUDGET_USD": ""}), mock.patch.object(costs, "monthly", return_value=(0.15, 0.1)):
                self.assertIsNone(costs.cap())
                costs.image("2K")  # $0.101 logged this month
                with self.assertRaises(costs.BudgetReached):
                    gemini_image = __import__("pipeline.gemini", fromlist=["image"]).image
                    gemini_image("x", size="2K")
                self.assertAlmostEqual(costs.month_spent(), 0.101, places=3)
        finally:
            costs.stage = "other"


class CheckModelTest(unittest.TestCase):
    def test_pick(self):
        from pipeline import gemini
        names = ["models/gemini-2.5-flash", "models/gemini-3-flash-preview", "models/gemini-3.1-flash-image",
                 "models/gemini-3-flash", "models/gemini-3.1-flash-lite", "models/gemini-3-pro"]
        self.assertEqual(gemini.pick_check_model(names), "gemini-3-flash")
        self.assertEqual(gemini.pick_check_model(["models/gemini-3-flash-preview", "models/gemini-2.5-flash"]), "gemini-2.5-flash")


if __name__ == "__main__":
    unittest.main()


def test_select_encodes_plus_in_timestamps(monkeypatch):
    from pipeline import store, http
    seen = {}

    class R:
        def json(self):
            return []

    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "k")
    monkeypatch.setattr(http, "request", lambda m, url, **kw: seen.setdefault("url", url) and R())
    monkeypatch.setattr(http, "ok", lambda r: R())
    store.select("posts", "scheduled_at=gte.2026-10-30T22:23:58+00:00")
    assert "%2B00:00" in seen["url"] and "+" not in seen["url"]


def test_board_touchup_saves_next_face(tmp_path, monkeypatch):
    from pipeline import board, gemini, persona
    d = tmp_path / "candidates"; d.mkdir()
    for i in range(1, 5):
        (d / f"face-{i}.jpg").write_bytes(b"face%d" % i)
    seen = {}
    monkeypatch.setattr(persona, "board_dir", lambda: tmp_path)
    monkeypatch.setattr(gemini, "image", lambda prompt, refs=None, **kw: seen.update(prompt=prompt, refs=refs) or b"edited")
    from pipeline import archive
    monkeypatch.setattr(archive, "model_dir", lambda pid=None: tmp_path)
    path = board.touchup(3, "keep only one mole")
    assert path.name == "face-5.jpg" and path.read_bytes() == b"edited"
    assert seen["refs"] == [b"face3"] and "keep only one mole" in seen["prompt"]
    assert (d / "face-3.jpg").read_bytes() == b"face3"


class TikTokTest(_Base):
    def _setup(self, mode, audited=False):
        from pipeline import tiktok
        tiktok._cache.clear()
        self.no_pacing()
        f = self.fake.tables
        f["personas"] = [{"id": "mara", "name": "Mara", "active": True, "paused": False, "autopilot": False,
                          "tiktok_mode": mode}]
        f["persona_secrets"] = [{"persona": "mara", "tt_refresh_token": "r1", "tt_access_token": None}]
        f["app_secrets"] = [{"key": "tiktok_client_secret", "value": "s"}]
        f["settings"] += [{"key": "tiktok_client_key", "value": "ck"}, {"key": "tiktok_audited", "value": audited}]
        base = "https://fake.supabase.co/storage/v1/object/public/media/mara/"
        f["posts"] += [
            {"id": "r", "persona": "mara", "format": "reel", "status": "approved", "platforms": ["tiktok"],
             "scheduled_at": "2026-01-01T00:00:00+00:00", "caption": "lisbon light", "title": "reel",
             "hashtags": ["#aigenerated", "#lisbon"], "media_urls": [base + "r/reel.mp4", base + "r/1.jpg"],
             "tiktok_done": False, "ig_media_id": None, "sponsored": False, "tt_opts": None},
            {"id": "c", "persona": "mara", "format": "carousel", "status": "approved", "platforms": ["instagram", "tiktok"],
             "scheduled_at": "2026-01-01T00:00:00+00:00", "caption": "three ways to wear it", "title": "carousel",
             "hashtags": ["#aigenerated", "#outfitideas"], "media_urls": [base + "c/1.jpg", base + "c/2.jpg"],
             "tiktok_done": False, "ig_media_id": None, "sponsored": False,
             "tt_opts": {"privacy": "PUBLIC_TO_EVERYONE", "comment": True}}]

    def test_ai_tag_is_the_last_word(self):
        from pipeline import instagram
        cap = instagram.caption({"caption": "hi", "hashtags": ["#aigenerated", "#a", "#b", "#a"]})
        self.assertEqual(cap, "hi\n\n#a #b #aigenerated")

    def test_drafts_mode_sends_to_her_inbox(self):
        self._setup("direct", audited=False)  # not audited yet: direct falls back to drafts
        self.fake.tt_status = "SEND_TO_USER_INBOX"
        steps.publish()
        paths = [p for p, _, _ in self.fake.tt]
        self.assertIn("/v2/post/publish/inbox/video/init/", paths)
        self.assertNotIn("/v2/post/publish/video/init/", paths)
        photo = next(b for p, b, _ in self.fake.tt if p.endswith("/content/init/"))
        self.assertEqual(photo["post_mode"], "MEDIA_UPLOAD")
        self.assertTrue(photo["is_aigc"])
        self.assertTrue(photo["post_info"]["description"].endswith("#aigenerated"))
        posts = {p["id"]: p for p in self.fake.tables["posts"]}
        self.assertEqual(posts["r"]["tt_status"], "in_drafts")
        self.assertEqual(posts["r"]["status"], "published")
        self.assertFalse(posts["r"]["tiktok_done"])
        # she posts the draft from the TikTok app; the next hourly run notices
        self.fake.tt_status = "PUBLISH_COMPLETE"
        steps.publish()
        self.assertTrue(posts["r"]["tiktok_done"])
        self.assertEqual(posts["r"]["tt_post_id"], "7351")
        # the refreshed token is saved for later runs
        self.assertEqual(self.fake.tables["persona_secrets"][0]["tt_refresh_token"], "r2")

    def test_direct_mode_posts_with_ai_label_and_needs_a_privacy_choice(self):
        self._setup("direct", audited=True)
        steps.publish()
        posts = {p["id"]: p for p in self.fake.tables["posts"]}
        # carousel: on Instagram and TikTok, with TikTok's AI label and only the options chosen in the hub
        self.assertEqual(posts["c"]["status"], "published")
        self.assertTrue(posts["c"]["tiktok_done"] and posts["c"]["ig_media_id"])
        photo = next(b for p, b, _ in self.fake.tt if p.endswith("/content/init/"))
        self.assertEqual(photo["post_mode"], "DIRECT_POST")
        self.assertTrue(photo["is_aigc"])
        self.assertEqual(photo["post_info"]["privacy_level"], "PUBLIC_TO_EVERYONE")
        self.assertFalse(photo["post_info"]["disable_comment"])
        self.assertTrue(all("/tiktok-" in u for u in photo["source_info"]["photo_images"]))
        # reel: no privacy picked yet, so TikTok is not sent and the post says why
        self.assertEqual(posts["r"]["status"], "failed")
        self.assertIn("who can see it", posts["r"]["error"])
        posts["r"].update(status="approved", tt_opts={"privacy": "SELF_ONLY", "duet": True, "stitch": True})
        steps.publish()
        vid = next(b for p, b, _ in self.fake.tt if p.endswith("/v2/post/publish/video/init/"))
        self.assertTrue(vid["post_info"]["is_aigc"])
        self.assertTrue(vid["post_info"]["title"].endswith("#aigenerated"))
        self.assertTrue(vid["post_info"]["disable_comment"])   # not ticked
        self.assertFalse(vid["post_info"]["disable_duet"])     # ticked
        self.assertTrue(vid["post_info"]["disable_stitch"])    # her account has stitch off
        self.assertEqual(vid["source_info"]["source"], "FILE_UPLOAD")
        put = next(h for p, _, h in self.fake.tt if p == "/up")
        self.assertEqual(put["Content-Range"], "bytes 0-299/300")
        self.assertEqual(posts["r"]["status"], "published")
        self.assertTrue(posts["r"]["tiktok_done"])

    def test_manual_mode_leaves_tiktok_to_the_tiktok_tab(self):
        self._setup("manual")
        steps.publish()
        self.assertFalse(getattr(self.fake, "tt", []))
        posts = {p["id"]: p for p in self.fake.tables["posts"]}
        self.assertEqual(posts["r"]["status"], "approved")   # TikTok-only: waits in the TikTok tab
        self.assertEqual(posts["c"]["status"], "published")  # Instagram done; TikTok tab still lists it
        self.assertFalse(posts["c"]["tiktok_done"])



class PacingTest(_Base):
    """No bursts: overdue posts move to fresh slots, one post per run, hours apart, weekdays kept."""
    def _post(self, pid, when, caption="three ways to wear it", fmt="photo", status="approved"):
        base = "https://fake.supabase.co/storage/v1/object/public/media/mara/"
        row = {"id": pid, "persona": "mara", "format": fmt, "status": status, "platforms": ["instagram"],
               "scheduled_at": when.isoformat(), "caption": caption, "title": pid, "hashtags": ["#aigenerated"],
               "media_urls": [base + pid + "/1.jpg"] + ([base + pid + "/reel.mp4"] if fmt == "reel" else []),
               "tiktok_done": False, "ig_media_id": None, "sponsored": False, "tt_opts": None}
        self.fake.tables["posts"].append(row)
        return row

    def test_caption_days(self):
        from pipeline import schedule
        self.assertEqual(schedule.caption_days("sunday flea market mode"), {6})
        self.assertEqual(schedule.caption_days("weekend in seville... a slow saturday"), {5})
        self.assertEqual(schedule.caption_days("weekend in porto with one carry-on"), {5, 6})
        self.assertIsNone(schedule.caption_days("packing for a weekend trip in one tote"))

    def test_overdue_backlog_is_spread_out_not_posted_at_once(self):
        from pipeline import schedule
        from zoneinfo import ZoneInfo
        tz = ZoneInfo("America/Los_Angeles")
        t = steps.now()
        rows = [self._post(f"p{i}", t - dt.timedelta(days=20 - i)) for i in range(6)]
        rows[2]["caption"] = "sunday: slow breakfast and a walk"
        self.assertEqual(steps.publish(), [])  # nothing goes out late
        self.assertEqual(self.fake.ig, [])
        times = sorted(schedule.parse(r["scheduled_at"]) for r in rows)
        self.assertTrue(all(x > t for x in times))
        self.assertTrue(all(b - a >= dt.timedelta(hours=schedule.MIN_GAP_HOURS) for a, b in zip(times, times[1:])))
        self.assertEqual(schedule.parse(rows[2]["scheduled_at"]).astimezone(tz).weekday(), 6)
        self.assertTrue(all(r["status"] == "approved" and "Moved to" in r["error"] for r in rows))

    def test_one_post_per_run_and_hours_apart(self):
        from pipeline import schedule
        t = steps.now()
        a = self._post("a", t - dt.timedelta(minutes=50))
        b = self._post("b", t - dt.timedelta(minutes=10))
        self.assertEqual(len(steps.publish()), 1)
        self.assertEqual(a["status"], "published")
        self.assertEqual(b["status"], "approved")
        self.assertGreaterEqual(schedule.parse(b["scheduled_at"]) - t, dt.timedelta(hours=schedule.MIN_GAP_HOURS))
        # even if someone sets it back to now, the gap rule holds it
        b["scheduled_at"] = t.isoformat()
        self.assertEqual(steps.publish(), [])
        self.assertEqual(b["status"], "approved")

    def test_respread_lays_posts_on_safe_slots_from_the_start_date(self):
        from pipeline import schedule
        from zoneinfo import ZoneInfo
        tz = ZoneInfo("America/Los_Angeles")
        t = steps.now()
        rows = [self._post(f"q{i}", t - dt.timedelta(days=10 - i), status="qa_failed") for i in range(8)]
        rows[1].update(format="reel", caption="saturday golden hour at a miradouro")
        rows[3].update(caption="monday cafe uniform")
        done = self._post("done", t - dt.timedelta(days=30), status="published")
        start = (t + dt.timedelta(days=9)).astimezone(tz).date()
        out = steps.respread(start.isoformat())
        self.assertEqual(len(out), 8)
        times = [schedule.parse(r["scheduled_at"]) for r in rows]
        self.assertTrue(all(x.astimezone(tz).date() >= start for x in times))
        self.assertEqual(len(set(times)), 8)
        reel = schedule.parse(rows[1]["scheduled_at"]).astimezone(tz)
        self.assertEqual((reel.weekday(), reel.hour), (5, 17))
        self.assertEqual(schedule.parse(rows[3]["scheduled_at"]).astimezone(tz).weekday(), 0)
        self.assertEqual(done["scheduled_at"], (t - dt.timedelta(days=30)).isoformat())  # history untouched

class CutoutTest(_Base):
    def test_cutouts_skip_done_and_order_angles_first(self):
        from pipeline import portfolio, cutout
        import pathlib
        root = pathlib.Path(self.tmp) / "model"
        (root / "pictures").mkdir(parents=True)
        for sid in ("front", "laugh", "back"):
            (root / "pictures" / f"{sid}.jpg").write_bytes(b"x")
        calls = []
        def fake_run(cmd, **kw):
            calls.append(pathlib.Path(cmd[-2]).stem)
            pathlib.Path(cmd[-1]).write_bytes(b"png")
            return mock.Mock(returncode=0, stderr="")
        with mock.patch.object(portfolio, "out_dir", return_value=root), \
             mock.patch.object(cutout.subprocess, "run", side_effect=fake_run):
            out = cutout.build()
            self.assertEqual(out["made"], 3)
            self.assertEqual(calls[-1], "laugh")  # expressions after the angle shots
            self.assertEqual(cutout.build()["made"], 0)  # already done: nothing redone
            self.assertEqual(cutout.build(only={"front"}, redo=True)["made"], 1)
