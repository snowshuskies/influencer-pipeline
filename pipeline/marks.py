"""Skin marks that never change: moles, freckles, beauty marks.

Image AIs redraw skin from scratch every time, so marks drift between photos. This step fixes that
without any paid AI call:

  1. Her approved face (face.jpg) is the mark map. Every mark on it (moles, freckles, beauty marks)
     is stored as a "detail layer": how much darker each skin pixel is than the skin around it.
  2. On every new photo, a free face-mapping model (MediaPipe, runs on the CPU) finds 478 points on
     her face. Her own spots that the AI invented are smoothed away inside the skin area.
  3. The reference detail layer is warped onto the new face, triangle by triangle, following those
     points, and multiplied into the skin. So each mark lands on the same spot of her face, with the
     same shape, adjusted to the photo's light. Triangles turned away from the camera are skipped.

  python -m pipeline.run marks --file photo.jpg      -> photo.marks.jpg next to it (for a quick look)
"""
import io, os, urllib.request
from pathlib import Path
import numpy as np
from PIL import Image

MODEL_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task"
_detector = None

# MediaPipe face-mesh index groups (canonical topology).
FACE_OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176,
             149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
LEFT_EYE = [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466]
RIGHT_EYE = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
LEFT_BROW = [276, 283, 282, 295, 285, 300, 293, 334, 296, 336]
RIGHT_BROW = [46, 53, 52, 65, 55, 70, 63, 105, 66, 107]
LIPS = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]
NOSTRILS = [[79, 166, 59, 75, 60, 20, 238, 239, 241, 125, 44, 45, 220, 115, 48, 64, 98], [309, 392, 289, 305, 290, 250, 458, 459, 461, 354, 274, 275, 440, 344, 278, 294, 327]]


def _cv():
    import cv2
    return cv2


def detector():
    global _detector
    if _detector is None:
        from mediapipe.tasks.python import vision, BaseOptions
        path = Path(os.environ.get("FACE_MODEL", Path.home() / ".cache" / "face_landmarker.task"))
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(MODEL_URL, path)
        _detector = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(path)), num_faces=1))
    return _detector


def landmarks(rgb):
    """478 x 3 array in pixels (z in the same scale), or None when no face is found."""
    import mediapipe as mp
    r = detector().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
    if not r.face_landmarks:
        return None
    h, w = rgb.shape[:2]
    return np.array([[p.x * w, p.y * h, p.z * w] for p in r.face_landmarks[0]], dtype=np.float32)


def skin_mask(shape, lm, shrink=0.0):
    """Face skin only: face oval minus eyes, brows, lips and nostrils."""
    cv2 = _cv()
    m = np.zeros(shape[:2], np.uint8)
    cv2.fillPoly(m, [lm[FACE_OVAL, :2].astype(np.int32)], 255)
    iod = np.linalg.norm(lm[33, :2] - lm[263, :2])
    for grp in (LEFT_EYE, RIGHT_EYE, LEFT_BROW, RIGHT_BROW, LIPS, *NOSTRILS):
        hull = cv2.convexHull(lm[grp, :2].astype(np.int32))
        cv2.fillConvexPoly(m, hull, 0)
        cv2.polylines(m, [hull], True, 0, max(2, int(iod * 0.06)))  # margin around features
    # keep away from the hairline/jaw edge, where hair strands look like spots
    m = cv2.erode(m, np.ones((3, 3), np.uint8), iterations=max(1, int(iod * (0.04 + shrink))))
    return m


def _lum(rgb):
    return (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]).astype(np.float32) + 1.0


def detail(rgb, iod):
    """Ratio of each pixel to its local skin tone (1 = plain skin, below 1 = a darker mark)."""
    cv2 = _cv()
    L = _lum(rgb)
    k = int(iod * 0.12) | 1
    base = cv2.medianBlur(np.clip(L, 0, 255).astype(np.uint8), max(5, min(k, 255))).astype(np.float32) + 1.0
    return np.clip(L / base, 0.2, 1.5), base


def _cross(u, v):
    return float(u[0] * v[1] - u[1] * v[0])


def _triangles(lm):
    from scipy.spatial import Delaunay  # noqa
    return Delaunay(lm[:, :2]).simplices


def spots(rgb, lm, thr=0.90):
    """Dark, small, roundish blobs on the skin: moles, freckles, beauty marks. Lines (wrinkles,
    smile lines), hair strands and shadows are left out by shape and size."""
    cv2 = _cv()
    iod = float(np.linalg.norm(lm[33, :2] - lm[263, :2]))
    d, base = detail(rgb, iod)
    skin = skin_mask(rgb.shape, lm)
    m = ((d < thr) & (skin > 0)).astype(np.uint8)
    n, lbl, st, cen = cv2.connectedComponentsWithStats(m)
    amin, amax = max(2, (iod * 0.006) ** 2), (iod * 0.06) ** 2
    out = []
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if not (amin <= a <= amax) or max(w, h) > 2.6 * max(1, min(w, h)) or a < 0.35 * w * h:
            continue
        depth = float(1 - d[lbl == i].min())
        out.append({"xy": cen[i].astype(np.float32), "r": float(max(w, h)) / 2 + 1, "depth": depth, "label": i})
    return out, d, lbl


def _anchor(lm, p, tris):
    """Barycentric weights of point p in the landmark triangle that holds it."""
    for t in tris:
        a, b, c = lm[t, :2]
        M = np.array([[b[0] - a[0], c[0] - a[0]], [b[1] - a[1], c[1] - a[1]]], np.float64)
        if abs(np.linalg.det(M)) < 1e-6:
            continue
        u, v = np.linalg.solve(M, p - a)
        if u >= -1e-6 and v >= -1e-6 and u + v <= 1 + 1e-6:
            return t, np.array([1 - u - v, u, v], np.float32)
    return None, None


def mark_map(ref_rgb, ref_lm, min_depth=0.10):
    """Her established marks, each tied to the face landmarks around it, with its look (a small ratio patch)."""
    tris = _triangles(ref_lm)
    found, d, _ = spots(ref_rgb, ref_lm)
    iod = float(np.linalg.norm(ref_lm[33, :2] - ref_lm[263, :2]))
    cv2 = _cv()
    k = max(5, min(int(iod * 0.12) | 1, 255))
    rgb_ratio = np.clip((ref_rgb.astype(np.float32) + 1) / (np.dstack([cv2.medianBlur(ref_rgb[..., c].copy(), k)
                                                                       for c in range(3)]).astype(np.float32) + 1), 0.2, 1.5)
    # Only true skin marks: not hair at the hairline (strands look like dark blobs there), not lash or
    # eye-corner shadows, and nothing bigger than a mole. Each of these turned into a smear when copied.
    edge = cv2.distanceTransform((skin_mask(ref_rgb.shape, ref_lm) > 0).astype(np.uint8), cv2.DIST_L2, 5)
    eyes = ref_lm[LEFT_EYE + RIGHT_EYE, :2]
    marks = []
    for s in found:
        x, y = (int(round(v)) for v in s["xy"])
        if (s["depth"] < min_depth or s["r"] > 0.04 * iod or edge[y, x] < 0.03 * iod
                or np.min(np.linalg.norm(eyes - s["xy"], axis=1)) < 0.12 * iod):
            continue
        t, w = _anchor(ref_lm, s["xy"], tris)
        if t is None:
            continue
        r = int(np.ceil(s["r"] * 2.2)) + 1
        x, y = int(round(s["xy"][0])), int(round(s["xy"][1]))
        patch = rgb_ratio[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1].copy()  # per colour: moles stay brown
        marks.append({"tri": t, "w": w, "patch": np.minimum(patch, 1.0), "r_iod": s["r"] / iod, "depth": s["depth"],
                      "xy": s["xy"].tolist()})
    return marks


def _roll(lm):
    v = lm[263, :2] - lm[33, :2]
    return float(np.degrees(np.arctan2(v[1], v[0])))


def apply(ref_rgb, ref_lm, img_rgb, img_lm=None, ref_marks=None):
    """Removes the spots the AI invented and puts her established marks back exactly where they belong."""
    cv2 = _cv()
    img_lm = landmarks(img_rgb) if img_lm is None else img_lm
    if img_lm is None:
        return img_rgb, {"applied": False, "reason": "no face found"}
    iod_r = float(np.linalg.norm(ref_lm[33, :2] - ref_lm[263, :2]))
    iod_i = float(np.linalg.norm(img_lm[33, :2] - img_lm[263, :2]))
    if iod_i < 60:
        return img_rgb, {"applied": False, "reason": "face too small to matter"}
    ref_marks = mark_map(ref_rgb, ref_lm) if ref_marks is None else ref_marks

    # Where each established mark lands on this photo (None when that part of the face is turned away).
    scale, rot = iod_i / iod_r, _roll(img_lm) - _roll(ref_lm)
    targets = []
    for mk in ref_marks:
        a, b = ref_lm[mk["tri"], :2], img_lm[mk["tri"], :2]
        area_r = _cross(a[1] - a[0], a[2] - a[0]) / iod_r ** 2
        area_i = _cross(b[1] - b[0], b[2] - b[0]) / iod_i ** 2
        visible = area_r != 0 and area_i / area_r >= 0.45  # turned away or squashed: that side isn't visible
        targets.append((mk["w"][:, None] * b).sum(0) if visible else None)

    # 1. Spots the AI drew. One that sits where an established mark belongs is that mark: keep it as drawn.
    #    Others are removed only when small and on open skin, never next to hair (that left blurry patches).
    found, _, lbl = spots(img_rgb, img_lm, thr=0.90)
    lum = _lum(img_rgb)
    skin = skin_mask(img_rgb.shape, img_lm, shrink=0.04)
    skin_med = float(np.median(lum[skin > 0])) if (skin > 0).any() else 128.0
    hair = cv2.dilate((lum < 0.6 * skin_med).astype(np.uint8), np.ones((3, 3), np.uint8),
                      iterations=max(2, int(iod_i * 0.03)))
    close_up = scale > 2.5  # extreme close-ups (eyes, jawline): the AI's own detail is better than a resized patch
    matched, hole = set(), np.zeros(img_rgb.shape[:2], np.uint8)
    removed = 0
    for s in found:
        near = [i for i, t in enumerate(targets) if t is not None and np.linalg.norm(t - s["xy"]) < 0.04 * iod_i]
        if near:
            matched.update(near)
            continue
        x, y = (int(round(v)) for v in s["xy"])
        if close_up or s["r"] > 0.03 * iod_i or skin[y, x] == 0 or hair[lbl == s["label"]].any():
            continue
        hole[lbl == s["label"]] = 255
        removed += 1
    out = img_rgb.copy()
    if removed:
        hole = cv2.dilate(hole, np.ones((3, 3), np.uint8), iterations=2)
        out = cv2.inpaint(img_rgb, hole, 3, cv2.INPAINT_TELEA)
    out = out.astype(np.float32)

    # 2. Put her established marks that are missing back, following the face (position, size, tilt).
    placed = 0
    for i, (mk, p) in enumerate(zip(ref_marks, targets)):
        if p is None or i in matched or close_up:
            continue
        patch = mk["patch"]
        ph, pw = patch.shape[:2]
        sz = (max(3, int(round(pw * scale))), max(3, int(round(ph * scale))))
        pr = cv2.resize(patch, sz, interpolation=cv2.INTER_CUBIC)
        M = cv2.getRotationMatrix2D((sz[0] / 2, sz[1] / 2), -rot, 1.0)
        pr = cv2.warpAffine(pr, M, sz, flags=cv2.INTER_CUBIC, borderValue=(1.0, 1.0, 1.0))
        # soft round edge so the patch never shows a box
        yy, xx = np.mgrid[0:sz[1], 0:sz[0]]
        rr = np.hypot((xx - sz[0] / 2) / (sz[0] / 2), (yy - sz[1] / 2) / (sz[1] / 2))
        alpha = np.clip((1 - rr) * 3, 0, 1)[..., None]
        pr = 1 + (np.minimum(pr, 1.0) - 1) * alpha
        x0, y0 = int(round(p[0] - sz[0] / 2)), int(round(p[1] - sz[1] / 2))
        H, W = out.shape[:2]
        if x0 < 0 or y0 < 0 or x0 + sz[0] > W or y0 + sz[1] > H or hair[int(p[1]), int(p[0])]:
            continue
        out[y0:y0 + sz[1], x0:x0 + sz[0]] *= pr
        placed += 1
    return np.clip(out, 0, 255).astype(np.uint8), {"applied": True, "removed": removed, "kept": len(matched),
                                                   "placed": placed, "marks": len(ref_marks)}


def _load(data):
    return np.array(Image.open(io.BytesIO(data) if isinstance(data, bytes) else data).convert("RGB"))


def fix(face_jpg, photo_jpg):
    """JPEG in, JPEG out. Falls back to the original photo if anything goes wrong."""
    try:
        ref = _load(face_jpg)
        ref_lm = landmarks(ref)
        if ref_lm is None:
            return photo_jpg, {"applied": False, "reason": "no face in reference"}
        out, info = apply(ref, ref_lm, _load(photo_jpg))
        if not info.get("applied"):
            return photo_jpg, info
        b = io.BytesIO()
        Image.fromarray(out).save(b, "JPEG", quality=93)
        return b.getvalue(), info
    except Exception as e:  # never lose a paid photo over this step
        return photo_jpg, {"applied": False, "reason": f"error: {e}"[:200]}


def map_image(face_jpg):
    """Her approved face with every locked mark circled (for her rebuild kit). JPEG bytes, or None."""
    try:
        cv2 = _cv()
        ref = _load(face_jpg)
        lm = landmarks(ref)
        if lm is None:
            return None
        out = ref.copy()
        for m in mark_map(ref, lm):
            x, y = (int(round(v)) for v in m["xy"])
            cv2.circle(out, (x, y), max(6, int(m["r_iod"] * np.linalg.norm(lm[33, :2] - lm[263, :2]) * 3)), (0, 200, 255), 2)
        b = io.BytesIO()
        Image.fromarray(out).save(b, "JPEG", quality=90)
        return b.getvalue()
    except Exception:
        return None
