"""Instagram posting through Meta's official content publishing API.
Every post is sent with is_ai_generated=true so Instagram shows its AI label."""
import time
from . import http, store
from .config import get, GRAPH_VERSION, PERSONA
from . import persona

# Default is "Instagram API with Instagram Login" (no Facebook Page needed).
# Set GRAPH_HOST=graph.facebook.com if you connect through a Facebook Page instead.
GRAPH_HOST = get("GRAPH_HOST", "graph.instagram.com")
_tokens = {}


def _g():
    return f"https://{GRAPH_HOST}/{GRAPH_VERSION}"


def _login():
    """This model's saved Instagram login from the hub, if any."""
    try:
        rows = store.select("persona_secrets", f"persona=eq.{persona.current()}")
    except Exception:
        return {}
    return rows[0] if rows else {}


def _tok():
    """Tokens last 60 days. A login saved in the hub wins; for the first model the
    refreshed token kept in settings and then the GitHub secret are the fallback."""
    pid = persona.current()
    if pid not in _tokens:
        tok = _login().get("ig_token")
        if not tok and pid == PERSONA:
            try:
                tok = store.setting("ig_token") or None
            except Exception:
                tok = None
            tok = tok or get("IG_ACCESS_TOKEN")
        if not tok:
            raise SystemExit(f"No Instagram login for {pid}. Connect it in the hub (Models > Connect Instagram).")
        _tokens[pid] = tok
    return _tokens[pid]


def user_id():
    uid = _login().get("ig_user_id")
    if not uid and persona.current() == PERSONA:
        uid = get("IG_USER_ID")
    if not uid:
        raise SystemExit(f"No Instagram user ID for {persona.current()}. Connect it in the hub.")
    return uid


def refresh_token():
    """Swap the token for a fresh 60-day one (Instagram Login tokens only)."""
    if GRAPH_HOST != "graph.instagram.com":
        return "skipped (Facebook Login tokens are refreshed differently)"
    r = http.ok(http.request("GET", f"https://{GRAPH_HOST}/refresh_access_token",
                             params={"grant_type": "ig_refresh_token", "access_token": _tok()})).json()
    pid = persona.current()
    _tokens[pid] = r["access_token"]
    if _login():
        store.update("persona_secrets", {"persona": pid}, {"ig_token": r["access_token"]})
    else:
        store.upsert("settings", [{"key": "ig_token", "value": r["access_token"]}])
    return "refreshed"


def _post(path, **params):
    params["access_token"] = _tok()
    return http.ok(http.request("POST", f"{_g()}/{path}", data=params)).json()


def _get(path, **params):
    params["access_token"] = _tok()
    return http.ok(http.request("GET", f"{_g()}/{path}", params=params)).json()


def _wait(cid, timeout=600):
    waited = 0
    while True:
        st = _get(cid, fields="status_code").get("status_code")
        if st in (None, "FINISHED", "PUBLISHED"):
            return
        if st == "ERROR" or waited > timeout:
            raise RuntimeError(f"Instagram could not process media {cid}: {st}")
        time.sleep(5); waited += 5


DISCLOSURE = ("#aigenerated", "#ai", "#aimodel", "#aiinfluencer", "#aiart")


def caption(post):
    """Caption, then hashtags, with the AI tag always the very last word: the platform's own AI
    label does the real disclosure; the tag stays in the fine print, after "more"."""
    tags = list(dict.fromkeys(post.get("hashtags") or []))
    ai = [t for t in tags if t.lower() in DISCLOSURE] or ["#aigenerated"]
    tags = [t for t in tags if t.lower() not in DISCLOSURE] + ai[:1]
    return f"{post['caption'].strip()}\n\n{' '.join(tags)}".strip()


def publish(post):
    ig = user_id()
    urls = post["media_urls"]
    cap = caption(post)
    if post["format"] == "reel":
        cid = _post(f"{ig}/media", media_type="REELS", video_url=urls[0], caption=cap,
                    share_to_feed="true", is_ai_generated="true")["id"]
    elif post["format"] == "carousel" and len(urls) > 1:
        kids = [_post(f"{ig}/media", image_url=u, is_carousel_item="true")["id"] for u in urls[:10]]
        for k in kids:
            _wait(k)
        cid = _post(f"{ig}/media", media_type="CAROUSEL", children=",".join(kids), caption=cap,
                    is_ai_generated="true")["id"]
    else:
        cid = _post(f"{ig}/media", image_url=urls[0], caption=cap, is_ai_generated="true")["id"]
    _wait(cid)
    media_id = _post(f"{ig}/media_publish", creation_id=cid)["id"]
    link = _get(media_id, fields="permalink").get("permalink")
    return media_id, link


def insights(media_id, fmt):
    metrics = "reach,likes,comments,saved,shares" + (",views" if fmt == "reel" else "")
    try:
        data = _get(f"{media_id}/insights", metric=metrics).get("data", [])
        vals = {d["name"]: d["values"][0]["value"] for d in data}
    except RuntimeError:  # older posts or missing permission: fall back to public counts
        d = _get(media_id, fields="like_count,comments_count")
        vals = {"likes": d.get("like_count"), "comments": d.get("comments_count")}
    return {"reach": vals.get("reach"), "likes": vals.get("likes"), "comments": vals.get("comments"),
            "saves": vals.get("saved"), "shares": vals.get("shares"), "views": vals.get("views")}


def followers():
    """Her follower count right now (free, one read-only call)."""
    return _get(user_id(), fields="followers_count").get("followers_count")
