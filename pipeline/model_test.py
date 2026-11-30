"""Side-by-side quality test of a candidate image model against the one that made her portfolio.

  python -m pipeline.model_test --model gemini-nano-banana-2.1 --shots front,laugh,eyes

Makes ONE try per shot with the candidate model, using exactly the portfolio's prompt and reference
photos, at 2K. No face check and no retries, so cost = shots x one image. The run stops at
RUN_BUDGET_USD (default $1). Output: persona/<id>/model-test/<model>/<shot>.jpg and compare.jpg
(left: today's model, the untouched raw portfolio photo; right: the candidate).
"""
import argparse, base64, io, json
from PIL import Image, ImageDraw
from . import gemini, http, persona, costs, portfolio
from .config import ROOT

DEFAULT_SHOTS = "front,three-quarter-left,laugh,eyes,golden-hour,window-light"
PRICE_GUESS = 0.101  # USD per 2K image; the candidate's list price isn't published yet, so assume today's price


def generate(model, prompt, refs, aspect):
    parts = [gemini._img_part(r) for r in refs] + [{"text": prompt}]
    body = {"contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseModalities": ["IMAGE"],
                                 "imageConfig": {"aspectRatio": aspect, "imageSize": "2K"}}}
    r = http.request("POST", f"{gemini.API}/models/{model}:generateContent", headers=gemini._key(), json=body)
    if r.status_code >= 400:
        raise RuntimeError(f"{model} refused the request ({r.status_code}): {r.text[:500]}")
    for cand in r.json().get("candidates", []):
        for p in cand.get("content", {}).get("parts", []):
            blob = p.get("inlineData") or p.get("inline_data")
            if blob:
                return gemini.to_jpeg(base64.b64decode(blob["data"])), r.json().get("usageMetadata", {})
    raise RuntimeError(f"No image returned: {r.text[:300]}")


def sheet(pairs, out, h=640, m=24):
    rows = []
    for sid, a, b in pairs:
        ims = [Image.open(io.BytesIO(x)).convert("RGB") for x in (a, b)]
        for im in ims:
            im.thumbnail((10_000, h))
        rows.append((sid, ims))
    W = m + max(sum(i.width for i in ims) + m * 2 for _, ims in rows)
    H = m + 40 + len(rows) * (h + 40 + m)
    s = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(s)
    d.text((m, m), "LEFT: today's model (raw portfolio photo)    RIGHT: candidate model (raw, one try)", fill=(0, 0, 0))
    y = m + 40
    for sid, ims in rows:
        d.text((m, y), sid, fill=(60, 60, 60))
        x = m
        for im in ims:
            s.paste(im, (x, y + 24)); x += im.width + m
        y += h + 40 + m
    buf = io.BytesIO(); s.save(buf, "JPEG", quality=90); out.write_bytes(buf.getvalue())


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemini-nano-banana-2.1")
    ap.add_argument("--shots", default=DEFAULT_SHOTS)
    ap.add_argument("--batch", action="store_true", help="use the half-price batch route (checks it works end to end)")
    a = ap.parse_args(argv)
    costs.stage = "model test"
    p, refs = persona.load(), portfolio.refs()
    by_id = {s[0]: s for s in portfolio.SHOTS}
    out = ROOT / "persona" / persona.current() / "model-test" / a.model
    out.mkdir(parents=True, exist_ok=True)
    pairs, log = [], {}
    if a.batch:
        from . import config
        config.IMAGE_MODEL = gemini.IMAGE_MODEL = a.model
        ids = [x.strip() for x in a.shots.split(",") if x.strip()]
        got = gemini.image_batch([(sid, portfolio.shot_prompt(p, by_id[sid], len(refs)), refs, by_id[sid][3]) for sid in ids])
        out = out.parent / (a.model + "-batch")
        out.mkdir(parents=True, exist_ok=True)
        for sid, r in got.items():
            if isinstance(r, bytes):
                (out / f"{sid}.jpg").write_bytes(r)
                base = portfolio.out_dir() / "raw" / f"{sid}.jpg"
                if base.exists():
                    pairs.append((sid, base.read_bytes(), r))
            log[sid] = "ok" if isinstance(r, bytes) else r
            print(sid, log[sid])
        (out / "log.json").write_text(json.dumps(log, indent=1))
        if pairs:
            sheet(pairs, out / "compare.jpg")
        print(f"Spent about ${costs.spent:.2f}")
        return
    for sid in [x.strip() for x in a.shots.split(",") if x.strip()]:
        shot = by_id[sid]
        costs.guard(PRICE_GUESS)
        try:
            img, usage = generate(a.model, portfolio.shot_prompt(p, shot, len(refs)), refs, shot[3])
        except RuntimeError as e:
            print(e); log[sid] = {"error": str(e)[:500]}
            if "refused" in str(e):
                break  # wrong model name or format: stop, don't keep paying for errors
            continue
        costs.add("image", PRICE_GUESS, size="2K", model=a.model, note="price is a guess")
        (out / f"{sid}.jpg").write_bytes(img)
        log[sid] = {"usage": usage}
        base = portfolio.out_dir() / "raw" / f"{sid}.jpg"
        if base.exists():
            pairs.append((sid, base.read_bytes(), img))
        print(f"{sid}: done")
    (out / "log.json").write_text(json.dumps(log, indent=1))
    if pairs:
        sheet(pairs, out / "compare.jpg")
    print(f"Spent about ${costs.spent:.2f}")


if __name__ == "__main__":
    main()
