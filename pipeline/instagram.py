"""Instagram posting through Meta's official content publishing API.
Every post is sent with is_ai_generated=true so Instagram shows its AI label."""
import time
from . import http, store
from .config import get, GRAPH_VERSION

# Default is "Instagram API with Instagram Login" (no Facebook Page needed).
# Set GRAPH_HOST=graph.facebook.com if you connect through a Facebook Page instead.
GRAPH_HOST = get("GRAPH_HOST", "graph.instagram.com")
_token = None


def _g():
    return f"https://{GRAPH_HOST}/{GRAPH_VERSION}"


def _tok():
    """Tokens last 60 days. A refreshed one is kept in Supabase settings, so the
    GitHub secret only has to be set once."""
    global _token
    if not _token:
        try:
            _token = store.setting("ig_token") or None
        except Exception:
            _token = None
        _token = _token or get("IG_ACCESS_TOKEN", required=True)
    return _token


def refresh_token():
    """Swap the token for a fresh 60-day one (Instagram Login tokens only)."""
    global _token
    if GRAPH_HOST != "graph.instagram.com":
        return "skipped (Facebook Login tokens are refreshed differently)"
    r = http.ok(http.request("GET", f"https://{GRAPH_HOST}/refresh_access_token",
                             params={"grant_type": "ig_refresh_token", "access_token": _tok()})).json()
    _token = r["access_token"]
    store.upsert("settings", [{"key": "ig_token", "value": _token}])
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


def caption(post):
    tags = " ".join(post.get("hashtags") or [])
    return f"{post['caption']}\n\n{tags}".strip()


def publish(post):
    ig = get("IG_USER_ID", required=True)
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
