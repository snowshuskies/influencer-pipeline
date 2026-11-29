"""All network calls go through here, so tests can swap in fake responses."""
import time
import requests

session = requests.Session()


def request(method, url, retries=3, **kw):
    kw.setdefault("timeout", 120)
    for i in range(retries):
        r = session.request(method, url, **kw)
        if r.status_code in (429, 500, 502, 503, 504) and i < retries - 1:
            time.sleep(2 ** (i + 1))
            continue
        return r
    return r


def ok(r):
    if r.status_code >= 400:
        raise RuntimeError(f"{r.request.method if r.request else ''} {r.url} -> {r.status_code}: {r.text[:500]}")
    return r
