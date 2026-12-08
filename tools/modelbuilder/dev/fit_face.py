"""Fit the face sliders so her face matches reference photos (dev tool; free and offline once set up).

Renders her plain (clay) face, finds 468 face landmarks on it and on each reference photo with MediaPipe's
face landmarker (Apache 2.0, face_landmarker.task, about 4 MB), then solves the curated face sliders so the
projected landmarks match the photos (all views at once, so a front photo can't warp the nose depth).
Usage, from tools/modelbuilder/blender, with bpy and mediapipe installed:
  python ../dev/fit_face.py -- '{"spec": "spec.json", "out": "fit-out", "model": "face_landmarker.task",
                                "views": [["front.jpg", 0], ["three-quarter.jpg", -35]], "lam": 150}'
Writes fit-out/sliders.json plus before/after clay renders. Check the result against the photos by eye.
"""
import sys, os, json, math, numpy as np
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HERE + '/blender', HERE + '/blender/steps', HERE + '/app']
import bpy, mathutils
from bpy_extras.object_utils import world_to_camera_view
import s1_body
from s1_body import build_body, _read_target, SCALE
from s6_light_camera import camera_for, SHOTS
import catalog
import mediapipe as mp
a = json.loads(sys.argv[-1])
from mediapipe.tasks.python import vision, BaseOptions
spec = json.load(open(a['spec'])); REF = a.get('ref'); OUT = a['out']; os.makedirs(OUT, exist_ok=True)
ASSETS = HERE + '/blender/assets'
SL = catalog.load(ASSETS + '/target.json'); byid = {s['id']: s for s in SL}
DET = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=a.get('model', 'face_landmarker.task')), num_faces=1))
def landmarks(path):
    im = mp.Image.create_from_file(path); r = DET.detect(im)
    if not r.face_landmarks: return None
    return np.array([[l.x * im.width, l.y * im.height] for l in r.face_landmarks[0]])
W, H = 540, 675
def build(sliders):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = dict(spec); s['sliders'] = sliders; s['face'] = catalog.to_targets(SL, sliders)
    body, L = build_body(s, ASSETS)
    for m in list(body.modifiers): body.modifiers.remove(m)
    return body, L
def clay(body, L, yaw, path):
    sc = bpy.context.scene
    cam = camera_for(dict(SHOTS['head-turn+0'], yaw=yaw, name='fit%d' % yaw), L); cam.data.dof.use_dof = False
    sc.camera = cam; sc.render.engine = 'BLENDER_WORKBENCH'; sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'SINGLE'; sc.display.shading.single_color = (0.8, 0.6, 0.5)
    sc.render.film_transparent = False; sc.world = bpy.data.worlds.new('w'); sc.world.color = (0.5, 0.5, 0.5)
    sc.render.image_settings.file_format = 'PNG'; sc.render.filepath = path; bpy.ops.render.render(write_still=True)
    return cam
def project(cam, P):
    sc = bpy.context.scene
    out = np.array([tuple(world_to_camera_view(sc, cam, mathutils.Vector(p))) for p in P])
    return np.stack([out[:, 0] * W, (1 - out[:, 1]) * H], 1), out[:, 2]
def umeyama(src, dst):   # similarity that maps src onto dst
    ms, md = src.mean(0), dst.mean(0); S, D = src - ms, dst - md
    U, sig, Vt = np.linalg.svd(D.T @ S / len(src)); d = np.sign(np.linalg.det(U @ Vt)); E = np.diag([1, d])
    R = U @ E @ Vt; c = (sig * np.diag(E)).sum() / (S ** 2).sum() * len(src)
    return lambda X: (X - ms) @ (c * R).T + md
# --- which sliders may move: face sections only
SEC = ('head', 'forehead', 'eyes', 'eyebrows', 'nose', 'mouth', 'chin', 'cheek')
EXCL = ('head-age', 'head-fat', 'eye-bag', 'eye-eyefold', 'expression')
CUR = {c[0] + '/' + c[1] for c in catalog.CURATED}
fitids = [s['id'] for s in SL if s['id'] in CUR and s['id'].split('/')[0] in SEC and not any(e in s['id'] for e in EXCL)]
print('FIT', fitids)
x0 = {k: float(v) for k, v in spec['sliders'].items()}
TG = {}
def tget(t):
    if t not in TG:
        p = os.path.join(ASSETS, 'targets', t + '.target.gz')
        if not os.path.exists(p): TG[t] = None
        else:
            i, o = _read_target(p); TG[t] = (i, np.stack([o[:, 0], -o[:, 2], o[:, 1]], 1) * SCALE)
    return TG[t]
VIEWS = a.get('views', [[REF, 0]])
body, L = build(x0)
me = body.data; Vb = np.array([v.co[:] for v in me.vertices]); ids_body = np.array(L['ids_of']('body'))
dg = bpy.context.evaluated_depsgraph_get()
views = []
for k, view in enumerate(VIEWS):
    rp, yaw = view[0], view[1]
    ref = landmarks(rp)[:468]
    cam = clay(body, L, yaw, OUT + '/clay0_v%d.png' % k)
    # landmarks of her real render (skin, brows, lashes) when given: MediaPipe reads a plain clay face differently
    mod = landmarks(view[2] if len(view) > 2 else OUT + '/clay0_v%d.png' % k)[:468]
    P2, _ = project(cam, Vb); co = cam.matrix_world.translation
    cand = np.where((Vb[:, 2] > L['eye_l'][2] - 0.16) & (np.abs(Vb[:, 0]) < 0.1))[0]; vis = np.zeros(len(Vb), bool)
    for i in cand:
        d = mathutils.Vector(Vb[i]) - co; hit = bpy.context.scene.ray_cast(dg, co, d.normalized(), distance=d.length + 1)
        vis[i] = hit[0] and (hit[1] - mathutils.Vector(Vb[i])).length < 0.004
    vi = np.where(vis)[0]
    lmv = np.array([vi[np.argmin(np.linalg.norm(P2[vi] - m, axis=1))] for m in mod])
    e0 = np.linalg.norm(P2[lmv] - mod, axis=1); keep = e0 < 4
    A = umeyama(ref[keep], mod[keep]); print('view', k, 'yaw', yaw, 'keep', keep.sum(), 'start rms px %.2f' % np.sqrt(((A(ref) - mod)[keep] ** 2).sum(1).mean()))
    views.append(dict(ref=ref, cam=cam, lmv=lmv, keep=keep, gid=ids_body[lmv], mod=mod))
allg = np.unique(np.concatenate([v['gid'] for v in views])); gpos = {g: k for k, g in enumerate(allg)}
Vall = np.array([Vb[np.where(ids_body == g)[0][0]] for g in allg]); gid = allg
for v in views: v['sel'] = np.array([gpos[g] for g in v['gid']])
dirs, names = [], []
for sid in fitids:
    for side in ('pos', 'neg'):
        D = np.zeros((len(gid), 3)); any_ = False
        for t in byid[sid][side]:
            T = tget(t)
            if T is None: continue
            i, o = T; idx = {g: k for k, g in enumerate(i)}
            for k, g in enumerate(gid):
                if g in idx: D[k] += o[idx[g]]; any_ = True
        if any_ and np.abs(D).max() > 1e-6: dirs.append(D); names.append((sid, side))
print('variables', len(names))
def uw_from(xv): return np.array([max(0, xv.get(s, 0)) if sd == 'pos' else max(0, -xv.get(s, 0)) for s, sd in names])
u0 = uw_from(x0)
# base positions with every fitted slider at 0
Pbase = Vall - sum(u0[j] * dirs[j] for j in range(len(names)))
w_lm = keep.astype(float)
lam = a.get('lam', 40.0); mu = a.get('mu', 4.0)
u = u0.copy()
for it in range(6):
    P3 = Pbase + sum(u[j] * dirs[j] for j in range(len(names)))
    Js, rs, tot = [], [], 0
    for v in views:
        p2, _ = project(v['cam'], P3[v['sel']]); A = umeyama(v['ref'][v['keep']], p2[v['keep']])
        w = v['keep'].astype(float)[:, None]; r = (A(v['ref']) - p2) * w
        J = np.zeros((len(p2) * 2, len(names)))
        for j in range(len(names)):
            q, _ = project(v['cam'], (P3 + 0.05 * dirs[j])[v['sel']]); J[:, j] = ((q - p2) * w).ravel() / 0.05
        Js.append(J); rs.append(r.ravel()); tot += (r ** 2).sum() / v['keep'].sum()
    J = np.vstack(Js); r = np.concatenate(rs)
    free = np.ones(len(names), bool)
    for _ in range(10):
        Jf = J[:, free]
        M = Jf.T @ Jf + lam * np.eye(free.sum()); g = Jf.T @ r - lam * (u[free] - u0[free]) - mu * np.ones(free.sum())
        du = np.linalg.solve(M, g); un = u.copy(); un[free] = np.clip(u[free] + du, 0, 1)
        hit = free & ((un <= 0) | (un >= 1)) & (np.abs(un - u) > 1e-6)
        if not hit.any(): break
        free &= ~hit
    u = un
    print('iter', it, 'rms px %.2f' % np.sqrt(tot / len(views)))
xv = dict(x0)
for sid in fitids: xv.pop(sid, None)
for (sid, sd), val in zip(names, u):
    if val > 1e-3: xv[sid] = round(xv.get(sid, 0) + (val if sd == 'pos' else -val), 3)
xv = {k: max(-1, min(1, v)) for k, v in xv.items() if abs(v) > 1e-3}
ch = {k: (x0.get(k, 0), xv.get(k, 0)) for k in set(x0) | set(xv) if abs(x0.get(k, 0) - xv.get(k, 0)) > 0.04}
for k, (o, n) in sorted(ch.items(), key=lambda kv: -abs(kv[1][1] - kv[1][0])): print('%-45s %+.2f -> %+.2f' % (k, o, n))
json.dump(xv, open(OUT + '/sliders.json', 'w'), indent=1)
body, L = build(xv); cam = None
for k, view in enumerate(VIEWS):
    rp, yaw = view[0], view[1]
    if cam: bpy.data.objects.remove(cam)
    cam = clay(body, L, yaw, OUT + '/clay1_v%d.png' % k); m1 = landmarks(OUT + '/clay1_v%d.png' % k)
    v = views[k]
    for nm, M_ in (('before', v['mod']), ('after', m1[:468] if m1 is not None else None)):
        if M_ is None: continue
        A = umeyama(v['ref'][v['keep']], M_[v['keep']]); print('view', k, nm, 'rms px %.2f' % np.sqrt(((A(v['ref']) - M_)[v['keep']] ** 2).sum(1).mean()))
bpy.data.objects.remove(cam); cam = clay(body, L, 90, OUT + '/clay1_90.png')
