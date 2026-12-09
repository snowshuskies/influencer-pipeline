"""Step 1 (after the character board): her background story and photo portfolio.

  python -m pipeline.run portfolio                 -> background story + every missing portfolio photo
  python -m pipeline.run portfolio --only back,laugh -> remake just these shots (ids from SHOTS below)
  python -m pipeline.run portfolio --redo          -> remake every shot
  python -m pipeline.run portfolio --estimate      -> print the shot count and cost, make nothing

The portfolio is the reference set for later video work (Veo, Kling, Runway...): the same woman from
every angle, with many expressions, in several lights, outfits and places. Each photo is checked
against her board; a shot is retried until it passes, and the best try is kept either way
(marked "review" in portfolio.json when it never passed).

Everything goes to persona/<model id>/portfolio/ (same layout for every model):
  background.md, contact-sheet.jpg, portfolio.json, README.txt, pictures/<shot>.jpg
and <model id>-portfolio.zip: her full rebuild kit (see archive.py), one click to download, unzips as
"<First name>/..." so it drops straight into a folder like Instahoor/Portfolios/ on a computer.
"""
import io, json, zipfile
from PIL import Image, ImageDraw
from . import gemini, llm, persona, archive, costs
from .config import MAX_ATTEMPTS, ROOT, IMAGE_BATCH

PASS_SCORE = 7  # the Gemini face check rarely gives more than 7, even for clear matches (Mara's first run)
PRICE_PER_IMAGE = 0.101 * (0.5 if IMAGE_BATCH else 1) + 0.004  # USD per try: image at 2K (half price in batch) plus face check

STUDIO = ("Plain light grey studio background, soft even light. She wears the same simple outfit in every "
          "studio shot: a fitted plain olive-green crew-neck t-shirt, mid-blue straight-leg jeans and white sneakers, "
          "thin gold chain necklace, no other jewellery.")

# (id, group, label, aspect, face visible, prompt). Studio shots share one outfit and background on purpose:
# that makes them clean references for video tools. The "life" shots show her in real light and places.
SHOTS = [
    # Head turns: the core set for video
    ("front", "angles", "Front", "4:5", True, "Head and shoulders, facing the camera straight on, neutral relaxed expression."),
    ("three-quarter-left", "angles", "Three-quarter, turned left", "4:5", True, "Head and shoulders, head and body turned about 45 degrees to the left side of the picture, eyes looking where her nose points."),
    ("three-quarter-right", "angles", "Three-quarter, turned right", "4:5", True, "Head and shoulders, head and body turned about 45 degrees to the right side of the picture, eyes looking where her nose points."),
    ("profile-left", "angles", "Profile, facing left", "4:5", True, "Head and shoulders, a true 90-degree side profile facing the left edge of the picture: only one eye visible, the ear nearest the camera visible with her hair tucked behind it, natural face proportions (not narrowed), camera at eye level, her head filling about a quarter of the frame width."),
    ("profile-right", "angles", "Profile, facing right", "4:5", True, "Head and shoulders, a true 90-degree side profile facing the right edge of the picture: only one eye visible, the ear nearest the camera visible with her hair tucked behind it, natural face proportions (not narrowed), camera at eye level, her head filling about a quarter of the frame width."),
    ("back", "angles", "Back of head", "4:5", False, "Head and shoulders seen from directly behind, showing the back of her hair and shoulders. Face not visible."),
    ("over-shoulder", "angles", "Looking back over shoulder", "4:5", True, "Seen from behind and slightly to the side, she turns her head to look back over her shoulder at the camera."),
    ("chin-up", "angles", "Head tilted up", "4:5", True, "Head and shoulders, front view, chin raised, looking slightly upward above the camera."),
    ("chin-down", "angles", "Head tilted down", "4:5", True, "Head and shoulders, front view, head tilted down, eyes looking down."),
    ("high-angle", "angles", "Camera above", "4:5", True, "Head and shoulders shot from a high camera angle looking down at her; she looks up into the lens."),
    ("low-angle", "angles", "Camera below", "4:5", True, "Head and shoulders shot from a low camera angle looking up at her; she looks down into the lens."),
    # Full body: build and proportions
    ("body-front", "body", "Full body, front", "9:16", True, "Full body head to toe, standing straight, arms relaxed, facing the camera."),
    ("body-three-quarter", "body", "Full body, three-quarter", "9:16", True, "Full body head to toe, standing, turned about 45 degrees, face toward the camera."),
    ("body-side", "body", "Full body, side", "9:16", True, "Full body head to toe, standing, exact side view facing the right edge of the picture."),
    ("body-back", "body", "Full body, back", "9:16", False, "Full body head to toe, standing, seen from directly behind. Face not visible."),
    ("walking", "body", "Walking toward camera", "9:16", True, "Full body, walking naturally toward the camera mid-stride, arms swinging, relaxed smile."),
    ("sitting", "body", "Sitting", "4:5", True, "Sitting on a plain wooden stool, one foot on the rung, hands resting on her knee, facing the camera."),
    # Expressions: for talking-head and reaction videos
    ("smile", "expressions", "Soft smile", "4:5", True, "Head and shoulders, front view, soft closed-mouth smile."),
    ("laugh", "expressions", "Laughing", "4:5", True, "Head and shoulders, front view, genuine open-mouth laugh, eyes crinkled."),
    ("talking", "expressions", "Talking", "4:5", True, "Head and shoulders, front view, caught mid-sentence while talking to the camera, mouth partly open, eyebrows slightly raised."),
    ("surprised", "expressions", "Surprised", "4:5", True, "Head and shoulders, front view, pleasantly surprised: eyebrows up, mouth slightly open."),
    ("thinking", "expressions", "Thinking", "4:5", True, "Head and shoulders, three-quarter view, thoughtful, looking off to the side, one finger touching her chin."),
    ("eyes-closed", "expressions", "Eyes closed", "4:5", True, "Head and shoulders, front view, eyes gently closed, calm and relaxed."),
    ("playful", "expressions", "Playful", "4:5", True, "Head and shoulders, front view, playful half smile with one eyebrow slightly raised."),
    ("serious", "expressions", "Confident", "4:5", True, "Head and shoulders, front view, calm confident look straight into the lens, no smile."),
    ("hair-touch", "expressions", "Hand in hair", "4:5", True, "Waist up, front view, smiling, one hand brushing her hair behind her ear. Natural hand with five fingers."),
    # Close details
    ("eyes", "details", "Eyes and skin", "1:1", True, "Extreme close-up of her eyes, nose and cheeks showing real skin texture, freckles and the mole."),
    ("jawline", "details", "Ear and jawline", "1:1", True, "Close-up side view of her jawline, ear and neck, hair tucked behind the ear."),
    ("hands", "details", "Hands", "1:1", True, "Close-up of her hands holding a plain white coffee cup at chest height, her smiling face visible above. Natural hands, five fingers each, short natural nails."),
]

LIFE = [
    ("golden-hour", "Golden hour", "4:5", "Outdoors on a sunny cobblestone street in Lisbon at golden hour, warm low sun from the side, wearing a white linen shirt and light jeans, smiling."),
    ("overcast", "Overcast daylight", "4:5", "At a hilltop viewpoint over Lisbon's terracotta rooftops on a soft overcast day, wearing a beige trench coat, hair moving slightly in the wind."),
    ("window-light", "Window light, cafe", "4:5", "Inside a small cafe sitting by the window, soft daylight from the window on one side of her face, wearing a cream knit sweater, holding a cup."),
    ("night", "Night street", "4:5", "Evening on a lively Lisbon street, warm street lights and shop windows behind her, wearing a black slip dress and a denim jacket."),
    ("morning-home", "Morning at home", "4:5", "Morning in a bright apartment kitchen, wearing an oversized grey t-shirt, hair a little messy, laughing while making coffee."),
    ("beach", "Beach", "9:16", "On a sunny Atlantic beach near Lisbon, full body, wearing a light blue cotton sundress and sandals, wind in her hair."),
    ("tram", "Yellow tram", "4:5", "Standing next to a classic yellow Lisbon tram on a sunny day, wearing a striped top and denim shorts, looking at the camera."),
    ("market", "Market", "4:5", "At an outdoor fruit market, wearing a white tank top and a green skirt, choosing oranges, three-quarter view."),
    ("dressed-up", "Dressed up", "9:16", "Full body, dressed up for a dinner: simple emerald satin midi dress and heeled sandals, on an old tiled street at dusk."),
    ("active", "Active", "4:5", "Jogging along the river promenade in the morning, wearing a black sports top and leggings, ponytail, slightly out of breath and smiling."),
    ("winter", "Cozy winter", "4:5", "Cold cloudy day, wearing a chunky oatmeal scarf and a camel coat, cheeks a little pink, breath barely visible."),
    ("ponytail", "Hair up: ponytail", "4:5", "Head and shoulders, plain light grey studio background, hair pulled back in a sleek high ponytail, three-quarter view."),
    ("bun", "Hair up: messy bun", "4:5", "Head and shoulders, plain light grey studio background, hair in a loose messy bun with a few strands framing her face, front view."),
]
SHOTS += [(i, "life", label, aspect, True, prompt) for i, label, aspect, prompt in LIFE]
EXPECTED = {"back": ("face",), "body-back": ("face",), "eyes-closed": ("eyes closed", "closed eyes")}
GROUPS = {"angles": "Angles", "body": "Full body", "expressions": "Expressions", "details": "Details", "life": "Light, outfits and places"}


def out_dir(pid=None):
    d = ROOT / "persona" / (pid or persona.current()) / "portfolio"
    (d / "pictures").mkdir(parents=True, exist_ok=True)
    return d


def folder_name(p):
    return p["name"].split()[0]


def face_ref(pid=None):
    """Her approved front photo: face.jpg next to the board (saved when the board was built)."""
    f = persona.board_dir(pid) / "face.jpg"
    return f.read_bytes() if f.exists() else None


def refs():
    board = (persona.board_dir() / "board.jpg")
    if not board.exists():
        raise SystemExit("Build her character board first (workflow 0 - Character board).")
    face = face_ref()
    return ([face] if face else []) + [board.read_bytes()]


# Public places look staged when empty, so these shots get a few strangers in the background (Doc, 2026-11-30).
PUBLIC = {"golden-hour", "overcast", "window-light", "night", "beach", "tram", "market", "dressed-up", "active"}
BACKGROUND_PEOPLE = ("A few other people in the background going about their day (passers-by, locals, other customers), "
                     "small in the frame, softly out of focus and not looking at the camera; none of them looks like her, "
                     "and she is clearly the only subject. ")


def shot_prompt(p, shot, n_refs):
    _, group, _, aspect, face, text = shot
    look = p["look"]
    who = ("the woman in reference image 1 (her approved face) and reference image 2 (her character board)"
           if n_refs > 1 else "the woman in the reference image (her character board)")
    prompt = (f"Create a photorealistic photo of {who}. It must be exactly the same person: same face shape, "
              f"eyes, nose, lips, freckles, skin tone, hair colour and length ({persona.identity(p)}). "
              + ("Keep her one small mole exactly where it is in the reference photos, on the same side of her face; "
                 "do not mirror her. " if "mole" in look.get("marks", "").replace("no moles", "") else "Do not mirror her. ")
              + "She is clearly an adult. ")
    if group == "life":  # a model's own places (persona portfolio_life); Mara's Lisbon set is the default
        text = (p.get("portfolio_life") or {}).get(shot[0], text)
    prompt += text + " "
    if text.startswith("Head and shoulders"):  # Nano Banana 2.1 tends to pull back to waist-up or full body
        prompt += ("Framing: a tight head-and-shoulders portrait, cropped from just above the top of her head to just "
                   "below her shoulders; her head fills about half of the picture height. No waist, arms or legs in frame. ")
    if group != "life":
        if "studio background" not in text:
            prompt += STUDIO + " "
    if shot[0] in PUBLIC:
        prompt += BACKGROUND_PEOPLE
    alone = "She is the only person in sharp focus." if shot[0] in PUBLIC else "Only one person in the picture."
    prompt += (f"Style: {look.get('style', 'natural photography')}, sharp focus, true-to-life colours. "
               f"Aspect ratio {aspect}. {alone} Avoid: {p.get('negative', '')}.")
    return prompt


def estimate(ids=None):
    n = len(ids) if ids else len(SHOTS)
    typical, worst = n * 1.2 * PRICE_PER_IMAGE, n * MAX_ATTEMPTS * PRICE_PER_IMAGE
    return {"shots": n, "typical_usd": round(typical, 2), "worst_case_usd": round(worst, 2),
            "run_stops_at_usd": costs.cap()}


def make_shot(p, shot, ref_imgs):
    """Generate, check, retry. Returns (jpeg, result) for the best try."""
    sid, group, _, aspect, face, _ = shot
    best = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            img = gemini.image(shot_prompt(p, shot, len(ref_imgs)), refs=ref_imgs, aspect=aspect, size="2K")
        except costs.BudgetReached:
            if best and best[0] is not None:
                best[1]["attempts"] = attempt - 1
                return best  # keep the try already paid for; the next shot stops the run
            raise
        except RuntimeError as e:  # usually a safety block; try again
            best = best or (None, {"score": 0, "problems": [str(e)[:200]], "attempts": attempt})
            continue
        try:
            res = gemini.check(ref_imgs[-1], img)
        except costs.BudgetReached:
            res = {"score": 0, "problems": ["not checked: budget reached"]}
        # The back views can't show her face, so only picture quality counts there.
        score = res.get("quality", 0) if not face else res["score"]
        res.update(score=score)
        if best is None or best[0] is None or score > best[1]["score"]:
            best = (img, res)
        # The checker lists what the shot asked for ("face not visible", "eyes closed") as problems; ignore those.
        res["problems"] = [x for x in res.get("problems", []) if not any(w in x.lower() for w in EXPECTED.get(sid, ()))]
        if score >= PASS_SCORE and not res.get("problems"):
            break
    if best:
        best[1]["attempts"] = attempt  # tries paid for, not the try that was kept
    return best


def _score(sid, face, img, ref_imgs):
    try:
        res = gemini.check(ref_imgs[-1], img)
    except costs.BudgetReached:
        res = {"score": 0, "problems": ["not checked: budget reached"]}
    res.update(score=res.get("quality", 0) if not face else res["score"])
    res["problems"] = [x for x in res.get("problems", []) if not any(w in x.lower() for w in EXPECTED.get(sid, ()))]
    return res


def make_shots_batch(p, shots, ref_imgs):
    """Half-price route: every pending shot goes to Google in one batch; shots that fail the check go again
    in the next round, up to MAX_ATTEMPTS rounds. Returns ({sid: (jpeg or None, result)}, stop message or None)."""
    best, tries, pending, stopped = {}, {}, list(shots), None
    for _ in range(MAX_ATTEMPTS):
        if not pending:
            break
        jobs = [(s[0], shot_prompt(p, s, len(ref_imgs)), ref_imgs, s[3]) for s in pending]
        try:
            got = gemini.image_batch(jobs, size="2K")
        except costs.BudgetReached as e:
            stopped = str(e)
            break
        if len(got) < len(jobs):  # the budget covered only part of this round
            stopped = (f"Budget reached: this run spent ${costs.spent:.2f} of its ${costs.cap() or 0:.2f} limit. "
                       "Nothing more was spent. To continue, run it again with a higher budget.")
            pending = [s for s in pending if s[0] in got]
        nxt = []
        for s in pending:
            sid, face = s[0], s[4]
            r = got.get(sid)
            tries[sid] = tries.get(sid, 0) + 1
            if not isinstance(r, bytes):
                best.setdefault(sid, (None, {"score": 0, "problems": [str(r)[:200]]}))
                nxt.append(s); continue
            res = _score(sid, face, r, ref_imgs)
            if best.get(sid, (None,))[0] is None or res["score"] > best[sid][1]["score"]:
                best[sid] = (r, res)
            if not (res["score"] >= PASS_SCORE and not res.get("problems")):
                nxt.append(s)
        pending = nxt
        if stopped:
            break
    for sid, (_, res) in best.items():
        res["attempts"] = tries.get(sid, 0)
    return best, stopped


def lock_marks(sid, img, pid=None):
    """Put her established moles and freckles on a new photo (free, no AI). Keeps the untouched original in raw/."""
    from . import marks
    raw = out_dir(pid) / "raw"
    raw.mkdir(exist_ok=True)
    (raw / f"{sid}.jpg").write_bytes(img)
    face = face_ref(pid)
    return marks.fix(face, img) if face else (img, {"applied": False, "reason": "no approved face"})


def relock(pid=None):
    """Re-apply the mark lock to every face photo already made, starting from the raw originals. Free."""
    d, done = out_dir(pid), {}
    for sid, _, _, _, face, _ in SHOTS:
        f, r = d / "pictures" / f"{sid}.jpg", d / "raw" / f"{sid}.jpg"
        if not face or not f.exists():
            continue
        img, info = lock_marks(sid, r.read_bytes() if r.exists() else f.read_bytes(), pid)
        f.write_bytes(img)
        done[sid] = info
    face = face_ref(pid)
    if face:
        from . import marks
        pic = marks.map_image(face)
        if pic:
            (persona.board_dir(pid) / "mark-map.jpg").write_bytes(pic)
    archive.record("marks locked", pid, photos=len(done), applied=sum(1 for i in done.values() if i.get("applied")))
    return done


def contact_sheet(entries, d, W=2400, thumb=280, m=20):
    """One overview image with every shot and its label, grouped."""
    rows, cols = [], max(1, (W - m) // (thumb + m))
    for g, title in GROUPS.items():
        items = [e for e in entries if e["group"] == g]
        if items:
            rows.append(("title", title))
            for i in range(0, len(items), cols):
                rows.append(("row", items[i:i + cols]))
    lh = int(thumb * 1.25) + 30
    H = m + sum(40 if k == "title" else lh + m for k, _ in rows)
    sheet = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(sheet)
    y = m
    for kind, val in rows:
        if kind == "title":
            draw.text((m, y + 12), val.upper(), fill=(30, 30, 30)); y += 40; continue
        for i, e in enumerate(val):
            im = Image.open(d / "pictures" / e["file"]).convert("RGB")
            im.thumbnail((thumb, int(thumb * 1.25)))
            x = m + i * (thumb + m)
            sheet.paste(im, (x + (thumb - im.width) // 2, y))
            flag = "" if e["status"] == "ok" else "  (check)"
            draw.text((x, y + int(thumb * 1.25) + 6), e["label"] + flag, fill=(60, 60, 60))
        y += lh + m
    out = io.BytesIO()
    sheet.save(out, "JPEG", quality=88)
    (d / "contact-sheet.jpg").write_bytes(out.getvalue())




BACKGROUND_SYSTEM = """You write the private background bible for a fictional AI-generated social media
character. It keeps her captions, stories and videos consistent for years. She is invented and an adult.
Write in plain US English Markdown with these sections:
# <Name>: background
## At a glance (age, birthday, hometown, where she lives now, job, languages, height)
## Life story (5 to 8 short paragraphs: childhood, family (invented, no real people), school, how she found her niche, why and when she moved, now)
## Personality (traits, quirks, humour, what annoys her, how she talks)
## Daily life (neighbourhood, home, routine, favourite cafe-type places, weekend habits)
## Likes and dislikes (food, music genres, films, places, hobbies; no real brand or celebrity endorsements)
## Style rules (what she wears and never wears, budget, colours)
## Relationships (friends, pets, dating status; keep it light and private)
## Goals and storylines (things she is working toward that posts can follow over months)
## Facts to never contradict (bullet list of hard facts used in captions)
## Never (topics she avoids)
Fit everything to the persona file you are given: keep her look, city, niche, voice and avoid-list exactly."""


def background(p, force=False, pid=None):
    path = out_dir(pid) / "background.md"
    if path.exists() and not force:
        return path
    text = llm.ask(BACKGROUND_SYSTEM, "Persona file:\n" + json.dumps(p, ensure_ascii=False, indent=1), max_tokens=6000)
    path.write_text(text.strip() + "\n")
    archive.record("background", pid or persona.current(), file="background.md")
    return path


def build(only=None, redo=False, story=True, retell=False):
    p, pid = persona.load(), persona.current()
    d = out_dir()
    manifest_path = d / "portfolio.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    if story:
        background(p, force=retell)
    ref_imgs = refs()
    wanted = set(only or [])
    unknown = wanted - {s[0] for s in SHOTS}
    if unknown:
        raise SystemExit(f"Unknown shot ids: {', '.join(sorted(unknown))}. Known: {', '.join(s[0] for s in SHOTS)}")
    made, review, stopped = 0, [], None
    todo = [s for s in SHOTS if (s[0] in wanted if wanted else (redo or not (d / "pictures" / f"{s[0]}.jpg").exists()))]
    batched = {}
    if IMAGE_BATCH and todo:
        batched, stopped = make_shots_batch(p, todo, ref_imgs)
        todo = [s for s in todo if s[0] in batched]
    for shot in todo:
        sid, group, label, aspect, face, _ = shot
        f = d / "pictures" / f"{sid}.jpg"
        if IMAGE_BATCH:
            img, res = batched[sid]
        else:
            try:
                img, res = make_shot(p, shot, ref_imgs)
            except costs.BudgetReached as e:
                stopped = str(e)
                break
        if img is None:
            review.append(sid)
            manifest[sid] = {"status": "failed", "problems": res.get("problems", [])}
            continue
        if face:
            img, res["marks"] = lock_marks(sid, img)
        f.write_bytes(img)
        ok = res["score"] >= PASS_SCORE and not res.get("problems")
        manifest[sid] = {"status": "ok" if ok else "review", "score": res["score"], "attempts": res["attempts"],
                         "problems": res.get("problems", []), "aspect": aspect, "marks": res.get("marks"),
                         "prompt": shot_prompt(p, shot, len(ref_imgs))}
        made += 1
        if not ok:
            review.append(sid)
        manifest_path.write_text(json.dumps(manifest, indent=1))  # save as we go; a crash keeps what's done
    entries = [{"id": s[0], "group": s[1], "label": s[2], "file": f"{s[0]}.jpg",
                "status": manifest.get(s[0], {}).get("status", "ok")} for s in SHOTS if (d / "pictures" / f"{s[0]}.jpg").exists()]
    manifest_path.write_text(json.dumps(manifest, indent=1))
    if entries:
        contact_sheet(entries, d)
    (d / "README.txt").write_text(
        f"{p['name']}: photo portfolio ({len(entries)} photos).\n"
        "Pictures/ holds the photos and background.md her life story.\n"
        "Reference set for video tools: upload front, three-quarter-left/right, profile-left/right and body-front\n"
        "as her character or element references. Expressions help talking and reaction clips; the 'life' shots show\n"
        "how she looks in real light. All images are AI-generated: keep the AI label on anything you post.\n"
        "portfolio.json lists each shot's face-match score; 'review' means look closely before using it.\n")
    archive.record("portfolio", pid, made=made, total=len(entries), needs_review=review,
                   remade=sorted(wanted) if wanted else ("all" if redo else "missing"))
    archive.build(pid)
    out = {"made": made, "total": len(entries), "needs_review": review, "folder": str(d)}
    if stopped:  # progress is saved; tell the workflow to show the run as stopped
        raise costs.BudgetReached(f"{stopped} Saved {made} new photo(s); {len(SHOTS) - len(entries)} still missing.")
    return out
