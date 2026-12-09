"""Step 0: invent her face once and lock it into a character board.

  python -m pipeline.run board              -> 4 candidate faces in persona/board/candidates/
  python -m pipeline.run board --pick 2     -> full 1920x1080 board from candidate 2
  python -m pipeline.run board --pick 2 --touchup "remove the freckles"
                                            -> edited copy of candidate 2 saved as the next face-N.jpg
"""
import io
from PIL import Image, ImageDraw
from . import gemini, persona, store, archive
from .config import ROOT

ANGLES = [
    ("Left profile", "Generate a side profile image of this woman, facing left. Keep the exact same face, hair and plain white background."),
    ("Right profile", "Generate a side profile image of this woman, facing right. Keep the exact same face, hair and plain white background."),
    ("Smiling", "Generate the same front-facing portrait of this woman with a natural, open smile. Keep everything else exactly the same."),
    ("Eyes and skin", "Generate an extreme close-up of this woman's eyes and skin, showing natural skin texture. Keep her features exactly the same."),
    ("Full body", "Generate a full-body image of this woman wearing a plain white top, grey denim shorts and white sneakers, standing straight. Keep the same plain white background."),
]


def base_prompt(p):
    return (f"Create a photorealistic studio portrait of {persona.identity(p)}. She is clearly an adult. "
            "Plain white background, soft even lighting, neutral expression, looking straight at the camera, "
            "head and shoulders in frame.")


def reference(p):
    """A model built in the Model Builder carries her Blender render (look.reference): it sets her face."""
    ref = (p.get("look") or {}).get("reference")
    return (ROOT / ref).read_bytes() if ref else None


def ref_prompt(p):
    return (f"The reference image is a 3D render of a woman: {persona.identity(p)}. Create a photorealistic studio "
            "portrait photograph of this same woman, as if photographed by a professional with a real camera: "
            "keep her face shape, eyes, nose, lips, freckles, mole position and hair colour, length and parting "
            "from the render, with real skin texture, real hair strands and natural eyes. She is clearly an adult. "
            "She wears a plain white crew-neck t-shirt. Plain white background, soft even lighting, relaxed natural expression, "
            "looking straight at the camera, head and shoulders in frame. It must not look like a 3D render or CGI.")


def candidates(n=4):
    p = persona.load()
    d = persona.board_dir() / "candidates"
    d.mkdir(exist_ok=True)
    paths = []
    ref = reference(p)
    for i in range(1, n + 1):
        img = (gemini.image(ref_prompt(p), refs=[ref], aspect="1:1", size="1K") if ref
               else gemini.image(base_prompt(p), aspect="1:1", size="1K"))
        path = d / f"face-{i}.jpg"
        path.write_bytes(img)
        paths.append(path)
    archive.record("face options", files=[x.name for x in paths], prompt=ref_prompt(p) if ref else base_prompt(p), reference=(p.get("look") or {}).get("reference"), aspect="1:1", size="1K")
    return paths


def touchup(pick, change):
    d = persona.board_dir() / "candidates"
    face = (d / f"face-{pick}.jpg").read_bytes()
    prompt = (f"Edit this photo: {change.strip()}. Keep everything else exactly the same: "
              "the same woman, face shape, features, hair, clothing, lighting and plain white background.")
    img = gemini.image(prompt, refs=[face], aspect="1:1", size="1K")
    n = 1
    while (d / f"face-{n}.jpg").exists():
        n += 1
    path = d / f"face-{n}.jpg"
    path.write_bytes(img)
    archive.record("touch-up", source=f"face-{pick}.jpg", change=change, prompt=prompt, result=path.name)
    return path


def compose(images, labels, W=1920, H=1080, m=30):
    board = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(board)
    n = len(images)
    cols = 3 if n > 4 else n
    rows = (n + cols - 1) // cols
    cw, ch = (W - m * (cols + 1)) // cols, (H - m * (rows + 1)) // rows
    for i, (data, label) in enumerate(zip(images, labels)):
        im = Image.open(io.BytesIO(data)).convert("RGB")
        im.thumbnail((cw, ch - 24))
        x = m + (i % cols) * (cw + m) + (cw - im.width) // 2
        y = m + (i // cols) * (ch + m)
        board.paste(im, (x, y))
        draw.text((x, y + im.height + 4), label, fill=(60, 60, 60))
    out = io.BytesIO()
    board.save(out, "JPEG", quality=92)
    return out.getvalue()


def build(pick):
    face = (persona.board_dir() / "candidates" / f"face-{pick}.jpg").read_bytes()
    (persona.board_dir() / "face.jpg").write_bytes(face)  # her approved face; the portfolio step uses it
    images, labels = [face], ["Front"]
    for label, prompt in ANGLES:
        aspect = "9:16" if label == "Full body" else "1:1"
        images.append(gemini.image(prompt, refs=[face], aspect=aspect, size="1K"))
        labels.append(label)
    data = compose(images, labels)
    path = persona.board_dir() / "board.jpg"
    path.write_bytes(data)
    archive.record("character board", picked=f"face-{pick}.jpg", angles=[{"label": l, "prompt": t} for l, t in ANGLES])
    try:
        store.upload(f"{persona.load()['id']}/board.jpg", data, "image/jpeg")
    except SystemExit:
        pass  # Supabase not set up yet; the local file is enough
    return path


def load_board():
    path = persona.board_dir() / "board.jpg"
    if not path.exists():
        raise SystemExit("No character board yet. Run: python -m pipeline.run board, then --pick N")
    return path.read_bytes()
