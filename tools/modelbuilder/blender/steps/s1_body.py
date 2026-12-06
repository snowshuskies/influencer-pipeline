"""STEP 1 - Body and face shape, built from numbers.

Reads the free (CC0) MakeHuman base mesh and applies "morph targets"
(e.g. nose 35% narrower) with the strengths written in the model spec.
Same spec in = exactly the same face out, every time.
"""
import gzip, os
import numpy as np
import bpy

SCALE = 0.1  # MakeHuman units are decimetres


def _read_obj(path):
    verts, faces, groups, uvs, fuv = [], [], {}, [], []
    cur = None
    with open(path) as fh:
        for line in fh:
            if line.startswith('v '):
                verts.append([float(x) for x in line.split()[1:4]])
            elif line.startswith('vt '):
                uvs.append([float(x) for x in line.split()[1:3]])
            elif line.startswith('g '):
                cur = line.split()[1]
            elif line.startswith('f '):
                parts = [p.split('/') for p in line.split()[1:]]
                vi = [int(p[0]) - 1 for p in parts]
                ti = [int(p[1]) - 1 if len(p) > 1 and p[1] else -1 for p in parts]
                groups.setdefault(cur, []).append(len(faces))
                faces.append(vi)
                fuv.append(ti)
    return np.array(verts), faces, groups, np.array(uvs), fuv


def _read_target(path):
    idx, off = [], []
    with gzip.open(path, 'rt') as fh:
        for line in fh:
            if not line.strip() or line.startswith('#'):
                continue
            p = line.split()
            idx.append(int(p[0])); off.append([float(p[1]), float(p[2]), float(p[3])])
    return np.array(idx, dtype=int), np.array(off, dtype=float).reshape(-1, 3)


def build_body(spec, assets):
    v, faces, groups, uvs, fuv = _read_obj(os.path.join(assets, 'base.obj'))
    # the base mesh is already a young adult woman; the spec only holds changes from it
    morphs = dict(spec.get('face', {}))
    morphs.update(spec['body'].get('shape', {}))
    for name, w in morphs.items():
        path = os.path.join(assets, 'targets', name + '.target.gz')
        if not w or not os.path.exists(path):
            continue
        idx, off = _read_target(path)
        v[idx] += off * w

    # landmarks from helper groups (eye joints) before we drop helpers
    def centre(g):
        ids = sorted({i for f in groups[g] for i in faces[f]})
        return v[ids].mean(axis=0)
    eyes_mh = {'l': centre('joint-l-eye'), 'r': centre('joint-r-eye')}

    body_faces = [faces[i] for i in groups['body']]
    body_fuv = [fuv[i] for i in groups['body']]
    used = sorted({i for f in body_faces for i in f})
    remap = {o: n for n, o in enumerate(used)}

    def to_blender(p):  # MakeHuman is Y-up; Blender is Z-up
        p = np.asarray(p) * SCALE
        return np.stack([p[..., 0], -p[..., 2], p[..., 1]], axis=-1)

    bv = to_blender(v[used])
    # stand on the floor, scale to requested height
    h = bv[:, 2].max() - bv[:, 2].min()
    k = spec['body'].get('height_m', h) / h
    floor = bv[:, 2].min()
    bv[:, 2] -= floor; bv *= k
    fix = lambda p: (to_blender(p) - np.array([0, 0, floor])) * k

    # relaxed pose: lower both arms from the default A-pose (smooth blend at the shoulder)
    arm_w = np.zeros(len(bv))
    deg = spec['body'].get('arms_down_deg', 0)
    if deg:
        for side, sh, hd in ((1, 'joint-l-shoulder', 'joint-l-hand'), (-1, 'joint-r-shoulder', 'joint-r-hand')):
            piv, hand = fix(centre(sh)), fix(centre(hd))
            axis = (hand - piv) / np.linalg.norm(hand - piv)
            rel = bv - piv
            t = rel @ axis
            # 'inner' = how far a point sits from the arm's line toward the body's middle;
            # the torso and legs are far inside, the arm, hand and fingers are not
            inward = np.array([-axis[2] * side, 0.0, axis[0] * side])
            inward *= np.sign(-side * inward[0]) or 1
            inward /= np.linalg.norm(inward)
            inner = (rel - np.outer(t, axis)) @ inward
            thr = 0.06 + 0.07 * np.clip((t - 0.15) / 0.2, 0, 1)
            w = np.clip((t + 0.02) / 0.08, 0, 1) * (inner < thr) * (np.sign(bv[:, 0]) == side)
            w = w * w * (3 - 2 * w)
            th = -np.radians(deg) * side * w
            x, z = rel[:, 0], rel[:, 2]
            bv[:, 0] = piv[0] + x * np.cos(th) - z * np.sin(th)
            bv[:, 2] = piv[2] + x * np.sin(th) + z * np.cos(th)
            arm_w = np.maximum(arm_w, w)

    mesh = bpy.data.meshes.new(spec['model_id'] + '_body')
    mesh.from_pydata(bv.tolist(), [], [[remap[i] for i in f] for f in body_faces])
    uvl = mesh.uv_layers.new(name='UV')
    loop_uv = [uvs[t] for f in body_fuv for t in f]
    uvl.data.foreach_set('uv', np.array(loop_uv).ravel())
    mesh.update()
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(spec['display_name'], mesh)
    bpy.context.scene.collection.objects.link(obj)
    sub = obj.modifiers.new('smooth', 'SUBSURF')
    sub.levels = 1; sub.render_levels = 2

    landmarks = {'eye_l': fix(eyes_mh['l']), 'eye_r': fix(eyes_mh['r']),
                 'top': bv[bv[:, 2].argmax()], 'verts': bv, 'arm_w': arm_w}
    return obj, landmarks
