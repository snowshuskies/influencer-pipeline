"""TikTok posting through TikTok's official Content Posting API. No bots, no logins, no watermarks.

Two ways, chosen per model in the hub (Models > her page > TikTok):
  drafts  the post lands in her TikTok inbox; you open TikTok, check it, switch on
          "AI-generated content" and post. Works before TikTok audits the app.
  direct  the post goes straight to her profile with TikTok's AI-generated label switched on.
          Needs the app to pass TikTok's audit first (before that TikTok only allows private posts).
Every direct post is sent with is_aigc=true, so TikTok shows its small "AI-generated" tag.
"""
import datetime as dt
import io
import time
from . import http, persona, store
from .instagram import caption

API = "https://open.tiktokapis.com/v2"
CHUNK = 10_000_000  # TikTok takes 5-64 MB parts; a video up to 64 MB goes as one part
ONE_PART = 64_000_000
DONE, FAILED, INBOX = "PUBLISH_COMPLETE", "FAILED", "SEND_TO_USER_INBOX"
_cache = {}


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _row():
    rows = store.select("persona_secrets", f"persona=eq.{persona.current()}")
    return rows[0] if rows else {}


def _app():
    key = store.setting("tiktok_client_key")
    rows = store.select("app_secrets", "key=eq.tiktok_client_secret")
    if not key or not rows:
        raise SystemExit("The TikTok app keys are not saved yet. Hub > Run > TikTok app.")
    return key, rows[0]["value"]


def mode():
    """'manual', 'drafts' or 'direct' for the current model. Direct falls back to drafts until
    the app has passed TikTok's audit, so nothing ever posts as private by surprise."""
    row = store.model_row(persona.current()) or {}
    m = row.get("tiktok_mode") or "manual"
    if m == "manual":
        return m
    if m == "direct" and not store.setting("tiktok_audited", False):
        return "drafts"
    return m


def connected():
    try:
        return bool(_row().get("tt_refresh_token"))
    except Exception:  # database not upgraded yet
        return False


def _exp(seconds):
    return (_now() + dt.timedelta(seconds=int(seconds or 0))).isoformat()


def refresh():
    """Get a new 24-hour access token (and a fresh 365-day refresh token). Saved for next time."""
    row = _row()
    if not row.get("tt_refresh_token"):
        raise SystemExit(f"TikTok is not connected for {persona.current()}. Hub > Models > her page > Connect TikTok.")
    key, secret = _app()
    r = http.ok(http.request("POST", f"{API}/oauth/token/", data={
        "client_key": key, "client_secret": secret, "grant_type": "refresh_token",
        "refresh_token": row["tt_refresh_token"]},
        headers={"Content-Type": "application/x-www-form-urlencoded"})).json()
    if "access_token" not in r:
        raise RuntimeError(f"TikTok sign-in refresh failed: {r.get('error_description') or r.get('error') or r}")
    store.update("persona_secrets", {"persona": persona.current()}, {
        "tt_access_token": r["access_token"], "tt_access_expires": _exp(r.get("expires_in")),
        "tt_refresh_token": r.get("refresh_token") or row["tt_refresh_token"],
        "tt_refresh_expires": _exp(r["refresh_expires_in"]) if r.get("refresh_expires_in") else row.get("tt_refresh_expires"),
        "tt_scope": r.get("scope") or row.get("tt_scope")})
    _cache[persona.current()] = r["access_token"]
    return r["access_token"]


def _token():
    pid = persona.current()
    if pid in _cache:
        return _cache[pid]
    row = _row()
    exp = row.get("tt_access_expires")
    if row.get("tt_access_token") and exp and dt.datetime.fromisoformat(exp) > _now() + dt.timedelta(minutes=10):
        _cache[pid] = row["tt_access_token"]
        return _cache[pid]
    return refresh()


def _call(path, body=None):
    r = http.request("POST", f"{API}/{path}", json=body or {},
                     headers={"Authorization": f"Bearer {_token()}", "Content-Type": "application/json; charset=UTF-8"})
    try:
        j = r.json()
    except ValueError:
        j = {}
    err = (j.get("error") or {})
    if r.status_code >= 400 or (err.get("code") not in (None, "", "ok")):
        raise RuntimeError(f"TikTok {path}: {err.get('code') or r.status_code} {err.get('message') or r.text[:300]}")
    return j.get("data") or {}


def creator_info(save=True):
    """Her TikTok name, privacy choices and limits. TikTok asks apps to check this before every post."""
    d = _call("post/publish/creator_info/query/")
    info = {"nickname": d.get("creator_nickname"), "username": d.get("creator_username"),
            "avatar": d.get("creator_avatar_url"), "privacy_options": d.get("privacy_level_options") or [],
            "comment_disabled": bool(d.get("comment_disabled")), "duet_disabled": bool(d.get("duet_disabled")),
            "stitch_disabled": bool(d.get("stitch_disabled")),
            "max_video_sec": d.get("max_video_post_duration_sec"), "checked_at": _now().isoformat()}
    if save:
        try:
            store.update("personas", {"id": persona.current()}, {"tiktok_info": info})
        except Exception:
            pass
    return info


def _video_url(post):
    v = post.get("video") or {}
    if v.get("chosen"):
        return v["chosen"]
    return next(u for u in post["media_urls"] if u.lower().split("?")[0].endswith(".mp4"))


def _upload(upload_url, data):
    size = len(data)
    if size <= ONE_PART:
        parts = [(0, size)]
    else:
        n = size // CHUNK
        parts = [(i * CHUNK, (i + 1) * CHUNK if i < n - 1 else size) for i in range(n)]
    for a, b in parts:
        r = http.request("PUT", upload_url, data=data[a:b], headers={
            "Content-Type": "video/mp4", "Content-Length": str(b - a), "Content-Range": f"bytes {a}-{b - 1}/{size}"})
        if r.status_code not in (200, 201, 206):
            raise RuntimeError(f"TikTok video upload failed at bytes {a}-{b - 1}: {r.status_code} {r.text[:200]}")


def _plan(size):
    if size <= ONE_PART:
        return {"video_size": size, "chunk_size": size, "total_chunk_count": 1}
    return {"video_size": size, "chunk_size": CHUNK, "total_chunk_count": size // CHUNK}


def _photos(post):
    """TikTok photo posts take JPEGs up to 1080p from a verified link: make TikTok-sized copies."""
    from PIL import Image
    out = []
    stills = [u for u in post["media_urls"] if not u.lower().split("?")[0].endswith(".mp4")]
    for i, u in enumerate(stills[:35]):
        img = Image.open(io.BytesIO(http.ok(http.request("GET", u)).content)).convert("RGB")
        img.thumbnail((1080, 1920))
        b = io.BytesIO(); img.save(b, "JPEG", quality=92)
        out.append(store.upload(f"{post['persona']}/{post['id']}/tiktok-{i + 1}.jpg", b.getvalue(), "image/jpeg"))
    return out


def _privacy(post, info):
    opts = post.get("tt_opts") or {}
    p = opts.get("privacy")
    if not p:
        raise RuntimeError("Pick who can see it on TikTok (Review tab) before it can post.")
    if p not in info["privacy_options"]:
        raise RuntimeError(f"TikTok no longer offers '{p}' for her account. Pick again in the Review tab.")
    return p, opts


def publish(post, how=None):
    """Send one post to TikTok. Returns (publish_id, tt_status, tt_post_id)."""
    how = how or mode()
    info = creator_info()
    text = caption(post)
    direct = how == "direct"
    if direct:
        privacy, o = _privacy(post, info)
        brand = {"brand_content_toggle": bool(o.get("branded") or post.get("sponsored")),
                 "brand_organic_toggle": bool(o.get("your_brand"))}
    if post["format"] == "reel":
        data = http.ok(http.request("GET", _video_url(post))).content
        src = {"source": "FILE_UPLOAD", **_plan(len(data))}
        if direct:
            d = _call("post/publish/video/init/", {"source_info": src, "post_info": {
                "title": text[:2200], "privacy_level": privacy, "is_aigc": True,
                "disable_comment": not o.get("comment") or info["comment_disabled"],
                "disable_duet": not o.get("duet") or info["duet_disabled"],
                "disable_stitch": not o.get("stitch") or info["stitch_disabled"], **brand}})
        else:
            d = _call("post/publish/inbox/video/init/", {"source_info": src})
        _upload(d["upload_url"], data)
    else:
        urls = _photos(post)
        first = (post.get("title") or post["caption"].split("\n")[0])[:90]
        body = {"media_type": "PHOTO", "post_mode": "DIRECT_POST" if direct else "MEDIA_UPLOAD", "is_aigc": True,
                "source_info": {"source": "PULL_FROM_URL", "photo_images": urls, "photo_cover_index": 0},
                "post_info": {"title": first, "description": text[:4000]}}
        if direct:
            body["post_info"].update({"privacy_level": privacy, "auto_add_music": True,
                                      "disable_comment": not o.get("comment") or info["comment_disabled"], **brand})
        d = _call("post/publish/content/init/", body)
    pid = d["publish_id"]
    st, post_id = wait(pid)
    return pid, st, post_id


def status(publish_id):
    d = _call("post/publish/status/fetch/", {"publish_id": publish_id})
    ids = d.get("publicaly_available_post_id") or d.get("publicly_available_post_id") or []
    return d.get("status"), d.get("fail_reason"), (str(ids[0]) if ids else None)


def wait(publish_id, timeout=120):
    """Our short name for where it is: posted, in_drafts or sending (TikTok still working)."""
    waited = 0
    while True:
        st, why, post_id = status(publish_id)
        if st == DONE:
            return "posted", post_id
        if st == INBOX:
            return "in_drafts", None
        if st == FAILED:
            raise RuntimeError(f"TikTok could not post it: {why}")
        if waited >= timeout:
            return "sending", None
        time.sleep(10); waited += 10


def check(post):
    """Later runs: did TikTok finish, or did you post the draft from her inbox?"""
    st, why, post_id = status(post["tt_publish_id"])
    if st == DONE:
        return {"tt_status": "posted", "tt_post_id": post_id, "tiktok_done": True}
    if st == FAILED:
        return {"tt_status": "failed", "error": f"TikTok: {why}"}
    if st == INBOX and post.get("tt_status") != "in_drafts":
        return {"tt_status": "in_drafts"}
    return {}
