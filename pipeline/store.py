"""Supabase: the post queue, settings and public media storage (REST, service key)."""
from . import http
from .config import get


def _base():
    return get("SUPABASE_URL", required=True).rstrip("/")


def _h(extra=None):
    key = get("SUPABASE_SERVICE_KEY", required=True)
    h = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    h.update(extra or {})
    return h


def _q(query):
    # A raw "+" in a URL means a space, which breaks timestamps like 2026-12-01T09:00:00+00:00.
    return query.replace("+", "%2B")


def select(table, query=""):
    return http.ok(http.request("GET", f"{_base()}/rest/v1/{table}?{_q(query)}", headers=_h())).json()


def insert(table, rows):
    return http.ok(http.request("POST", f"{_base()}/rest/v1/{table}", headers=_h({"Prefer": "return=representation"}),
                                json=rows)).json()


def update(table, match, fields):
    q = _q("&".join(f"{k}=eq.{v}" for k, v in match.items()))
    return http.ok(http.request("PATCH", f"{_base()}/rest/v1/{table}?{q}",
                                headers=_h({"Prefer": "return=representation"}), json=fields)).json()


def delete(table, match):
    """Delete matching rows. Values must already be URL-safe (quote them if they hold / : ? & etc.)."""
    q = _q("&".join(f"{k}=eq.{v}" for k, v in match.items()))
    http.ok(http.request("DELETE", f"{_base()}/rest/v1/{table}?{q}", headers=_h({"Prefer": "return=minimal"})))


def upsert(table, rows):
    return http.ok(http.request("POST", f"{_base()}/rest/v1/{table}", json=rows,
                                headers=_h({"Prefer": "resolution=merge-duplicates,return=representation"}))).json()


def setting(key, default=None):
    rows = select("settings", f"key=eq.{key}")
    return rows[0]["value"] if rows else default


def model_row(pid):
    """The model's row in the personas table, or None if there is none (or no table yet)."""
    try:
        rows = select("personas", f"id=eq.{pid}")
    except Exception:
        return None
    return rows[0] if rows else None


def active_models():
    """Ids of models switched on in the hub, or None if the personas table isn't there yet."""
    try:
        return [r["id"] for r in select("personas", "select=id&active=is.true&order=id")]
    except Exception:
        return None


def upload(path, data, content_type):
    """Upload to the public 'media' bucket and return its public URL."""
    http.ok(http.request("POST", f"{_base()}/storage/v1/object/media/{path}", data=data,
                         headers=_h({"Content-Type": content_type, "x-upsert": "true"})))
    return f"{_base()}/storage/v1/object/public/media/{path}"
