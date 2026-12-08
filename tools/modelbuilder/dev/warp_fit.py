"""Measure her face from reference photos and fit a smooth 3D warp to it (dev tool; free and offline).

MediaPipe's face landmarker (Apache 2.0) finds 468 points on each reference photo and on her own render from the same
angle. For every point, the 2D gaps from several angles (front and both three-quarters) are solved together for one
3D move, so depth (nose projection, chin, cheekbones) is measured too, not just the front outline. The moves become
spec['face_warp'], a list of smooth fields (each run adds one on top) that s1_body.apply_face_warp applies after the sliders.
Usage, from tools/modelbuilder/blender, with bpy and mediapipe installed:
  python ../dev/warp_fit.py -- '{"spec": "spec.json", "out": "dir", "model": "face_landmarker.task",
      "views": [["front.jpg", 0, "her-render-0.jpg"], ["tq-right.jpg", 35, "her-render+35.jpg"], ["tq-left.jpg", -35, "her-render-35.jpg"]]}'
Writes dir/face_warp.json. Render her with it and check against the photos by eye before using it.
"""
import sys, os, json, numpy as np
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HERE + '/blender', HERE + '/blender/steps', HERE + '/app']
import bpy, mathutils
from bpy_extras.object_utils import world_to_camera_view
import s1_body
from s6_light_camera import camera_for, SHOTS
import mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions
a = json.loads(sys.argv[-1])
spec = json.load(open(a['spec']))
prev = spec.get('face_warp') or []
prev = prev if isinstance(prev, list) else [prev]   # refine on top of earlier fits
OUT = a['out']; os.makedirs(OUT, exist_ok=True)
DET = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=a.get('model', 'face_landmarker.task')), num_faces=1))
W, H = 540, 675


def landmarks(path):
    im = mp.Image.create_from_file(path); r = DET.detect(im)
    if not r.face_landmarks:
        raise SystemExit('no face found in ' + path)
    s = (W / im.width)   # our renders are 540 wide; bring photos to the same pixel scale
    return np.array([[l.x * im.width, l.y * im.height] for l in r.face_landmarks[0]])[:468] * s


pre = {}
_orig = s1_body.apply_face_warp
def _capture(V, fw):
    out = _orig(V, fw); pre['V'] = out.copy(); return out
s1_body.apply_face_warp = _capture
bpy.ops.wm.read_factory_settings(use_empty=True)
body, L = s1_body.build_body(spec, HERE + '/blender/assets')
for m in list(body.modifiers):
    body.modifiers.remove(m)
Vb = np.array([v.co[:] for v in body.data.vertices]); ids_body = np.array(L['ids_of']('body'))
dg = bpy.context.evaluated_depsgraph_get(); sc = bpy.context.scene


def clay_cam(yaw, path):
    cam = camera_for(dict(SHOTS['head-turn+0'], yaw=yaw, name='wf%d' % yaw), L); cam.data.dof.use_dof = False
    sc.camera = cam; sc.render.engine = 'BLENDER_WORKBENCH'; sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'SINGLE'; sc.display.shading.single_color = (0.8, 0.6, 0.5)
    sc.world = sc.world or bpy.data.worlds.new('w'); sc.render.image_settings.file_format = 'PNG'
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)
    return cam


def project(cam, P):
    o = np.array([tuple(world_to_camera_view(sc, cam, mathutils.Vector(p))) for p in P])
    return np.stack([o[:, 0] * W, (1 - o[:, 1]) * H], 1)


def umeyama(src, dst):
    ms, md = src.mean(0), dst.mean(0); S, D = src - ms, dst - md
    U, sig, Vt = np.linalg.svd(D.T @ S / len(src)); d = np.sign(np.linalg.det(U @ Vt)); E = np.diag([1, d])
    R = U @ E @ Vt; c = (sig * np.diag(E)).sum() / (S ** 2).sum() * len(src)
    return lambda X: (X - ms) @ (c * R).T + md


views = []
for k, view in enumerate(a['views']):
    ref = landmarks(view[0]); cam = clay_cam(view[1], OUT + '/clay_v%d.png' % k)
    mod = landmarks(view[2] if len(view) > 2 else OUT + '/clay_v%d.png' % k)
    views.append(dict(ref=ref, mod=mod, cam=cam, yaw=view[1]))
# landmark -> visible vertex, from the front view
v0 = views[0]; P2 = project(v0['cam'], Vb); co = v0['cam'].matrix_world.translation
cand = np.where((Vb[:, 2] > L['eye_l'][2] - 0.16) & (np.abs(Vb[:, 0]) < 0.1))[0]; vis = np.zeros(len(Vb), bool)
for i in cand:
    d = mathutils.Vector(Vb[i]) - co; hit = sc.ray_cast(dg, co, d.normalized(), distance=d.length + 1)
    vis[i] = hit[0] and (hit[1] - mathutils.Vector(Vb[i])).length < 0.004
vi = np.where(vis)[0]
lmv = np.array([vi[np.argmin(np.linalg.norm(P2[vi] - m, axis=1))] for m in v0['mod']])
keep = np.linalg.norm(P2[lmv] - v0['mod'], axis=1) < 4
X = Vb[lmv]
# per view: the photo's landmarks, aligned onto her render's (similarity, on the kept points), minus her render's
lam = a.get('lam', 0.3); rows = [[] for _ in range(len(X))]
for v in views:
    A = umeyama(v['ref'][keep], v['mod'][keep]); r = A(v['ref']) - v['mod']
    v['rms'] = float(np.sqrt((r[keep] ** 2).sum(1).mean()))
    p0 = project(v['cam'], X); J = np.zeros((len(X), 2, 3))
    for ax in range(3):
        e = np.zeros(3); e[ax] = 0.001; J[:, :, ax] = (project(v['cam'], X + e) - p0) / 0.001
    for i in range(len(X)):
        rows[i].append((J[i], r[i]))
    print('view yaw %+d: gap before %.2f px' % (v['yaw'], v['rms']), flush=True)
D = np.zeros_like(X)
for i in range(len(X)):
    if not keep[i]:
        continue
    Jm = np.vstack([j for j, _ in rows[i]]); rv = np.concatenate([r for _, r in rows[i]])
    s = np.mean(np.linalg.norm(Jm, axis=1)) ** 2
    D[i] = np.linalg.solve(Jm.T @ Jm + lam * s * np.eye(3), Jm.T @ rv)
# denoise: blend each move with its 8 nearest landmarks, and cap it
K = a.get('k', 8)
dist = np.linalg.norm(X[:, None] - X[None], axis=2); nn = np.argsort(dist, 1)[:, :K]
kk = keep.astype(float)
Ds = np.array([(D[nn[i]] * kk[nn[i], None]).sum(0) / max(1, kk[nn[i]].sum()) for i in range(len(X))])
D = 0.5 * D + 0.5 * Ds
cap = a.get('max_mm', 8) / 1000; n = np.linalg.norm(D, axis=1); D *= np.minimum(1, cap / (n + 1e-9))[:, None]
full = ids_body[lmv][keep]; C = pre['V'][full]; Dk = D[keep]
_, u = np.unique(full, return_index=True)
fw = {'c': np.round(C[u], 5).tolist(), 'd': np.round(Dk[u], 5).tolist(), 'sigma': a.get('sigma', 0.012), 'kappa': a.get('kappa', 0.3)}
json.dump(prev + [fw], open(OUT + '/face_warp.json', 'w'))
print('controls %d, mean move %.1f mm, max %.1f mm' % (len(u), np.linalg.norm(Dk[u], axis=1).mean() * 1000, np.linalg.norm(Dk[u], axis=1).max() * 1000))
