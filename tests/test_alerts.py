"""Phone alerts: web push encryption, VAPID signature, and who gets what, with Supabase faked."""
import base64, datetime as dt, json, os, unittest
from unittest import mock
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

os.environ.update({"SUPABASE_URL": "https://fake.supabase.co", "SUPABASE_SERVICE_KEY": "x"})
from pipeline import alerts  # noqa: E402

UTC = dt.timezone.utc


def browser():
    """A fake browser subscription: its key pair and auth secret."""
    k = ec.generate_private_key(ec.SECP256R1())
    pub = k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return k, alerts.b64u(pub), alerts.b64u(os.urandom(16))


def decrypt(body, ua_key, ua_pub_b64, auth_b64):
    """What the browser does (RFC 8291), written independently of alerts.encrypt."""
    salt, rs, idlen = body[:16], int.from_bytes(body[16:20], "big"), body[20]
    as_pub, ct = body[21:21 + idlen], body[21 + idlen:]
    assert rs == 4096
    secret = ua_key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub))
    ua_pub = alerts.unb64u(ua_pub_b64)
    ikm = alerts._hkdf(alerts.unb64u(auth_b64), secret, b"WebPush: info\x00" + ua_pub + as_pub, 32)
    cek = alerts._hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = alerts._hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    pt = AESGCM(cek).decrypt(nonce, ct, None)
    assert pt.endswith(b"\x02")
    return pt[:-1]


class Store:
    def __init__(self, now):
        self.t = {"app_secrets": [], "push_devices": [], "push_sent": [], "approvers": [{"email": "doc@x.com"}, {"email": "sam@x.com"}],
                  "personas": [{"id": "mara", "name": "Mara"}],
                  "posts": [
                      {"id": "p1", "persona": "mara", "status": "ready", "scheduled_at": (now + dt.timedelta(hours=2)).isoformat()},
                      {"id": "p2", "persona": "mara", "status": "ready", "scheduled_at": (now + dt.timedelta(hours=30)).isoformat()},
                      {"id": "p3", "persona": "mara", "status": "failed", "scheduled_at": now.isoformat()}]}
        self.deleted = []

    def select(self, table, q=""):
        if table == "posts":
            if "status=in.(ready,qa_failed)" in q: return [p for p in self.t["posts"] if p["status"] == "ready"]
            if "status=eq.failed" in q: return [p for p in self.t["posts"] if p["status"] == "failed"]
            return []
        return list(self.t[table])

    def upsert(self, table, rows):
        for r in rows:
            k = "key" if table == "app_secrets" else None
            if k: self.t[table] = [x for x in self.t[table] if x[k] != r[k]]
            self.t[table].append(dict(r))
        return rows

    def update(self, table, match, fields): return []
    def delete(self, table, match): self.deleted.append((table, match))


class Resp:
    def __init__(self, code): self.status_code, self.text = code, ""


class AlertTests(unittest.TestCase):
    def test_encrypt_round_trip(self):
        k, pub, auth = browser()
        msg = json.dumps({"title": "Posts to review", "body": "2 posts"}).encode()
        self.assertEqual(decrypt(alerts.encrypt(msg, pub, auth), k, pub, auth), msg)

    def test_vapid_signature_verifies(self):
        key = ec.generate_private_key(ec.SECP256R1())
        h = alerts.vapid_header("https://web.push.apple.com/abc", key)
        t = h.split("t=")[1].split(",")[0]
        head, claims, sig = t.split(".")
        self.assertEqual(json.loads(alerts.unb64u(claims))["aud"], "https://web.push.apple.com")
        raw = alerts.unb64u(sig)
        der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
        key.public_key().verify(der, f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256()))  # raises if wrong
        self.assertIn("k=" + alerts.b64u(key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)), h)

    def test_keys_made_once(self):
        now = dt.datetime(2026, 12, 1, 15, tzinfo=UTC)
        st = Store(now)
        with mock.patch.object(alerts, "store", st):
            k1 = alerts.ensure_keys(); k2 = alerts.ensure_keys()
        self.assertEqual(k1.private_numbers().private_value, k2.private_numbers().private_value)
        self.assertEqual({r["key"] for r in st.t["app_secrets"]}, {"vapid_public", "vapid_private"})

    def test_run_sends_once_respects_quiet_hours_and_team(self):
        now = dt.datetime(2026, 12, 1, 15, tzinfo=UTC)  # 10 AM New York, 4 AM Sydney
        st = Store(now)
        k, pub, auth = browser()
        st.t["push_devices"] = [
            {"endpoint": "https://push/ny", "p256dh": pub, "auth": auth, "email": "sam@x.com", "tz": "America/New_York"},
            {"endpoint": "https://push/syd", "p256dh": pub, "auth": auth, "email": "doc@x.com", "tz": "Australia/Sydney"},
            {"endpoint": "https://push/gone", "p256dh": pub, "auth": auth, "email": "old@x.com", "tz": "UTC"}]
        got = []
        def fake_request(method, url, **kw):
            got.append((url, json.loads(decrypt(kw["data"], k, pub, auth))))
            return Resp(201)
        with mock.patch.object(alerts, "store", st), mock.patch.object(alerts.http, "request", fake_request):
            out = alerts.run(now)
            self.assertEqual(out["sent"], 1); self.assertEqual(out["quiet"], 1); self.assertEqual(out["removed"], 1)
            url, m = got[0]
            self.assertEqual(url, "https://push/ny")
            self.assertEqual(m["title"], "Posting failed")
            self.assertIn("2 posts to review", m["body"]); self.assertIn("due within 3 hours", m["body"]); self.assertIn("Mara", m["body"])
            self.assertEqual(m["badge"], 2); self.assertEqual(m["url"], "./?tab=review")
            # Same state an hour later: nothing new, no second alert.
            out2 = alerts.run(now + dt.timedelta(hours=1))
            self.assertEqual(out2["sent"], 0)

    def test_gone_device_is_removed(self):
        now = dt.datetime(2026, 12, 1, 15, tzinfo=UTC)
        st = Store(now)
        k, pub, auth = browser()
        st.t["push_devices"] = [{"endpoint": "https://push/x", "p256dh": pub, "auth": auth, "email": "doc@x.com", "tz": "UTC"}]
        with mock.patch.object(alerts, "store", st), mock.patch.object(alerts.http, "request", lambda *a, **kw: Resp(410)):
            out = alerts.run(now)
        self.assertEqual(out["removed"], 1)
        self.assertEqual(st.deleted[0][0], "push_devices")


if __name__ == "__main__":
    unittest.main()
