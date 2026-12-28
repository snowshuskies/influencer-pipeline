"""Google Gemini API: images (Nano Banana), checks (vision) and video (Gemini Omni Flash, or older Veo ids)."""
import base64, io, json, time
from PIL import Image
from . import http, costs
from .config import get, IMAGE_MODEL, CHECK_MODEL, VIDEO_MODEL

API = "https://generativelanguage.googleapis.com/v1beta"


def _key():
    return {"x-goog-api-key": get("GEMINI_API_KEY", required=True)}


def _img_part(data, mime="image/jpeg"):
    return {"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}}


def to_jpeg(data, max_side=2048):
    """Instagram only accepts JPEG. Also caps size so uploads stay small."""
    im = Image.open(io.BytesIO(data)).convert("RGB")
    im.thumbnail((max_side, max_side))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=92)
    return out.getvalue()


def image(prompt, refs=(), aspect="4:5", size="2K"):
    """Returns JPEG bytes. refs = list of image bytes (character board first)."""
    costs.guard(costs.PRICES["image"].get(size, 0.151))
    parts = [_img_part(r) for r in refs] + [{"text": prompt}]
    body = {"contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseModalities": ["IMAGE"],
                                 "imageConfig": {"aspectRatio": aspect, "imageSize": size}}}
    r = http.ok(http.request("POST", f"{API}/models/{IMAGE_MODEL}:generateContent", headers=_key(), json=body))
    for cand in r.json().get("candidates", []):
        for p in cand.get("content", {}).get("parts", []):
            blob = p.get("inlineData") or p.get("inline_data")
            if blob:
                costs.image(size)
                return to_jpeg(base64.b64decode(blob["data"]))
    raise RuntimeError(f"No image returned (often a safety block): {r.text[:300]}")


CHECK_PROMPT = """You are the quality checker for an AI influencer's photos.
Image 1 is her approved character board. Image 2 is a new candidate photo.
Score strictly and reply as JSON:
{"same_person": 0-10 (does image 2 show exactly the same woman: face shape, eyes, freckles, the single mole in the same spot and on the same side of the face as image 1, hair),
 "quality": 0-10 (realism, no plastic skin),
 "problems": [short strings: extra or broken fingers, warped face, garbled text or logos, real brand logos,
              looks underage, nudity or suggestive, odd limbs, wrong number of people, anything off-brand]}"""


_check_model = None


def pick_check_model(names):
    """Newest stable Gemini Flash text model from a ListModels result (preview only if nothing stable)."""
    skip = ("image", "tts", "audio", "live", "lite", "embed", "thinking", "learnlm", "robotics", "computer")
    ok = [n.split("/")[-1] for n in names if "flash" in n and not any(k in n for k in skip)]
    def key(n):
        ver = [int(x) for x in __import__("re").findall(r"(\d+)", n.split("flash")[0])] or [0]
        stable = not any(k in n for k in ("preview", "exp"))
        return (stable, ver, -len(n))
    return max(ok, key=key) if ok else None


def check_model():
    """CHECK_MODEL if Google still offers it; otherwise the best Flash model the key can use.
    Model names change often; this keeps the face check working without a code change."""
    global _check_model
    if _check_model:
        return _check_model
    try:
        r = http.ok(http.request("GET", f"{API}/models?pageSize=1000", headers=_key())).json()
        names = [m["name"] for m in r.get("models", []) if "generateContent" in m.get("supportedGenerationMethods", [])]
        if f"models/{CHECK_MODEL}" in names:
            _check_model = CHECK_MODEL
        else:
            _check_model = pick_check_model(names) or CHECK_MODEL
            print(f"Face check: {CHECK_MODEL} is not available, using {_check_model}")
    except Exception:
        _check_model = CHECK_MODEL
    return _check_model


def check(board, candidate):
    costs.guard(0.005)
    body = {"contents": [{"role": "user", "parts": [_img_part(board), _img_part(candidate), {"text": CHECK_PROMPT}]}],
            "generationConfig": {"responseMimeType": "application/json"}}
    r = http.ok(http.request("POST", f"{API}/models/{check_model()}:generateContent", headers=_key(), json=body))
    u = r.json().get("usageMetadata", {})
    costs.tokens("face check", u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0), check_model())
    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    res = json.loads(text)
    res["score"] = min(res.get("same_person", 0), res.get("quality", 0))
    return res


def video_on():
    """True when a working paid video model is set (see VIDEO_MODEL in config.py)."""
    return bool(VIDEO_MODEL)


def video(prompt, start_frame, seconds=8, aspect="9:16", poll=10, timeout=900, resolution="720p"):
    """Image-to-video: the first frame is an approved still of her, which keeps her face.
    gemini-omni-* models use the Interactions API; older veo-* ids use predictLongRunning."""
    if VIDEO_MODEL.startswith("gemini-omni"):
        return _omni_video(prompt, start_frame, seconds, aspect, resolution, poll, timeout)
    costs.guard(seconds * costs.PRICES["video_per_second"])
    body = {"instances": [{"prompt": prompt,
                           "image": {"bytesBase64Encoded": base64.b64encode(start_frame).decode(),
                                     "mimeType": "image/jpeg"}}],
            "parameters": {"aspectRatio": aspect, "durationSeconds": seconds}}
    op = http.ok(http.request("POST", f"{API}/models/{VIDEO_MODEL}:predictLongRunning", headers=_key(), json=body)).json()
    name, waited = op["name"], 0
    while not op.get("done"):
        if waited > timeout:
            raise RuntimeError("Video took too long")
        time.sleep(poll); waited += poll
        op = http.ok(http.request("GET", f"{API}/{name}", headers=_key())).json()
    if "error" in op:
        raise RuntimeError(f"Video failed: {op['error']}")
    costs.video(seconds)
    samples = op["response"]["generateVideoResponse"]["generatedSamples"]
    uri = samples[0]["video"]["uri"]
    return http.ok(http.request("GET", uri, headers=_key(), allow_redirects=True)).content


def _find_video(obj):
    """The first {type: video} item anywhere in an Interactions response."""
    if isinstance(obj, dict):
        if (obj.get("type") == "video" or str(obj.get("mime_type", "")).startswith("video/")) and \
                (obj.get("data") or obj.get("uri")):
            return obj
        obj = list(obj.values())
    if isinstance(obj, list):
        for x in obj:
            hit = _find_video(x)
            if hit:
                return hit
    return None


def _output_tokens(obj):
    """Output tokens the API billed, if the response says (field names vary), else None."""
    usage = obj.get("usage") or obj.get("usage_metadata") or obj.get("usageMetadata") or {}
    for k, v in usage.items():
        if "output" in k.lower() and "token" in k.lower() and isinstance(v, (int, float)):
            return v
    return None


# Added to every video prompt. From Doc's review of the first test (2026-12-28): fabric folds looked
# stiff and the street felt too quiet, so ask for real cloth movement, a busier scene and street sound.
# Second test: shadows looked unreal (no shadow under her feet, flat even light), so ask for real shadows.
VIDEO_STYLE = ("Realistic handheld phone footage, not a commercial. Clothes behave like real fabric: a cotton tee "
               "creases, shifts and wrinkles with every step and breath, a coat swings, folds and bunches at the "
               "elbows with her stride and the breeze; nothing looks stiff, ironed, smooth or plastic. Busy, "
               "lived-in background: several people walking past at different distances, slightly out of focus, "
               "small natural movements everywhere. Natural ambient sound recorded on the street: footsteps on "
               "cobblestones, chatter, a distant tram bell, light wind. Real-world light and shadows: keep the photo's "
               "light direction, color and softness the whole time; she casts a shadow on the ground that moves "
               "with her and touches her feet, people and objects have matching contact shadows, shade from the "
               "buildings falls on her and the street as she walks through it, folds and creases get soft shadows. "
               "No floating, glowing or evenly lit subject. No music, no text, no captions.")


def _omni_video(prompt, start_frame, seconds, aspect, resolution, poll, timeout):
    """Gemini Omni Flash (gemini-omni-1.1-flash): one synchronous POST v1beta/interactions call.
    Length isn't a parameter, so the prompt asks for it and the cost is checked from the billed tokens."""
    per_s = costs.PRICES["omni_per_second"].get(resolution, costs.PRICES["omni_per_second"]["1080p"])
    costs.guard((seconds + 0.5) * per_s)  # room for a clip that runs a little long
    body = {"model": VIDEO_MODEL,
            "input": [{"type": "image", "data": base64.b64encode(start_frame).decode(), "mime_type": "image/jpeg"},
                      {"type": "text", "text": f"{prompt}\n{VIDEO_STYLE}\nMake it about {seconds} seconds long."}],
            "response_format": {"type": "video", "aspect_ratio": aspect, "resolution": resolution},
            "generation_config": {"video_config": {"task": "image_to_video"}},
            "store": False}
    r = http.ok(http.request("POST", f"{API}/interactions", headers=_key(), json=body, timeout=timeout, retries=1)).json()
    if r.get("status") not in (None, "completed"):
        raise RuntimeError(f"Video failed: {json.dumps(r)[:500]}")
    tokens = _output_tokens(r)
    usd = tokens * costs.PRICES["omni_output_per_m"] / 1e6 if tokens else seconds * per_s
    costs.add("video", usd, seconds=seconds, model=VIDEO_MODEL, resolution=resolution, output_tokens=tokens)
    vid = _find_video(r)
    if not vid:
        raise RuntimeError(f"No video in the answer: {json.dumps(r)[:500]}")
    if vid.get("data"):
        return base64.b64decode(vid["data"])
    fid = vid["uri"].split("files/")[-1].split(":")[0].split("?")[0]
    waited = 0
    while True:
        f = http.ok(http.request("GET", f"{API}/files/{fid}", headers=_key())).json()
        if f.get("state") == "ACTIVE":
            break
        if f.get("state") == "FAILED" or waited > timeout:
            raise RuntimeError(f"Video file not ready: {f.get('state')}")
        time.sleep(poll); waited += poll
    return http.ok(http.request("GET", f"{API}/files/{fid}:download?alt=media", headers=_key(),
                                allow_redirects=True)).content


def _image_request(prompt, refs, aspect, size):
    return {"contents": [{"role": "user", "parts": [_img_part(r) for r in refs] + [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"],
                                 "imageConfig": {"aspectRatio": aspect, "imageSize": size}}}


def _find(obj, key):
    """First value stored under `key` anywhere in a JSON tree (the batch API nests its results differently by version)."""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        obj = list(obj.values())
    if isinstance(obj, list):
        for v in obj:
            hit = _find(v, key)
            if hit is not None:
                return hit
    return None


BATCH_CHUNK = 15  # requests per batch: each carries her two reference photos inline, and Google caps a batch at 20 MB


def image_batch(jobs, size="2K", poll=30, wait_min=None):
    """Half-price images. jobs = [(key, prompt, refs, aspect)]. Returns {key: JPEG bytes or an error string}.
    Charges only for images that come back. Stops (BudgetReached) before submitting what the budget can't cover."""
    from .config import BATCH_WAIT_MIN
    wait_min = BATCH_WAIT_MIN if wait_min is None else wait_min
    out, stop = {}, None
    for i in range(0, len(jobs), BATCH_CHUNK):
        chunk = jobs[i:i + BATCH_CHUNK]
        while chunk:  # send only as many as the budget still covers
            try:
                costs.guard(len(chunk) * costs.image_price(size, batch=True))
                break
            except costs.BudgetReached as e:
                stop, chunk = e, chunk[:-1]
        if not chunk:
            break
        body = {"batch": {"display_name": f"images-{int(time.time())}",
                          "input_config": {"requests": {"requests": [
                              {"request": _image_request(pr, refs, asp, size), "metadata": {"key": key}}
                              for key, pr, refs, asp in chunk]}}}}
        op = http.ok(http.request("POST", f"{API}/models/{IMAGE_MODEL}:batchGenerateContent", headers=_key(), json=body)).json()
        name = op.get("name") or _find(op, "name")
        waited, state = 0, None
        while True:
            state = _find(op, "state") or ""
            if op.get("done") or any(s in state for s in ("SUCCEEDED", "FAILED", "CANCELLED", "EXPIRED")):
                break
            if waited > wait_min * 60:
                http.request("POST", f"{API}/{name}:cancel", headers=_key())
                for key, *_ in chunk:
                    out[key] = f"batch still waiting after {wait_min} min; cancelled (nothing charged), try again later"
                break
            time.sleep(poll); waited += poll
            op = http.ok(http.request("GET", f"{API}/{name}", headers=_key())).json()
        if any(k in out for k, *_ in chunk):
            continue
        results = _find(op, "inlinedResponses") or []
        if isinstance(results, dict):
            results = results.get("inlinedResponses", [])
        for n, r in enumerate(results):
            key = (r.get("metadata") or {}).get("key") or chunk[n][0]
            blob = _find(r.get("response") or {}, "inlineData") or _find(r.get("response") or {}, "inline_data")
            if blob:
                costs.image(size, batch=True)
                out[key] = to_jpeg(base64.b64decode(blob["data"]))
            else:
                out[key] = f"no image (often a safety block): {json.dumps(r.get('error') or r)[:200]}"
        for key, *_ in chunk:
            out.setdefault(key, f"batch ended as {state or 'unknown'} without this image")
        if stop:
            break
    if stop and not out:
        raise stop
    return out
