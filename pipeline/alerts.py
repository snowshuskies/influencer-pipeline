"""Phone alerts for the team (free web push, no outside service).

Runs at the end of the hourly posting job. Each phone or computer that turned alerts on in the
hub is a row in push_devices. One alert per device at most per run, only 8 AM to 10 PM in that
device's time zone, and each thing is alerted once (push_sent remembers what each device got).

Web push is done here with `cryptography` only (RFC 8291 encryption + RFC 8292 VAPID), so there
is no extra service or library to set up. The VAPID key pair is made on the first run and kept in
app_secrets, which only the pipeline's secret key can read; the hub fetches the public half.
"""
import base64, datetime as dt, json, os, struct, time
from urllib.parse import urlparse, quote
from zoneinfo import ZoneInfo
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from . import http, store

SUBJECT = "https://snowshuskies.github.io/influencer-pipeline/"
DAY_START, DAY_END = 8, 22   # local hours when alerts may go out
DUE_HOURS = 3                # "due soon" = an unapproved post scheduled within this many hours


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _pub_bytes(key):
    return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _hkdf(salt, ikm, info, n):
    return HKDF(algorithm=hashes.SHA256(), length=n, salt=salt, info=info).derive(ikm)


# ---------- keys ----------
def ensure_keys():
    """The VAPID key pair: made once, kept in app_secrets. Returns the private key."""
    rows = {r["key"]: r["value"] for r in store.select("app_secrets", "select=key,value&key=in.(vapid_public,vapid_private)")}
    if rows.get("vapid_private"):
        return ec.derive_private_key(int.from_bytes(unb64u(rows["vapid_private"]), "big"), ec.SECP256R1())
    key = ec.generate_private_key(ec.SECP256R1())
    priv = key.private_numbers().private_value.to_bytes(32, "big")
    store.upsert("app_secrets", [{"key": "vapid_private", "value": b64u(priv)},
                                 {"key": "vapid_public", "value": b64u(_pub_bytes(key))}])
    return key


# ---------- web push ----------
def encrypt(payload, p256dh, auth, salt=None, server_key=None):
    """RFC 8291 aes128gcm body for one subscription."""
    ua_pub = unb64u(p256dh)
    server_key = server_key or ec.generate_private_key(ec.SECP256R1())
    as_pub = _pub_bytes(server_key)
    secret = server_key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub))
    ikm = _hkdf(unb64u(auth), secret, b"WebPush: info\x00" + ua_pub + as_pub, 32)
    salt = salt or os.urandom(16)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    body = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    return salt + struct.pack("!IB", 4096, len(as_pub)) + as_pub + body


def vapid_header(endpoint, key):
    u = urlparse(endpoint)
    head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    claims = b64u(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": SUBJECT},
                             separators=(",", ":")).encode())
    r, s = decode_dss_signature(key.sign(f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256())))
    sig = b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"vapid t={head}.{claims}.{sig}, k={b64u(_pub_bytes(key))}"


def send(device, message, key):
    body = encrypt(json.dumps(message).encode(), device["p256dh"], device["auth"])
    return http.request("POST", device["endpoint"], retries=2, timeout=30, data=body, headers={
        "Authorization": vapid_header(device["endpoint"], key), "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream", "TTL": "43200", "Urgency": "normal"})


# ---------- what needs a human ----------
def collect(now):
    """Everything waiting on a person right now: [{key, kind, persona}], plus counts."""
    items = []
    review = store.select("posts", "select=id,persona,scheduled_at&status=in.(ready,qa_failed)&order=scheduled_at")
    soon = now + dt.timedelta(hours=DUE_HOURS)
    for p in review:
        items.append({"key": f"review:{p['id']}", "kind": "review", "persona": p["persona"]})
        at = dt.datetime.fromisoformat(p["scheduled_at"].replace("Z", "+00:00"))
        if now <= at <= soon:
            items.append({"key": f"due:{p['id']}", "kind": "due", "persona": p["persona"]})
    since = (now - dt.timedelta(days=2)).isoformat()
    for p in store.select("posts", f"select=id,persona&status=eq.failed&updated_at=gte.{since}"):
        items.append({"key": f"failed:{p['id']}", "kind": "failed", "persona": p["persona"]})
    tiktok = store.select("posts", "select=id,persona&status=in.(approved,published)&tiktok_done=is.false&platforms=cs.{tiktok}")
    return items, len(review), tiktok


def message(new, review_total, names):
    kinds = {k: [i for i in new if i["kind"] == k] for k in ("review", "due", "failed", "tiktok")}
    parts = []
    if kinds["failed"]:
        n = len(kinds["failed"]); parts.append(f"{n} post{'s' if n > 1 else ''} failed to go out")
    if kinds["due"]:
        n = len(kinds["due"]); parts.append(f"{n} post{'s' if n > 1 else ''} due within {DUE_HOURS} hours still need{'s' if n == 1 else ''} a yes or no")
    if kinds["review"] or (kinds["due"] and review_total):
        parts.append(f"{review_total} post{'s' if review_total != 1 else ''} to review")
    if kinds["tiktok"]:
        n = kinds["tiktok"][0]["count"]; parts.append(f"{n} to put on TikTok")
    who = ", ".join(sorted({names.get(i["persona"], i["persona"]) for i in new if i.get("persona")}))
    title = ("Posting failed" if kinds["failed"] else "Post due soon" if kinds["due"] else
             "Posts to review" if kinds["review"] else "TikTok to post")
    body = "; ".join(parts) + "." + (f" ({who})" if who else "")
    tab = "tiktok" if not (kinds["failed"] or kinds["due"] or kinds["review"]) else "review"
    return {"title": title, "body": body[0].upper() + body[1:], "url": f"./?tab={tab}",
            "tag": "hub-needs-you", "badge": review_total}


def run(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    key = ensure_keys()  # first run makes the keys, so the hub can offer alerts
    devices = store.select("push_devices", "select=*")
    if not devices:
        return {"devices": 0}
    team = {r["email"].lower() for r in store.select("approvers", "select=email")}
    names = {r["id"]: r["name"] for r in (store.select("personas", "select=id,name") or [])}
    items, review_total, tiktok = collect(now)
    sent_rows = store.select("push_sent", f"select=endpoint,key&sent_at=gte.{(now - dt.timedelta(days=30)).isoformat()}")
    sent = {}
    for r in sent_rows:
        sent.setdefault(r["endpoint"], set()).add(r["key"])
    out = {"devices": len(devices), "sent": 0, "quiet": 0, "removed": 0, "nothing": 0}
    for d in devices:
        if d["email"].lower() not in team:  # removed from the team: no more alerts
            store.delete("push_devices", {"endpoint": quote(d["endpoint"], safe="")}); out["removed"] += 1
            continue
        try:
            local = now.astimezone(ZoneInfo(d.get("tz") or "UTC"))
        except Exception:
            local = now
        if not DAY_START <= local.hour < DAY_END:
            out["quiet"] += 1
            continue
        mine = list(items)
        if tiktok and local.hour >= 9:
            mine.append({"key": f"tiktok:{local.date()}", "kind": "tiktok", "persona": None, "count": len(tiktok)})
        new = [i for i in mine if i["key"] not in sent.get(d["endpoint"], set())]
        if not new:
            out["nothing"] += 1
            continue
        r = send(d, message(new, review_total, names), key)
        if r.status_code in (404, 410):  # the device turned alerts off or the app was removed
            store.delete("push_devices", {"endpoint": quote(d["endpoint"], safe="")}); out["removed"] += 1
            continue
        if r.status_code >= 400:
            print("push failed:", r.status_code, (r.text or "")[:200])
            continue
        store.upsert("push_sent", [{"endpoint": d["endpoint"], "key": i["key"], "sent_at": now.isoformat()} for i in new])
        store.update("push_devices", {"endpoint": quote(d["endpoint"], safe="")}, {"last_sent": now.isoformat()})
        out["sent"] += 1
    return out
