"""STEP 1 - Body and face shape, built from numbers.

Reads the free (CC0) MakeHuman base mesh and applies "morph targets"
(e.g. nose 35% narrower, C cup, 150 lb) with the strengths in the spec,
then poses her (arms relaxed, feet set for heels). Same spec in = exactly
the same woman out, every time.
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


def macro_targets(body):
    """Weight, muscle and bust as MakeHuman 'macro' sliders: -1 (min) .. 0 (average) .. +1 (max)."""
    out = {}
    # female shape + ethnic face/body traits (MakeHuman keeps "woman" in these; without them the base mesh is androgynous)
    eth = body.get('ethnicity') or {'caucasian': 1 / 3, 'african': 1 / 3, 'asian': 1 / 3}
    tot = sum(eth.values()) or 1
    for k, v in eth.items():
        if v:
            out[f'macrodetails/{k}-female-young'] = v / tot
    # "ideal proportions" (longer legs, smaller head) - MakeHuman's own realism setting
    prop = body.get('proportions', 1.0)
    if prop:
        w = body.get('weight', 0) or 0
        base = 'macrodetails/proportions/female-young-averagemuscle-{}-idealproportions'
        out[base.format('averageweight')] = prop * (1 - abs(w))
        if w:
            out[base.format('maxweight' if w > 0 else 'minweight')] = prop * abs(w)
    def pair(val, lo, hi):
        if val and val < 0:
            out[lo] = -val
        elif val and val > 0:
            out[hi] = val
    pair(body.get('weight', 0), 'macrodetails/universal-female-young-averagemuscle-minweight',
         'macrodetails/universal-female-young-averagemuscle-maxweight')
    pair(body.get('muscle', 0), 'macrodetails/universal-female-young-minmuscle-averageweight',
         'macrodetails/universal-female-young-maxmuscle-averageweight')
    pair(body.get('cup', 0), 'breast/female-young-averagemuscle-averageweight-mincup-averagefirmness',
         'breast/female-young-averagemuscle-averageweight-maxcup-averagefirmness')
    pair(body.get('firmness', 0), 'breast/female-young-averagemuscle-averageweight-averagecup-minfirmness',
         'breast/female-young-averagemuscle-averageweight-averagecup-maxfirmness')
    return out


EXPRESSIONS = {   # friendly expression -> MakeHuman expression units (FACS-like), strength 0..1
    'smile': {'mouth-corner-puller': 0.55, 'eye-left-slit': 0.22, 'eye-right-slit': 0.22, 'mouth-upward-retraction': 0.15},
    'soft-smile': {'mouth-corner-puller': 0.3, 'eye-left-slit': 0.12, 'eye-right-slit': 0.12},
    'lips-parted': {'mouth-parling': 0.35},
    'brows-relaxed': {'eyebrows-left-down': 0.12, 'eyebrows-right-down': 0.12},
}


def expression_targets(spec):
    """A touch of expression (a soft smile) - a fully neutral face is a big part of the 'doll' look."""
    ex = spec.get('expression', {'soft-smile': 1.0})
    eth = spec['body'].get('ethnicity') or {'caucasian': 1 / 3, 'african': 1 / 3, 'asian': 1 / 3}
    tot = sum(eth.values()) or 1
    out = {}
    for name, amt in ex.items():
        for unit, w in EXPRESSIONS.get(name, {}).items():
            for race, rw in eth.items():
                if rw:
                    k = f'expression/units/{race}/{unit}'
                    out[k] = out.get(k, 0) + amt * w * rw / tot
    return out


def _smooth(w):
    w = np.clip(w, 0, 1)
    return w * w * (3 - 2 * w)


def _rotate(P, piv, axis, ang):
    """Rotate points P about an axis through piv by per-point angle ang (Rodrigues)."""
    k = axis / np.linalg.norm(axis)
    r = P - piv
    c, s = np.cos(ang)[:, None], np.sin(ang)[:, None]
    return piv + r * c + np.cross(k, r) * s + np.outer(r @ k, k) * (1 - c)


def build_body(spec, assets):
    v, faces, groups, uvs, fuv = _read_obj(os.path.join(assets, 'base.obj'))
    morphs = dict(spec.get('face', {}))
    morphs.update(spec['body'].get('shape', {}))
    morphs.update(macro_targets(spec['body']))
    morphs.update(expression_targets(spec))
    for name, w in morphs.items():
        path = os.path.join(assets, 'targets', name + '.target.gz')
        if not w or not os.path.exists(path):
            continue
        idx, off = _read_target(path)
        v[idx] += off * w

    def ids_of(g):
        return sorted({i for f in groups[g] for i in faces[f]})

    # every vertex (body and helper shapes) in Blender space: metres, Z up, standing on the floor
    V = np.stack([v[:, 0], -v[:, 2], v[:, 1]], axis=1) * SCALE
    body_ids = ids_of('body')
    floor = V[body_ids, 2].min()
    V[:, 2] -= floor
    h = V[body_ids, 2].max()
    V *= spec['body'].get('height_m', h) / h
    centre = lambda g: V[ids_of(g)].mean(axis=0)
    J = {g: centre(g) for g in groups if g.startswith('joint-')}

    # relaxed arms: lower both arms from the default A-pose (smooth blend at the shoulder)
    arm_w = np.zeros(len(V))
    deg = spec['body'].get('arms_down_deg', 0)
    if deg:
        for side, sh, hd in ((1, 'joint-l-shoulder', 'joint-l-hand'), (-1, 'joint-r-shoulder', 'joint-r-hand')):
            piv, hand = J[sh], J[hd]
            axis = (hand - piv) / np.linalg.norm(hand - piv)
            rel = V - piv
            t = rel @ axis
            inward = np.array([-axis[2] * side, 0.0, axis[0] * side])
            inward *= np.sign(-side * inward[0]) or 1
            inward /= np.linalg.norm(inward)
            inner = (rel - np.outer(t, axis)) @ inward
            thr = 0.06 + 0.07 * np.clip((t - 0.15) / 0.2, 0, 1)
            w = _smooth((t + 0.02) / 0.08) * (inner < thr) * (np.sign(V[:, 0]) == side)
            V = _rotate(V, piv, np.array([0.0, 1.0, 0.0]), np.radians(deg) * side * w)
            arm_w = np.maximum(arm_w, w)

    # relaxed elbows: swing the forearms back so the hands hang beside the thighs
    elbow = spec['body'].get('elbow_straighten_deg', 16)
    if deg and elbow:
        J = {g: centre(g) for g in groups if g.startswith('joint-')}
        for side, el, hd in ((1, 'joint-l-elbow', 'joint-l-hand'), (-1, 'joint-r-elbow', 'joint-r-hand')):
            piv, hand = J[el], J[hd]
            ax = (hand - piv) / np.linalg.norm(hand - piv)
            t = (V - piv) @ ax
            w = _smooth((t + 0.01) / 0.06) * (arm_w > 0.5) * (np.sign(V[:, 0]) == side)
            V = _rotate(V, piv, np.array([1.0, 0.0, 0.0]), np.radians(elbow) * w)
        J = {g: centre(g) for g in groups if g.startswith('joint-')}

    # natural stance: bring the legs in from the wide default pose (rotate each leg at the hip)
    legs = spec['body'].get('legs_in_deg', 4)
    if legs:
        for side, hip in ((1, 'joint-l-upper-leg'), (-1, 'joint-r-upper-leg')):
            piv = J[hip]
            w = _smooth((piv[2] - V[:, 2]) / 0.14) * (np.sign(V[:, 0]) == side) * (arm_w < 0.1)
            V = _rotate(V, piv, np.array([0.0, 1.0, 0.0]), np.radians(legs) * side * w)
        J = {g: centre(g) for g in groups if g.startswith('joint-')}

    # heels: point the feet (plantar flexion) around the ankle
    heel_h = spec.get('shoes', {}).get('heel_cm', 0) / 100
    foot_w = np.zeros(len(V))
    if heel_h:
        ang = np.radians(min(38, 12 + heel_h * 260))     # ~25 deg for 5 cm, ~35 deg for 9 cm
        for side, ank in ((1, 'joint-l-ankle'), (-1, 'joint-r-ankle')):
            a = J[ank]
            near = (np.abs(V[:, 0] - a[0]) < 0.09) & (np.sign(V[:, 0]) == side)
            w = _smooth((a[2] + 0.015 - V[:, 2]) / 0.04) * near
            V = _rotate(V, a, np.array([1.0, 0.0, 0.0]), ang * w)   # toes down, heel up
            foot_w = np.maximum(foot_w, w)
        V[:, 2] -= V[body_ids, 2].min()      # toes back on the floor; the heel is now lifted
        J = {g: centre(g) for g in groups if g.startswith('joint-')}

    def make_mesh(name, group_names, smooth=True, subsurf=2):
        fl = [i for g in group_names for i in groups[g]]
        used = sorted({i for fi in fl for i in faces[fi]})
        remap = {o: n for n, o in enumerate(used)}
        me = bpy.data.meshes.new(name)
        me.from_pydata(V[used].tolist(), [], [[remap[i] for i in faces[fi]] for fi in fl])
        if len(uvs):
            uvl = me.uv_layers.new(name='UV')
            uvl.data.foreach_set('uv', np.array([uvs[t] for fi in fl for t in fuv[fi]]).ravel())
        me.update()
        for p in me.polygons:
            p.use_smooth = smooth
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        if subsurf:
            m = ob.modifiers.new('smooth', 'SUBSURF'); m.levels = 1; m.render_levels = subsurf
        return ob, np.array(used)

    obj, used = make_mesh(spec['display_name'], ['body'])
    # exact lip and eyelid areas, taken from which vertices MakeHuman's own lip/lid shapes move
    remap = np.full(len(V), -1); remap[used] = np.arange(len(used))
    for name, tlist in (('lips', ['mouth/mouth-upperlip-volume-incr', 'mouth/mouth-lowerlip-volume-incr']),
                        ('lids', ['eyes/l-eye-eyefold-down', 'eyes/r-eye-eyefold-down'])):
        wv = np.zeros(len(used))
        for tn in tlist:
            path = os.path.join(assets, 'targets', tn + '.target.gz')
            if not os.path.exists(path):
                continue
            idx, off = _read_target(path)
            mag = np.linalg.norm(off, axis=1)
            ok = remap[idx] >= 0
            wv[remap[idx[ok]]] = np.maximum(wv[remap[idx[ok]]], mag[ok])
        if wv.max() > 0:
            wv = np.clip(wv / np.percentile(wv[wv > 0], 70), 0, 1) ** 0.7
            at = obj.data.attributes.new(name, 'FLOAT', 'POINT')
            at.data.foreach_set('value', wv.astype(np.float32))
    landmarks = {'eye_l': J['joint-l-eye'], 'eye_r': J['joint-r-eye'], 'joints': J,
                 'verts': V[used], 'arm_w': arm_w[used], 'foot_w': foot_w[used], 'heel_h': heel_h,
                 'all_verts': V, 'groups': groups, 'faces': faces, 'make_mesh': make_mesh,
                 'ids_of': ids_of, 'top': V[used][V[used][:, 2].argmax()]}
    return obj, landmarks
