"""Instahoor Reel Maker: turns still photos into 9:16 reels on your own computer, free.

Blender runs it in the background (no window). For each photo it:
  1. estimates depth with Depth Anything V2 Small (free, local, about 100 MB, runs fine on 4 GB GPUs or CPU),
  2. finds faces with YuNet and makes each face a rigid flat card, so a face can never stretch or warp,
  3. builds a 3D relief of the photo and flies a gentle camera move over it (2.5D parallax or Ken Burns),
then joins the clips with crossfades and adds the hook text, her handle with an "AI-generated" label,
and music from your Music folder. Output: 1080x1920, 30 fps H.264 + AAC MP4 (Instagram and TikTok spec).

Run through the .bat files, not by hand. Commands (after Blender's "--"):
  make  [--model mara] [--title "text"] [--out file.mp4] photo1.jpg photo2.jpg ...
  queue    make the reels the pipeline is waiting for, upload them and attach them to their posts
  inbox    make a reel for every folder in C:\\Instahoor\\Reels\\Inbox
  stock    make ready-made reels from the portfolio photos on this laptop (works with no internet) and
           upload them to the Model Hub when it is reachable
  auto     queue, then inbox, then stock (what the laptop helper runs twice a day)
  probe    check which render engine works on this computer (setup runs it once)
"""
import datetime as dt
import json
import math
import os
import random
import re
import shutil
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "pylibs"))  # onnxruntime and opencv, installed by setup next to this file

import numpy as np  # noqa: E402  (Blender ships numpy)
import bpy  # noqa: E402

ROOT = Path(os.environ.get("INSTAHOOR_ROOT", r"C:\Instahoor"))
MODELS_DIR = HERE / "models"
SETTINGS_FILE = HERE / "settings.json"
LOGIN_FILE = HERE / "login.json"
LOG_FILE = HERE / "reelmaker.log"

DEFAULTS = {
    "width": 1080, "height": 1920, "fps": 30,
    "seconds_per_photo": 3.2,       # each photo's clip
    "single_photo_seconds": 7.0,    # a reel made from one photo
    "crossfade_seconds": 0.5,
    "depth_strength": 0.18,         # how much the scene pops in 3D. 0 = flat Ken Burns. Keep it under 0.3
    "motion": 1.0,                  # how far the camera travels. 0.5 = calmer, 1.5 = livelier
    "engine": "auto",               # eevee (fast, GPU) or cycles. Setup picks one
    "samples": 16,
    "title_case": "lower",          # lower | as_is
    "show_title_seconds": 3.0,
    "handles": {"mara": "@mara.vance42"},
    "show_tag": False,              # true = show "@handle · AI-generated" in the corner (Instagram's AI label is on every post anyway)
    "ai_label": "AI-generated",
    "music_volume": 0.8,
    "variants": 3,                  # versions made of each reel; you pick the best one in the Model Hub
    "stock_reels": 8,               # ready-made reels kept waiting per model (made from her portfolio, also offline). 0 = off
    "stock_per_run": 3,             # at most this many new ready-made reels per run, so a run stays short
    "supabase_url": "https://kzvkqrstxahhdygsxssn.supabase.co",
    "supabase_key": "sb_publishable_ybg370Q3v-6VJCBVOqnT7w_GiuT_iBJ",  # public browser key; the login decides access
}


# ---------------------------------------------------------------- small helpers

def log(msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M}  {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def settings():
    s = json.loads(json.dumps(DEFAULTS))
    if SETTINGS_FILE.exists():
        try:
            s.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
        except ValueError as e:
            log(f"settings.json has a typo, using defaults ({e})")
    return s


def save_setting(key, value):
    cur = {}
    if SETTINGS_FILE.exists():
        try:
            cur = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except ValueError:
            pass
    cur[key] = value
    SETTINGS_FILE.write_text(json.dumps(cur, indent=2), encoding="utf-8")


def model_folder(model):
    """C:\\Instahoor\\Portfolios\\<Model>, matched without caring about capitals."""
    base = ROOT / "Portfolios"
    if base.exists():
        for d in base.iterdir():
            if d.is_dir() and d.name.lower() == model.lower():
                return d
    return base / model.capitalize()


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "reel").lower()).strip("-")[:40] or "reel"


# ---------------------------------------------------------------- photo analysis (depth + faces)

_cv2 = None
_depth_sess = None


def cv2():
    global _cv2
    if _cv2 is None:
        import cv2 as c
        _cv2 = c
    return _cv2


def load_photo(path, max_side=2400):
    """Read a photo the right way up (phone photos store rotation separately) and cap its size."""
    c = cv2()
    img = c.imdecode(np.fromfile(str(path), dtype=np.uint8), c.IMREAD_COLOR)  # applies EXIF rotation
    if img is None:
        raise RuntimeError(f"Can't read {path}")
    h, w = img.shape[:2]
    if max(h, w) > max_side:
        k = max_side / max(h, w)
        img = c.resize(img, (round(w * k), round(h * k)), interpolation=c.INTER_AREA)
    return img


def depth(img):
    """Relative depth, 0 = far, 1 = near, same size as the photo."""
    global _depth_sess
    import onnxruntime as ort
    if _depth_sess is None:
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        prov = [p for p in ("DmlExecutionProvider", "CUDAExecutionProvider") if p in ort.get_available_providers()]
        _depth_sess = ort.InferenceSession(str(MODELS_DIR / "depth_anything_v2_small.onnx"), opts,
                                           providers=prov + ["CPUExecutionProvider"])
    c = cv2()
    h, w = img.shape[:2]
    x = c.resize(c.cvtColor(img, c.COLOR_BGR2RGB), (518, 518), interpolation=c.INTER_CUBIC).astype(np.float32) / 255
    x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    inp = _depth_sess.get_inputs()[0]
    d = _depth_sess.run(None, {inp.name: x.transpose(2, 0, 1)[None]})[0].squeeze()
    d = c.resize(d.astype(np.float32), (w, h), interpolation=c.INTER_CUBIC)
    lo, hi = np.percentile(d, 2), np.percentile(d, 98)
    return np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)


def faces(img):
    """Face boxes [(x, y, w, h)] in photo pixels."""
    c = cv2()
    h, w = img.shape[:2]
    k = min(1.0, 1280 / max(h, w))
    small = c.resize(img, (round(w * k), round(h * k))) if k < 1 else img
    det = c.FaceDetectorYN.create(str(MODELS_DIR / "face_detection_yunet.onnx"), "",
                                  (small.shape[1], small.shape[0]), 0.6, 0.3, 50)
    _, found = det.detect(small)
    out = []
    for f in (found if found is not None else []):
        x, y, fw, fh = (float(v) / k for v in f[:4])
        if fw * fh > (w * h) * 0.0004:  # ignore tiny background faces
            out.append((x, y, fw, fh))
    return out


def relief(img, strength):
    """Depth map ready for 3D: soft edges, and every face flattened into a rigid card."""
    c = cv2()
    h, w = img.shape[:2]
    d = depth(img)
    # Grow near things slightly so stretching lands on the background, not on her outline; then soften.
    k = max(3, int(w * 0.012) | 1)
    d = c.dilate(d, c.getStructuringElement(c.MORPH_ELLIPSE, (k, k)))
    d = c.GaussianBlur(d, (0, 0), w * 0.008)
    found = faces(img)
    for (x, y, fw, fh) in found:
        cx, cy = x + fw / 2, y + fh / 2
        core = d[int(max(0, y)):int(min(h, y + fh)), int(max(0, x)):int(min(w, x + fw))]
        flat = float(np.median(core)) if core.size else float(d[int(min(h - 1, cy)), int(min(w - 1, cx))])
        mask = np.zeros((h, w), np.float32)
        # head, hair and neck: wider and taller than the detector's box
        c.ellipse(mask, (int(cx), int(cy - fh * 0.1)), (int(fw * 0.95), int(fh * 1.2)), 0, 0, 360, 1.0, -1)
        mask = c.GaussianBlur(mask, (0, 0), fw * 0.15)
        inner = np.zeros((h, w), np.float32)
        c.ellipse(inner, (int(cx), int(cy - fh * 0.1)), (int(fw * 0.75), int(fh * 1.0)), 0, 0, 360, 1.0, -1)
        mask = np.maximum(mask, inner)  # the face itself is 100% flat
        d = d * (1 - mask) + flat * mask
    if not found:
        strength *= 0.5  # no face found (back view, far shot): stay extra gentle
    elif max(fw * fh for (_, _, fw, fh) in found) > w * h * 0.08:
        strength *= 0.6  # close-up portrait: little to gain, keep it calm
    return d, found, strength


# ---------------------------------------------------------------- Blender: one clip per photo

MOVES = ["orbit", "push_in", "drift", "pull_out", "rise"]
D = 4.0       # camera distance to the photo
H = 2.0       # photo height in scene units
SENSOR = 24.0


def _clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _engine_id(name):
    if name == "cycles":
        return "CYCLES"
    ids = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    return "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in ids else "BLENDER_EEVEE"


def _render_setup(sc, cfg):
    r = sc.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = cfg["width"], cfg["height"], 100
    r.fps = cfg["fps"]
    r.engine = _engine_id(cfg["engine"])
    if r.engine == "CYCLES":
        cy = sc.cycles
        cy.samples = cfg["samples"]
        cy.use_denoising = False
        cy.max_bounces = 0
        try:  # use the NVIDIA card when there is one
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for kind in ("OPTIX", "CUDA"):
                try:
                    prefs.compute_device_type = kind
                    prefs.get_devices()
                    if any(dv.type == kind for dv in prefs.devices):
                        for dv in prefs.devices:
                            dv.use = dv.type == kind
                        cy.device = "GPU"
                        break
                except TypeError:
                    continue
        except Exception:
            pass
    else:
        try:
            sc.eevee.taa_render_samples = cfg["samples"]
        except AttributeError:
            pass
    try:  # show the photo's colors exactly as they are
        sc.view_settings.view_transform = "Standard"
        sc.view_settings.look = "None"
    except TypeError:
        pass
    sc.view_settings.exposure = 0
    sc.view_settings.gamma = 1


def _photo_material(name, path, emission=1.0):
    img = bpy.data.images.load(str(path))
    img.colorspace_settings.name = "sRGB"
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Cubic"
    tex.extension = "EXTEND"
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = emission
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def _grid(name, W, depth_map, strength, cam_xy, cols=220):
    """A mesh of the photo pushed toward the camera by depth. Each point is pulled toward the camera's
    line of sight by exactly the amount that keeps frame 1 identical to the photo (no distortion at rest)."""
    c = cv2()
    rows = max(2, round(cols * H / W))
    dm = c.resize(depth_map, (cols, rows), interpolation=c.INTER_AREA)
    us, vs = np.meshgrid(np.linspace(0, 1, cols), np.linspace(0, 1, rows))
    x = (us - 0.5) * W
    y = (0.5 - vs) * H
    dz = dm * strength * D
    k = (D - dz) / D
    x = cam_xy[0] + (x - cam_xy[0]) * k
    y = cam_xy[1] + (y - cam_xy[1]) * k
    verts = np.stack([x, y, dz], -1).reshape(-1, 3)
    idx = np.arange(rows * cols).reshape(rows, cols)
    quads = np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], -1).reshape(-1, 4)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.astype(np.float32).ravel())
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.astype(np.int32).ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", (np.arange(len(quads)) * 4).astype(np.int32))
    try:
        me.polygons.foreach_set("loop_total", np.full(len(quads), 4, np.int32))
    except (AttributeError, TypeError, RuntimeError):
        pass  # newer Blender works loop_total out by itself
    uv = me.uv_layers.new(name="UV")
    uvs = np.stack([us, 1 - vs], -1).reshape(-1, 2)[quads.ravel()]
    uv.data.foreach_set("uv", uvs.astype(np.float32).ravel())
    me.update()
    me.validate()
    return me


def _fits(W, x, y, z, lens, aspect):
    """Does the camera only see the photo (not past its edges) at this position?"""
    hh = z * SENSOR / lens / 2
    hw = hh * aspect
    return abs(x) + hw <= W / 2 + 1e-6 and abs(y) + hh <= H / 2 + 1e-6


def clip_scene(i, photo_path, cfg, move, frames, work):
    img = load_photo(photo_path)
    h, w = img.shape[:2]
    W = H * w / h
    aspect = cfg["width"] / cfg["height"]
    d, found, strength = relief(img, cfg["depth_strength"])
    norm = work / f"photo{i}.png"
    cv2().imwrite(str(norm), img)

    # Base framing: fill 9:16 with a little extra room so the camera can move without showing an edge.
    over = 1.10
    vh = H / over if W / H >= aspect else (W / over) / aspect
    vw = vh * aspect
    if found:  # center on the biggest face, eyes a bit above the middle
        fx, fy, fw, fh = max(found, key=lambda f: f[2] * f[3])
        tx = ((fx + fw / 2) / w - 0.5) * W
        ty = (0.5 - (fy + fh / 2) / h) * H - 0.12 * vh
    else:
        tx, ty = 0.0, 0.05 * vh
    cx = max(-(W - vw) / 2, min((W - vw) / 2, tx))
    cy = max(-(H - vh) / 2, min((H - vh) / 2, ty))
    lens = D * SENSOR / vh

    sc = bpy.data.scenes.new(f"clip{i}")
    _render_setup(sc, cfg)
    sc.frame_start, sc.frame_end = 1, frames
    world = bpy.data.worlds.new(f"w{i}")
    world.color = (0, 0, 0)
    sc.world = world

    # Soft, blurred copy far behind: if a move ever peeks past the photo's edge, this is what shows.
    blur = cv2().GaussianBlur(img, (0, 0), w * 0.03)
    bpath = work / f"photo{i}-back.jpg"
    cv2().imwrite(str(bpath), (blur * 0.85).astype(np.uint8))
    bme = _grid(f"back{i}", W, np.zeros((8, 8), np.float32), 0, (cx, cy), cols=8)
    back = bpy.data.objects.new(f"back{i}", bme)
    back.data.materials.append(_photo_material(f"backmat{i}", bpath))
    back.scale = (1.6, 1.6, 1)
    back.location = (cx * -0.6, cy * -0.6, -0.5 * D)
    sc.collection.objects.link(back)

    me = _grid(f"photo{i}", W, d, strength, (cx, cy))
    ob = bpy.data.objects.new(f"photo{i}", me)
    ob.data.materials.append(_photo_material(f"mat{i}", norm))
    sc.collection.objects.link(ob)

    cam_data = bpy.data.cameras.new(f"cam{i}")
    cam_data.sensor_fit = "VERTICAL"
    cam_data.sensor_height = SENSOR
    cam_data.lens = lens
    cam_data.clip_start, cam_data.clip_end = 0.01, 100
    cam = bpy.data.objects.new(f"cam{i}", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam

    # The move. Amounts are a share of the visible height, scaled by the "motion" setting.
    m = cfg["motion"] * (frames / (cfg["fps"] * 3.2)) ** 0.5
    face_z = float(np.median(d)) * strength * D
    if found:
        fx, fy, fw, fh = max(found, key=lambda f: f[2] * f[3])
        face_z = float(d[int(min(h - 1, fy + fh / 2)), int(min(w - 1, fx + fw / 2))]) * strength * D
    side = random.choice([-1, 1])
    if move == "orbit":       # slide sideways while keeping her in the same spot: the background glides
        a = (cx - side * 0.05 * vh * m, cy, D * 0.97)
        b = (cx + side * 0.05 * vh * m, cy, D * 0.97)
        aim_a = aim_b = (cx, cy, face_z)
    elif move == "push_in":
        a, b = (cx, cy, D), (cx + side * 0.01 * vh * m, cy + 0.01 * vh * m, D * (1 - 0.10 * m))
        aim_a, aim_b = (a[0], a[1], 0), (b[0], b[1], 0)
    elif move == "pull_out":
        a, b = (cx, cy + 0.01 * vh * m, D * (1 - 0.10 * m)), (cx, cy, D)
        aim_a, aim_b = (a[0], a[1], 0), (b[0], b[1], 0)
    elif move == "rise":
        a, b = (cx, cy - 0.03 * vh * m, D * 0.95), (cx, cy + 0.03 * vh * m, D * 0.95)
        aim_a, aim_b = (a[0], a[1], 0), (b[0], b[1], 0)
    else:  # drift
        a, b = (cx - side * 0.035 * vh * m, cy, D * 0.94), (cx + side * 0.035 * vh * m, cy, D * 0.94)
        aim_a, aim_b = (a[0], a[1], 0), (b[0], b[1], 0)

    # Keep both ends of the move inside the photo; shrink the move until they are.
    for _ in range(12):
        if all(_fits(W, p[0], p[1], p[2] - min(face_z, 0.3), lens, aspect) for p in (a, b)):
            break
        a = tuple(c0 + (c1 - c0) * 0.25 for c0, c1 in zip(a, (cx, cy, D * 0.93)))
        b = tuple(c0 + (c1 - c0) * 0.25 for c0, c1 in zip(b, (cx, cy, D * 0.93)))
        aim_a = (a[0], a[1], aim_a[2]) if move != "orbit" else aim_a
        aim_b = (b[0], b[1], aim_b[2]) if move != "orbit" else aim_b

    # Bake the move frame by frame (slow in, slow out). Aiming is computed here, not with a
    # constraint, so every frame renders exactly the same in any Blender version.
    from mathutils import Matrix, Vector
    for f in range(1, frames + 1):
        t = (f - 1) / max(1, frames - 1)
        e = 0.5 - 0.5 * math.cos(math.pi * t)
        pos = Vector([p0 + (p1 - p0) * e for p0, p1 in zip(a, b)])
        aim = Vector([q0 + (q1 - q0) * e for q0, q1 in zip(aim_a, aim_b)])
        cam.location = pos
        cam.rotation_mode = "QUATERNION"
        fwd = (aim - pos).normalized()            # look at the aim point with the horizon kept level
        right = fwd.cross(Vector((0, 1, 0))).normalized()
        up = right.cross(fwd)
        cam.rotation_quaternion = Matrix((right, up, -fwd)).transposed().to_quaternion()
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_quaternion", frame=f)
    return sc, len(found)


# ---------------------------------------------------------------- Blender: put the reel together

def _font(bold=True):
    for p in ([r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"] if bold else
              [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]):
        if os.path.exists(p):
            return bpy.data.fonts.load(p)
    return None


def _strips(sc):
    ed = sc.sequence_editor or sc.sequence_editor_create()
    return ed.strips if hasattr(ed, "strips") else ed.sequences


def _effect(strips, name, kind, channel, start, length, **inputs):
    try:
        return strips.new_effect(name=name, type=kind, channel=channel, frame_start=start, length=length, **inputs)
    except TypeError:  # Blender 4.x
        return strips.new_effect(name=name, type=kind, channel=channel, frame_start=start,
                                 frame_end=start + length, **inputs)


def _text(strips, name, text, channel, start, length, size, loc, bold=True, alpha=1.0, align="CENTER"):
    t = _effect(strips, name, "TEXT", channel, start, length)
    t.text = text
    t.font_size = size
    t.location = loc
    try:
        t.anchor_x, t.anchor_y = align, "CENTER"
        t.alignment_x = align
    except (AttributeError, TypeError):
        t.align_x = align
    t.color = (1, 1, 1, alpha)
    t.use_shadow = True
    t.shadow_color = (0, 0, 0, 0.55)
    for k, v in (("shadow_blur", 0.3), ("shadow_offset", 0.04)):
        if hasattr(t, k):
            setattr(t, k, v)
    t.wrap_width = 0.86
    f = _font(bold)
    if f:
        t.font = f
    t.blend_type = "ALPHA_OVER"
    return t


# Moods: words in a reel's title, caption and scenes pick the mood; words in a song's file name say which
# mood it fits. A folder named after a mood (C:\\Instahoor\\Music\\cozy) also works.
MOODS = {
    "cozy":   (["cafe", "coffee", "matcha", "latte", "morning", "home", "rain", "book", "window", "cozy", "bed", "tea", "slow"],
               ["lofi", "lo-fi", "lamp", "rainy", "cozy", "acoustic", "piano", "chill-lofi"]),
    "golden": (["golden", "sunset", "beach", "sea", "ocean", "summer", "sintra", "trip", "travel", "weekend", "coast", "view"],
               ["golden", "lounge", "bossa", "beach", "summer", "sunset"]),
    "upbeat": (["market", "tram", "outfit", "ways", "thrift", "haul", "street", "city", "walk", "ready", "style", "shopping"],
               ["indie", "pop", "vlog", "upbeat", "happy", "summer-vibe"]),
    "night":  (["night", "dinner", "bar", "party", "evening", "date", "dressed", "out"],
               ["deep-house", "house", "luxury", "night", "lounge"]),
}


def reel_mood(text):
    t = (text or "").lower()
    scores = {m: sum(t.count(w) for w in words) for m, (words, _) in MOODS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] else "upbeat"


def pick_music(model, text=""):
    folders = [model_folder(model) / "Music", ROOT / "Music"]
    songs = [p for f in folders if f.exists() for p in f.rglob("*")
             if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg", ".flac")]
    if not songs:
        return None
    mood = reel_mood(text)
    tags = MOODS[mood][1]
    fits = [p for p in songs if p.parent.name.lower() == mood or any(t in p.stem.lower() for t in tags)]
    pool = fits or songs
    last = HERE / "last-song.txt"
    prev = last.read_text(encoding="utf-8").strip() if last.exists() else ""
    choice = random.choice([p for p in pool if str(p) != prev] or pool)
    last.write_text(str(choice), encoding="utf-8")
    log(f"Mood '{mood}': {choice.name}")
    return choice


def make_reel(photos, out, model="mara", title="", music=None, cfg=None, preview=False, mood_text=""):
    cfg = dict(cfg or settings())
    if preview:  # quick look: small and fast
        cfg.update(width=cfg["width"] // 3, height=cfg["height"] // 3, samples=4)
    photos = [Path(p) for p in photos][:8]
    if not photos:
        raise RuntimeError("No photos given")
    t0 = time.time()
    _clear()
    random.seed(str(out))
    fps = cfg["fps"]
    secs = cfg["single_photo_seconds"] if len(photos) == 1 else cfg["seconds_per_photo"]
    frames = round(secs * fps)
    xf = 0 if len(photos) == 1 else round(cfg["crossfade_seconds"] * fps)
    work = Path(tempfile.mkdtemp(prefix="reel-"))
    moves = MOVES[:]
    random.shuffle(moves)

    master = bpy.data.scenes.new("Reel")
    master.render.fps = fps
    master.render.resolution_x, master.render.resolution_y = cfg["width"], cfg["height"]
    master.render.resolution_percentage = 100
    try:  # the finished video keeps the photos' exact colors too
        master.view_settings.view_transform = "Standard"
        master.view_settings.look = "None"
    except TypeError:
        pass
    strips = _strips(master)
    prev, start, faces_found = None, 1, 0
    for i, p in enumerate(photos):
        sc, nf = clip_scene(i, p, cfg, moves[i % len(moves)], frames, work)
        faces_found += nf
        s = strips.new_scene(name=f"clip{i}", scene=sc, channel=1 + i % 2, frame_start=start)
        if prev is not None:
            _effect(strips, f"fade{i}", "CROSS", 3 + i % 2, start, xf, input1=prev, input2=s)
        prev = s
        start += frames - xf
    total = start + xf - 1

    who = cfg["handles"].get(model, "@" + model)
    label = f"{who} · {cfg['ai_label']}" if cfg.get("ai_label") else who
    if cfg.get("show_tag"):
        _text(strips, "tag", label, 8, 1, total, max(24, cfg["width"] // 34), (0.06, 0.885), bold=False,
              alpha=0.9, align="LEFT")
    if title:
        hook = title.lower() if cfg["title_case"] == "lower" else title
        _text(strips, "title", hook, 9, 1, min(total, round(cfg["show_title_seconds"] * fps)),
              max(36, cfg["width"] // 14), (0.5, 0.80))

    music = music or pick_music(model, f"{title} {mood_text}")
    if music:
        snd = strips.new_sound(name="music", filepath=str(music), channel=10, frame_start=1)
        if snd.frame_final_end > total + 1:
            snd.frame_final_end = total + 1
        vol = cfg["music_volume"]
        for f, v in ((1, 0.0), (round(0.3 * fps), vol), (max(2, total - fps), vol), (total, 0.0)):
            snd.volume = v
            snd.keyframe_insert("volume", frame=f)

    master.frame_start, master.frame_end = 1, total
    r = master.render
    r.use_sequencer = True
    try:
        r.image_settings.media_type = "VIDEO"
    except (AttributeError, TypeError):
        pass
    r.image_settings.file_format = "FFMPEG"
    ff = r.ffmpeg
    ff.format, ff.codec = "MPEG4", "H264"
    ff.constant_rate_factor, ff.ffmpeg_preset = "HIGH", "GOOD"
    ff.gopsize = fps
    ff.audio_codec = "AAC" if music else "NONE"
    ff.audio_channels, ff.audio_mixrate, ff.audio_bitrate = "STEREO", 48000, 192
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    r.filepath = str(out)
    r.use_file_extension = False
    bpy.context.window_manager.windows.update() if bpy.context.window_manager.windows else None
    if bpy.context.window:
        bpy.context.window.scene = master
    bpy.ops.render.render(animation=True, scene=master.name)
    shutil.rmtree(work, ignore_errors=True)
    if not out.exists() or out.stat().st_size < 10000:
        raise RuntimeError("Blender finished but the video file is missing")
    log(f"Made {out} ({len(photos)} photo(s), {total / fps:.1f}s, {faces_found} face(s) kept rigid, "
        f"{'music: ' + Path(music).name if music else 'no music'}, {time.time() - t0:.0f}s)")
    return out


# ---------------------------------------------------------------- pipeline: posts waiting for a laptop reel

class Supabase:
    def __init__(self, cfg):
        self.url, self.key = cfg["supabase_url"].rstrip("/"), cfg["supabase_key"]
        self.token = None

    def _req(self, method, path, body=None, headers=None, raw=None, timeout=60):
        h = {"apikey": self.key, "Content-Type": "application/json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        h.update(headers or {})
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=h)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read()
        return json.loads(txt) if txt else None

    def login(self):
        """Use the saved sign-in (set up by "Sign in for reels.bat"). The password is never stored."""
        if not LOGIN_FILE.exists():
            raise RuntimeError('Not signed in yet: double-click "Sign in for reels.bat" once.')
        saved = json.loads(LOGIN_FILE.read_text(encoding="utf-8"))
        try:
            s = self._req("POST", "/auth/v1/token?grant_type=refresh_token", {"refresh_token": saved["refresh_token"]})
        except urllib.error.HTTPError as e:
            if e.code in (400, 401):
                raise RuntimeError('Sign-in expired: double-click "Sign in for reels.bat" again.')
            raise
        self.token = s["access_token"]
        LOGIN_FILE.write_text(json.dumps({"refresh_token": s["refresh_token"],
                                          "email": saved.get("email")}), encoding="utf-8")

    def waiting_reels(self):
        q = ("/rest/v1/posts?select=id,persona,title,caption,shots,status,media_urls,video,scheduled_at"
             "&format=eq.reel&status=in.(generated,qa_failed,ready,approved)&order=scheduled_at&limit=20")
        rows = self._req("GET", q) or []
        out = []
        for r in rows:
            v = r.get("video") or {}
            if (v.get("engine") or "local") != "local":
                continue  # a Veo reel: the cloud makes it
            if any(u.lower().split("?")[0].endswith(".mp4") for u in r.get("media_urls") or []):
                continue  # already has its video
            if not any(re.search(r"\.(jpe?g|png|webp)(\?|$)", u, re.I) for u in r.get("media_urls") or []):
                continue  # stills not made yet
            out.append(r)
        return out

    def upload(self, path, file):
        self._req("POST", f"/storage/v1/object/media/{path}", raw=Path(file).read_bytes(),
                  headers={"Content-Type": "video/mp4", "x-upsert": "true"}, timeout=600)
        return f"{self.url}/storage/v1/object/public/media/{path}"

    def attach(self, post, urls):
        """The first version goes on the post; all versions are listed so you can switch in the Model Hub."""
        v = dict(post.get("video") or {})
        v.update(engine="local", made_on="laptop", variants=urls, chosen=urls[0],
                 made_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
        stills = [u for u in post["media_urls"] if not u.lower().split("?")[0].endswith(".mp4")]
        fields = {"media_urls": [urls[0]] + stills, "video": v, "error": None}
        if post["status"] == "generated":
            fields["status"] = "ready"
        self._req("PATCH", f"/rest/v1/posts?id=eq.{post['id']}", fields, headers={"Prefer": "return=minimal"})


CHECKIN = {}


def checkin(sb, **info):
    """Tell the hub this laptop is alive: a tiny JSON file the hub's Today page reads. Never fails a run."""
    tools = ROOT / "Tools"
    CHECKIN.update(info)
    body = {"checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    try:
        st = json.loads((tools / "sync-state.json").read_text(encoding="utf-8-sig"))
        body["tools_version"] = (st.get("commit") or "")[:7]
    except (OSError, ValueError):
        pass
    try:
        lines = (tools / "sync.log").read_text(encoding="utf-8", errors="replace").strip().splitlines()
        body["last_sync"] = next((x for x in reversed(lines) if "Checked " in x), "")[:200]
        body["problems"] = [x.strip() for x in (tools / "problems.txt").read_text(
            encoding="utf-8", errors="replace").splitlines() if x.strip()] if (tools / "problems.txt").exists() else []
    except OSError:
        pass
    body.update(CHECKIN)
    try:
        sb._req("POST", "/storage/v1/object/media/_system/laptop.json", raw=json.dumps(body).encode(),
                headers={"Content-Type": "application/json", "x-upsert": "true", "cache-control": "no-cache"})
    except Exception as e:  # noqa: BLE001  (a missed check-in only shows as "last seen" in the hub)
        log(f"Could not check in with the hub ({e})")


def download(url, dest):
    with urllib.request.urlopen(url, timeout=120) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)
    return dest


def run_queue(cfg):
    sb = Supabase(cfg)
    try:
        sb.login()
        posts = sb.waiting_reels()
    except (urllib.error.URLError, OSError) as e:
        log(f"Pipeline not reachable right now ({e}); will try again next time.")
        return 0
    if not posts:
        checkin(sb, reels_waiting=0, reels_made=0)
        return 0  # nothing to do: stay quiet (this runs twice a day)
    checkin(sb, reels_waiting=len(posts), reels_made=0)
    made = 0
    for post in posts:
        model = post["persona"]
        when = post["scheduled_at"][:10]
        name = f"{when} {slug(post.get('title'))}"
        dl = Path(tempfile.mkdtemp(prefix="stills-"))
        try:
            stills = [download(u, dl / f"{i}.jpg") for i, u in enumerate(post["media_urls"])
                      if re.search(r"\.(jpe?g|png|webp)(\?|$)", u, re.I)]
            urls = []
            for k in range(max(1, int(cfg.get("variants", 3)))):
                # Each version differs: photo order, pace, depth, camera moves and song.
                vcfg = dict(cfg, seconds_per_photo=cfg["seconds_per_photo"] * (1.0, 0.85, 1.15)[k % 3],
                            depth_strength=cfg["depth_strength"] * (1.0, 0.8, 1.2)[k % 3])
                order = stills[k % len(stills):] + stills[:k % len(stills)]
                out = model_folder(model) / "Reels" / f"{name} v{k + 1}.mp4"
                scenes = " ".join(sh.get("scene", "") for sh in post.get("shots") or [])
                make_reel(order, out, model=model, title=post.get("title") or "", cfg=vcfg,
                          mood_text=f"{post.get('caption') or ''} {scenes}")
                urls.append(sb.upload(f"{model}/{post['id']}/reel-{k + 1}.mp4", out))
            sb.attach(post, urls)
            log(f"Attached to post '{post.get('title')}' ({when})")
            made += 1
        except Exception as e:
            log(f"Could not make '{post.get('title')}': {e}")
            traceback.print_exc()
        finally:
            shutil.rmtree(dl, ignore_errors=True)
    checkin(sb, reels_waiting=len(posts) - made, reels_made=made)
    return made


def run_inbox(cfg):
    """C:\\Instahoor\\Reels\\Inbox\\<any name>\\ with photos (+ optional title.txt, model.txt, a song)."""
    inbox, done = ROOT / "Reels" / "Inbox", ROOT / "Reels" / "Done"
    inbox.mkdir(parents=True, exist_ok=True)
    made = 0
    for folder in sorted(p for p in inbox.iterdir() if p.is_dir()):
        photos = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
        if not photos:
            continue
        read = lambda n: (folder / n).read_text(encoding="utf-8").strip() if (folder / n).exists() else ""
        model = read("model.txt") or "mara"
        song = next((p for p in folder.iterdir() if p.suffix.lower() in (".mp3", ".wav", ".m4a")), None)
        try:
            make_reel(photos, done / f"{folder.name}.mp4", model=model, title=read("title.txt"), music=song, cfg=cfg)
            dest = done / "photos" / folder.name
            if dest.exists():
                shutil.rmtree(dest)
            shutil.move(str(folder), str(dest))
            made += 1
        except Exception as e:
            log(f"Could not make {folder.name}: {e}")
            traceback.print_exc()
    return made


# ---------------------------------------------------------------- ready-made reels from her portfolio (no internet needed)
# The laptop keeps a few reels made from the portfolio photos already on it (C:\Instahoor\Portfolios\<Model>\Pictures),
# so there is always a stock of reels, also while the internet is down. They wait in
# C:\Instahoor\Portfolios\<Model>\Reels\Stock (list: stock.json) and go up to the Model Hub
# (media/<model>/stock/) as soon as it is reachable. In the hub (Review > Ready-made) you watch them and
# put the best one on one of her planned reel posts: that post then needs no new AI images, so it costs $0.

# Every model's portfolio has the same lifestyle shots; their mood picks the music and which photos go together.
PHOTO_MOODS = {"golden-hour": "golden", "beach": "golden", "overcast": "golden", "window-light": "cozy",
               "morning-home": "cozy", "winter": "cozy", "night": "night", "dressed-up": "night",
               "tram": "upbeat", "market": "upbeat", "active": "upbeat"}


def photo_mood(path, scene):
    return PHOTO_MOODS.get(Path(path).stem) or reel_mood(scene)


def stock_models():
    """Model folders that have portfolio photos and their portfolio.json (it says which photos are studio shots)."""
    base = ROOT / "Portfolios"
    if not base.exists():
        return []
    return [d for d in sorted(base.iterdir())
            if d.is_dir() and (d / "Pictures").exists() and (d / "Portfolio" / "portfolio.json").exists()]


def portfolio_scenes(mdir, cfg):
    """{photo: what it shows} for her approved lifestyle photos. Studio shots on grey are left out."""
    try:
        meta = json.loads((mdir / "Portfolio" / "portfolio.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    ok = ("ok", "review") if cfg.get("stock_use_review_photos") else ("ok",)
    out = {}
    for f in sorted((mdir / "Pictures").glob("*.jpg")):
        m = meta.get(f.stem)
        prompt = (m or {}).get("prompt") or ""
        if not m or m.get("status") not in ok or "studio" in prompt.lower():
            continue
        scene = re.search(r"clearly an adult\.(.*?)(Style:|$)", prompt, re.S)
        out[f] = (f.stem.replace("-", " ") + ". " + (scene.group(1) if scene else "")).strip()
    return out


def stock_list(mdir):
    f = mdir / "Reels" / "Stock" / "stock.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"reels": []}


def stock_save(mdir, man):
    f = mdir / "Reels" / "Stock" / "stock.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(man, indent=2), encoding="utf-8")
    os.replace(tmp, f)


def stock_waiting(mdir, man):
    """Ready-made reels nobody has used or hidden yet (these count toward the stock)."""
    return [r for r in man["reels"] if not r.get("used_by") and not r.get("hidden")
            and (mdir / "Reels" / "Stock" / r["file"]).exists()]


def stock_pick(scenes, man):
    """Next photos: mostly 3 photos of the same mood, sometimes one photo on its own; never a set made before;
    photos used least so far come first."""
    from itertools import combinations
    by_stem = {f.stem: f for f in scenes}
    mood = {f.stem: photo_mood(f, t) for f, t in scenes.items()}
    done = {frozenset(r["photos"]) for r in man["reels"]}
    used = {}
    for r in man["reels"]:
        for s in r["photos"]:
            used[s] = used.get(s, 0) + 1
    trios = sum(len(r["photos"]) > 1 for r in man["reels"])
    singles = len(man["reels"]) - trios
    def options(k):
        return [c for c in combinations(sorted(by_stem), k) if frozenset(c) not in done]
    kinds = [3, 1] if len(by_stem) >= 3 and trios < 2 * singles + 2 else [1, 3]
    for k in kinds:
        opts = options(k) if (k == 1 or len(by_stem) >= 3) else []
        if opts:
            def score(c):  # least-used photos, and photos of one mood (fewer moods mixed is better)
                return sum(used.get(s, 0) for s in c) + 1.5 * (len({mood[s] for s in c}) - 1) + random.random()
            c = list(min(opts, key=score))
            random.shuffle(c)
            return [by_stem[s] for s in c]
    return None


def make_stock(cfg):
    """Fill each model's stock of ready-made reels, a few per run. Needs no internet."""
    target, budget = int(cfg.get("stock_reels", 8)), int(cfg.get("stock_per_run", 3))
    if target <= 0 or budget <= 0:
        return 0
    models = []
    for mdir in stock_models():
        scenes = portfolio_scenes(mdir, cfg)
        if scenes:
            models.append([mdir, scenes, stock_list(mdir)])
    made = 0
    while made < budget and models:
        for item in list(models):
            mdir, scenes, man = item
            pick = stock_pick(scenes, man) if len(stock_waiting(mdir, man)) < target else None
            if not pick:
                models.remove(item)
                continue
            model = mdir.name.lower()
            stems = [p.stem for p in pick]
            name = f"{dt.datetime.now():%Y-%m-%d %H%M} {' + '.join(stems)}"
            out = mdir / "Reels" / "Stock" / f"{name}.mp4"
            moods = [photo_mood(p, scenes[p]) for p in pick]
            mood = max(set(moods), key=moods.count)
            try:
                make_reel(pick, out, model=model, title="", cfg=cfg, mood_text=mood)
            except Exception as e:  # noqa: BLE001  (one bad photo must not stop the run)
                log(f"Could not make a ready-made reel for {mdir.name} ({' + '.join(stems)}): {e}")
                traceback.print_exc()
                models.remove(item)
                continue
            man["reels"].append({"name": name, "file": out.name, "photos": stems,
                                 "mood": mood,
                                 "made_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                 "url": None, "used_by": None, "hidden": False})
            stock_save(mdir, man)
            made += 1
            log(f"Ready-made reel for {mdir.name}: {out.name} ({len(stock_waiting(mdir, man))} waiting)")
            if made >= budget:
                break
    return made


def stock_key(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def sync_stock(cfg, sb=None):
    """Upload ready-made reels to the Model Hub and learn which ones were used or hidden there.
    Quietly does nothing while the internet (or the hub) is not reachable: they go up next time."""
    models = [d for d in stock_models() if stock_list(d)["reels"]]
    if not models:
        return
    if sb is None or not sb.token:
        sb = Supabase(cfg)
        try:
            sb.login()
        except (urllib.error.URLError, OSError):
            log("Ready-made reels stay on the laptop for now (no internet); they go up to the hub next time.")
            return
    counts = {}
    for mdir in models:
        model, man = mdir.name.lower(), stock_list(mdir)
        try:
            posts = sb._req("GET", f"/rest/v1/posts?select=id,video&persona=eq.{model}&video->>stock=not.is.null") or []
            used = {(p.get("video") or {}).get("stock"): p["id"] for p in posts}
            try:
                hidden = set(sb._req("GET", f"/storage/v1/object/authenticated/media/{model}/stock/hidden.json?t={time.time():.0f}") or [])
            except urllib.error.HTTPError as e:
                if e.code not in (400, 404):
                    raise
                hidden = set()
            for r in man["reels"]:
                key = stock_key(r["name"])
                r["used_by"] = used.get(key) or r.get("used_by")
                r["hidden"] = key in hidden or bool(r.get("hidden"))
            stock_save(mdir, man)
            up = 0
            for r in stock_waiting(mdir, man):
                if r.get("url"):
                    continue
                r["url"] = sb.upload(f"{model}/stock/{stock_key(r['name'])}.mp4", mdir / "Reels" / "Stock" / r["file"])
                stock_save(mdir, man)
                up += 1
            index = [{"key": stock_key(r["name"]), "url": r["url"], "photos": r["photos"], "mood": r.get("mood"),
                      "made_at": r.get("made_at")} for r in stock_waiting(mdir, man) if r.get("url")]
            sb._req("POST", f"/storage/v1/object/media/{model}/stock/index.json", raw=json.dumps(index).encode(),
                    headers={"Content-Type": "application/json", "x-upsert": "true", "cache-control": "no-cache"})
            counts[model] = len(index)
            if up:
                log(f"Uploaded {up} ready-made reel(s) for {mdir.name} to the hub ({len(index)} waiting there).")
        except (urllib.error.URLError, OSError) as e:
            log(f"Could not upload ready-made reels for {mdir.name} right now ({e}); trying again next time.")
    if counts:
        checkin(sb, stock_ready=counts)


def probe():
    """Render one tiny frame with Eevee; setup only saves 'eevee' if this process survives."""
    _clear()
    sc = bpy.context.scene
    sc.render.engine = _engine_id("eevee")
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.render.resolution_x = sc.render.resolution_y = 32
    sc.render.filepath = str(Path(tempfile.gettempdir()) / "reel-probe.png")
    bpy.ops.render.render(write_still=True)
    print("PROBE_OK")


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="reelmaker")
    ap.add_argument("command", choices=["make", "queue", "inbox", "stock", "probe", "auto"])
    ap.add_argument("photos", nargs="*")
    ap.add_argument("--model", default="mara")
    ap.add_argument("--title", default="")
    ap.add_argument("--out")
    ap.add_argument("--music")
    ap.add_argument("--preview", action="store_true")
    a = ap.parse_args(argv)
    cfg = settings()
    if cfg["engine"] == "auto":
        cfg["engine"] = "cycles"
    if a.command == "probe":
        return probe()
    if a.command == "make":
        photos = [Path(p) for p in a.photos]
        out = a.out or str(model_folder(a.model) / "Reels" /
                           f"{dt.date.today()} {slug(a.title or photos[0].stem)}.mp4")
        make_reel(photos, out, model=a.model, title=a.title, music=a.music, cfg=cfg, preview=a.preview)
        return
    n, signed_out = 0, False
    if a.command in ("queue", "auto"):
        try:
            n += run_queue(cfg)
        except RuntimeError as e:  # not signed in: still make the reels that need no hub
            if a.command != "auto":
                raise
            log(f"Stopped: {e}")
            signed_out = True
    if a.command in ("inbox", "auto"):
        n += run_inbox(cfg)
    if a.command in ("stock", "auto"):
        n += make_stock(cfg)
        if not signed_out:
            sync_stock(cfg)
    if n or a.command != "auto":
        log(f"Done: {n} reel(s) made.")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    try:
        main(args)
    except Exception as e:
        log(f"Stopped: {e}")
        traceback.print_exc()
        sys.exit(1)
