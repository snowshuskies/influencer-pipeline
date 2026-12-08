"""STEP 4 - Hair, eyebrows and lashes, grown strand by strand from code.

Guide strands fall under gravity around the head; thousands of child
strands clump around each guide. Same seed = the exact same hairstyle in
every photo.
"""
import numpy as np
import bpy
from mathutils import Vector
from util import surface_from_front, bvh_of


def hair_rgb(hs):
    """Light hair (melanin 0.3 or less) uses a direct colour: melanin makes blonde a saturated orange-olive, while
    real blonde (the reference photo) is a soft golden beige. Darker hair keeps the melanin model."""
    if hs.get('rgb'):
        return hs['rgb']
    m = hs.get('color_melanin', 0.5)
    if m > 0.3 or not hs.get('direct_color', True):
        return None
    # round 27-28: golden beige (0.3, 0.19, 0.1 read olive-grey; 0.37, 0.195, 0.078 read orange)
    # round 28: lifted to (0.42, 0.27, 0.15) because the darker under-layers (hair.under) pull the overall shade down
    pts = [(0.05, (0.52, 0.38, 0.22)), (0.16, (0.42, 0.27, 0.15)), (0.3, (0.2, 0.1, 0.04))]
    m = max(0.05, m)
    for (m0, c0), (m1, c1) in zip(pts, pts[1:]):
        if m <= m1:
            t = (m - m0) / (m1 - m0)
            return tuple(round(a + (b - a) * t, 3) for a, b in zip(c0, c1))
    return pts[-1][1]


def _hair_material(name, melanin, redness, rough=0.32, root_melanin=None, root_len=0.18, ash=0.0, lowlights=0.0, rgb=None, under=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    h = nt.nodes.new('ShaderNodeBsdfHairPrincipled')
    h.parametrization = 'MELANIN'
    h.inputs['Melanin'].default_value = melanin
    h.inputs['Melanin Redness'].default_value = redness
    h.inputs['Roughness'].default_value = rough
    h.inputs['Radial Roughness'].default_value = 0.4
    h.inputs['Coat'].default_value = 0.1
    h.inputs['Random Color'].default_value = 0.12
    # ash: cools the warm orange cast that mid melanin gets under warm light (most real blondes/browns are ashier)
    h.inputs['Tint'].default_value = (1.0 - 0.25 * ash, 1.0 - 0.1 * ash, 1.0, 1)
    h.inputs['Random Roughness'].default_value = 0.2
    if root_melanin is not None and root_melanin != melanin:
        # grown-out roots: darker near the scalp, fading into the lighter lengths
        ci = nt.nodes.new('ShaderNodeHairInfo')
        mr = nt.nodes.new('ShaderNodeMapRange')
        mr.inputs['From Min'].default_value = 0.0
        mr.inputs['From Max'].default_value = root_len
        mr.inputs['To Min'].default_value = root_melanin
        mr.inputs['To Max'].default_value = melanin
        nt.links.new(ci.outputs['Intercept'], mr.inputs['Value'])
        nt.links.new(mr.outputs['Result'], h.inputs['Melanin'])
        # mid melanin renders orange: the darker roots get an extra-ash tint so they read as dark blonde/brown
        tm = nt.nodes.new('ShaderNodeMix'); tm.data_type = 'RGBA'
        tr = nt.nodes.new('ShaderNodeMapRange')
        tr.inputs['From Min'].default_value = 0.0; tr.inputs['From Max'].default_value = root_len
        nt.links.new(ci.outputs['Intercept'], tr.inputs['Value'])
        nt.links.new(tr.outputs['Result'], tm.inputs['Factor'])
        tm.inputs[6].default_value = (0.68, 0.84, 1.0, 1)
        tm.inputs[7].default_value = h.inputs['Tint'].default_value
        nt.links.new(tm.outputs[2], h.inputs['Tint'])
    if lowlights:
        # dimensional colour: each lock is a little lighter or darker (real blonde is never one flat shade);
        # per strand random colour averages out to a flat sheet, per lock it reads as depth
        at = nt.nodes.new('ShaderNodeAttribute'); at.attribute_name = 'lock'
        mul = nt.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY_ADD'
        nt.links.new(at.outputs['Fac'], mul.inputs[0])
        mul.inputs[1].default_value = 2 * lowlights; mul.inputs[2].default_value = 1 - lowlights
        prod = nt.nodes.new('ShaderNodeMath'); prod.operation = 'MULTIPLY'
        src = h.inputs['Melanin'].links[0].from_socket if h.inputs['Melanin'].links else None
        if src is not None:
            nt.links.new(src, prod.inputs[0])
        else:
            prod.inputs[0].default_value = melanin
        nt.links.new(mul.outputs[0], prod.inputs[1])
        nt.links.new(prod.outputs[0], h.inputs['Melanin'])
    if rgb:
        # direct colour: melanin always gives saturated yellow-orange blonde; the photo's blonde is a soft beige
        for l in list(h.inputs['Tint'].links): nt.links.remove(l)
        h.inputs['Tint'].default_value = (1, 1, 1, 1)
        h.parametrization = 'COLOR'
        col = nt.nodes.new('ShaderNodeRGB'); col.outputs[0].default_value = (*rgb, 1)
        src = col.outputs[0]
        if lowlights:
            at = nt.nodes.new('ShaderNodeAttribute'); at.attribute_name = 'lock'
            f = nt.nodes.new('ShaderNodeMapRange'); f.inputs['To Min'].default_value = 1 - 0.6 * lowlights; f.inputs['To Max'].default_value = 1 + 0.25 * lowlights
            nt.links.new(at.outputs['Fac'], f.inputs['Value'])
            mm = nt.nodes.new('ShaderNodeMix'); mm.data_type = 'RGBA'; mm.blend_type = 'MULTIPLY'; mm.inputs['Factor'].default_value = 1
            nt.links.new(src, mm.inputs[6]); nt.links.new(f.outputs['Result'], mm.inputs[7]); src = mm.outputs[2]
        if root_melanin is not None and root_melanin > melanin:
            ci = nt.nodes.new('ShaderNodeHairInfo')
            rr = nt.nodes.new('ShaderNodeMapRange'); rr.inputs['From Max'].default_value = root_len
            rr.inputs['To Min'].default_value = 1.0; rr.inputs['To Max'].default_value = 0.0
            nt.links.new(ci.outputs['Intercept'], rr.inputs['Value'])
            dk = nt.nodes.new('ShaderNodeMix'); dk.data_type = 'RGBA'
            nt.links.new(rr.outputs['Result'], dk.inputs['Factor']); nt.links.new(src, dk.inputs[6])
            dk.inputs[7].default_value = (rgb[0] * 0.42, rgb[1] * 0.4, rgb[2] * 0.4, 1); src = dk.outputs[2]
        if under:
            # round 28: hair from lower roots lies underneath and is darker, so the gaps between the outer locks
            # show depth (the photo's blonde has darker under-layers; one shade everywhere read as a flat sheet)
            ua = nt.nodes.new('ShaderNodeAttribute'); ua.attribute_name = 'under'
            ur = nt.nodes.new('ShaderNodeMapRange'); ur.inputs['To Min'].default_value = 1.0; ur.inputs['To Max'].default_value = 1 - under
            nt.links.new(ua.outputs['Fac'], ur.inputs['Value'])
            um = nt.nodes.new('ShaderNodeMix'); um.data_type = 'RGBA'; um.blend_type = 'MULTIPLY'; um.inputs['Factor'].default_value = 1
            nt.links.new(src, um.inputs[6]); nt.links.new(ur.outputs['Result'], um.inputs[7]); src = um.outputs[2]
        nt.links.new(src, h.inputs['Color'])
    nt.links.new(h.outputs[0], out.inputs['Surface'])
    return m


def _brow_material(melanin, ash=0.5):
    """Brows as a set colour (the melanin model made them orange at brow-like darkness)."""
    m = _hair_material('brows', melanin, 0.0, 0.4)
    h = [n for n in m.node_tree.nodes if n.bl_idname == 'ShaderNodeBsdfHairPrincipled'][0]
    h.parametrization = 'COLOR'
    t = max(0.0, min(1.0, melanin))
    a, b = (0.36, 0.27, 0.19), (0.025, 0.018, 0.014)
    rgb = [x + (y - x) * t ** 0.35 for x, y in zip(a, b)]
    rgb = [rgb[0] * (1 - 0.08 * ash), rgb[1] * (1 - 0.03 * ash), rgb[2]]
    h.inputs['Color'].default_value = (*rgb, 1)
    return m


def _make_curves(name, strands, radius_root, radius_tip, mat, lock=None, under=None):
    """strands: array (n, k, 3) of points; lock: optional 0..1 value per strand (shade of its lock)."""
    n, k, _ = strands.shape
    hc = bpy.data.hair_curves.new(name)
    hc.add_curves([k] * n)
    hc.attributes['position'].data.foreach_set('vector', strands.reshape(-1).astype(np.float32))
    rad = hc.attributes.get('radius') or hc.attributes.new('radius', 'FLOAT', 'POINT')
    t = np.tile(np.linspace(0, 1, k), n)
    rad.data.foreach_set('value', (radius_root + (radius_tip - radius_root) * t).astype(np.float32))
    if lock is not None:
        la = hc.attributes.new('lock', 'FLOAT', 'CURVE')
        la.data.foreach_set('value', lock.astype(np.float32))
    if under is not None:
        ua = hc.attributes.new('under', 'FLOAT', 'CURVE')
        ua.data.foreach_set('value', under.astype(np.float32))
    hc.materials.append(mat)
    o = bpy.data.objects.new(name, hc)
    bpy.context.scene.collection.objects.link(o)
    return o


def _sample_triangles(verts, tris, weights, n, rng):
    a, b, c = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) * 0.5 * weights
    pick = rng.choice(len(tris), size=n, p=area / area.sum())
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1; u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    p = a[pick] + (b[pick] - a[pick]) * u[:, None] + (c[pick] - a[pick]) * v[:, None]
    nrm = np.cross(b[pick] - a[pick], c[pick] - a[pick])
    nrm /= np.linalg.norm(nrm, axis=1)[:, None]
    return p, nrm


def build_hair(spec, body, L, seed=7):
    hs = spec['hair']
    rng = np.random.default_rng(seed)
    ec = (L['eye_l'] + L['eye_r']) / 2
    me = body.data
    V = np.array([v.co[:] for v in me.vertices])
    me.calc_loop_triangles()
    T = np.array([t.vertices[:] for t in me.loop_triangles])

    # --- scalp: where hair is allowed to grow (hairline follows the head shape)
    cen = V[T].mean(axis=1)
    rel = cen - ec
    front = np.clip((rel[:, 1] - 0.02) / 0.13, 0, 1)            # 0 at forehead, 1 at back of head
    # metres above eye level; at the temples the hair comes further down (a high, straight hairline showed a
    # broad bare forehead that read as masculine)
    side_ = np.clip((np.abs(rel[:, 0]) - 0.035) / 0.03, 0, 1)
    hairline = hs.get('hairline', 0.062) - front * 0.15 - hs.get('temple_drop', 0.035) * side_ * (1 - front)
    ears = (np.abs(rel[:, 0]) > 0.068) & (rel[:, 2] < 0.025) & (rel[:, 1] < 0.03)
    scalp = (rel[:, 2] > hairline - 0.006) & (rel[:, 2] > -0.10) & ~ears & (rel[:, 2] < 0.2)
    # soft hairline: density fades in over ~1.5 cm, like real baby hairs, instead of a hard edge
    w = scalp * np.clip((rel[:, 2] - hairline + 0.006) / 0.015, 0.08, 1.0)

    # ears: hair has to fall OUTSIDE them, otherwise the ear pokes through as a flat pale shape
    rv = V - ec
    ear_box = (np.abs(rv[:, 0]) > 0.06) & (rv[:, 2] > -0.05) & (rv[:, 2] < 0.03) & (rv[:, 1] > -0.01) & (rv[:, 1] < 0.08)
    ear_x = float(np.abs(rv[ear_box, 0]).max()) if ear_box.any() else 0.085
    head_c = np.array([0.0, ec[1] + 0.085, ec[2] + 0.02])
    head_r = np.array([0.083, 0.105, 0.115])
    # fit the hair shell to HER skull (top, back and sides): the fixed shell sat 2 cm behind and 1 cm above
    # the skull and narrower than it, so the hair made a tall, deep dome at the crown ("cone head" in profile)
    sk = (rv[:, 2] > 0.0) & (np.abs(rv[:, 0]) < 0.12) & (rv[:, 1] > 0.0)
    if sk.sum() > 50 and hs.get('fit_skull', True):
        top, back, wide = rv[sk, 2].max() + 0.003, rv[sk, 1].max() + 0.003, np.abs(rv[sk, 0]).max() + 0.002
        y0, z0 = -0.02, -0.095                     # the shell's front and bottom stay where they were
        head_c = np.array([0.0, ec[1] + (y0 + back) / 2, ec[2] + (z0 + top) / 2])
        head_r = np.array([wide, (back - y0) / 2, (top - z0) / 2])
        print('MB:INFO hair shell fitted to the skull: top %.3f back %.3f half-width %.3f' % (top, back, wide), flush=True)

    def push_out(p, extra):
        q = (p - head_c) / (head_r + extra[:, None])
        d = np.linalg.norm(q, axis=1)
        inside = d < 1.0
        p[inside] = head_c + (q[inside] / d[inside, None]) * (head_r + extra[inside, None])
        # below the cheekbones the lengths fall close to her head and neck, as in the photos; without this they
        # kept the width they had at the ears and hung as a wide tent around the face
        nw = hs.get('narrow', 0.35)
        if nw:
            rzn = p[:, 2] - ec[2]; ryn = p[:, 1] - ec[1]
            wn = nw * np.clip((-0.03 - rzn) / 0.08, 0, 1) * np.clip((0.10 - ryn) / 0.04, 0, 1)
            limx = hs.get('narrow_x', 0.092) + extra
            axn = np.abs(p[:, 0] - ec[0])
            over = axn > limx
            p[over, 0] = ec[0] + np.sign(p[over, 0] - ec[0]) * (axn[over] - (axn[over] - limx[over]) * wn[over])
        # neck / shoulders: keep strands out of a soft cylinder around the neck
        nc = np.array([0.0, ec[1] + 0.07])
        below = p[:, 2] < ec[2] - 0.06
        v2 = p[:, :2] - nc
        rr = np.linalg.norm(v2, axis=1)
        lim = 0.075 + extra
        bad = below & (rr < lim)
        p[bad, :2] = nc + v2[bad] / rr[bad, None] * lim[bad, None]
        rz0 = p[:, 2] - ec[2]; ry0 = p[:, 1] - ec[1]
        # soft ear zone: hair eases out over the ear and back in well below it; a hard box made a step at
        # the temples and a dark gap under the ear where the hair snapped back in
        wz = np.clip((rz0 + 0.15) / 0.09, 0, 1) * np.clip((0.075 - rz0) / 0.04, 0, 1)
        wy = np.clip((ry0 + 0.012) / 0.012, 0, 1) * np.clip((0.11 - ry0) / 0.02, 0, 1)
        we = wz * wy
        ax = np.abs(p[:, 0] - ec[0])
        lim_e = ear_x + 0.003 + extra
        tgt = ax + (lim_e - ax) * we
        inear = (we > 0) & (ax < tgt)
        p[inear, 0] = ec[0] + np.sign(p[inear, 0] - ec[0] + 1e-6) * tgt[inear]
        # keep the face clear: strands in front of the face are pushed out to the sides
        rz = p[:, 2] - ec[2]
        face = (rz > -0.14) & (rz < 0.05) & (p[:, 1] < ec[1] + 0.02)
        half = 0.066 + extra
        inface = face & (np.abs(p[:, 0]) < half)
        p[inface, 0] = np.sign(p[inface, 0] + 1e-6) * half[inface]
        # beside the face the hair lies along the cheek, not in a flat curtain out in front of it
        ylim = ec[1] + 0.02 + 0.03 * np.clip((-0.01 - rz) / 0.07, 0, 1)   # below the eyes the hair eases behind the cheek (a sudden step bent locks into loops)
        p[inface, 1] = np.maximum(p[inface, 1], ylim[inface])   # profile views show her cheek, not a veil of hair
        # 1.7.4: hair beside the cheek lies back toward the ear, so a profile shows her cheek as in the reference
        # (it hung over the cheek like a veil); seen from the front it still frames the face
        cc = hs.get('cheek_clear', 0.0)   # 1.7.5: off by default; 0.04 puffed the hair out at the temple in front views
        if cc:
            ax2 = np.abs(p[:, 0] - ec[0])
            wv = np.clip((0.03 - rz) / 0.03, 0, 1) * np.clip((rz + 0.15) / 0.04, 0, 1)
            beside = (wv > 0) & (ax2 >= half) & (ax2 < half + 0.045)
            ylim3 = ec[1] + 0.02 + cc * wv
            mc = beside & (p[:, 1] < ylim3)
            p[mc, 1] = ylim3[mc]
        return p

    # --- guide strands
    ng, k = 2500, 28
    roots, nrm = _sample_triangles(V, T, w, ng, rng)
    length = hs['length_m'] * (0.85 + 0.3 * rng.random(ng))
    # short at the forehead (face-framing), longer at the back
    seg = length / (k - 1)
    # layered like real hair: strands from higher roots lie OUTSIDE the ones from lower roots, so the hair
    # from the crown covers where lower hair leaves the scalp (equal or random layers showed as stacked ridges)
    hz = (roots[:, 2] - roots[:, 2].min()) / (np.ptp(roots[:, 2]) + 1e-9)
    extra = 0.0015 + hs.get('crown_lift', 0.0028) * hz + 0.001 * rng.random(ng)   # lies close to the head; more read as a puffy helmet
    part_x = {'center': 0.0, 'left': 0.028, 'right': -0.028}.get(hs.get('part', 'center'), 0.0)
    side = np.sign(roots[:, 0] - ec[0] - part_x + 1e-6)
    frontness = np.clip(1 - (roots[:, 1] - ec[1]) / 0.12, 0, 1)
    backness = np.clip((roots[:, 1] - ec[1] - 0.07) / 0.07, 0, 1)
    # comb direction: away from the parting at the front/top, straight down at the back; lying ON the scalp
    sideness = np.clip((np.abs(roots[:, 0] - ec[0]) - 0.045) / 0.03, 0, 1)   # roots on the sides of the head just fall
    want = np.stack([side * (1 - backness) * (1 - 0.8 * sideness) * 0.7, 0.25 * backness + 0.8 * frontness,
                     -0.5 - 0.5 * backness + 0.35 * frontness], 1)
    tang = want - nrm * np.sum(want * nrm, axis=1)[:, None]
    d = tang / (np.linalg.norm(tang, axis=1)[:, None] + 1e-9) + nrm * 0.08
    d /= np.linalg.norm(d, axis=1)[:, None]
    g = np.zeros((ng, k, 3)); g[:, 0] = roots
    p = roots + nrm * 0.0015
    bvh = bvh_of(body)
    shoulder_z = L['joints']['joint-l-shoulder'][2]
    tuck = hs.get('tuck', 0.3)
    front_strand = (frontness > hs.get('front_depth', 0.35)) & (rng.random(ng) < hs.get('front', 0.9))   # the front half of the hair falls in front of the shoulders, as in the photo (round 23; most went behind)
    for i in range(1, k):
        d = d * 0.76 + np.array([0, 0, -1.0]) * 0.24
        low = p[:, 2] < shoulder_z + 0.06
        d[:, 1] += np.where(front_strand, -0.035, 0.035) * low   # front lengths fall over the chest, the rest down her back
        # tuck: side hair that is not a front lock sweeps back behind the ear and the neck from ear level down,
        # so the jaw, neck and collarbones show as in the photos (it hung as a curtain over the side of the face)
        if tuck:
            below_ear = np.clip((ec[2] - 0.0 - p[:, 2]) / 0.06, 0, 1)
            sideish = np.clip((np.abs(p[:, 0] - ec[0]) - 0.03) / 0.03, 0, 1)
            d[:, 1] += tuck * 0.12 * below_ear * sideish * ~front_strand
        d /= np.linalg.norm(d, axis=1)[:, None]
        prev = p
        p = p + d * seg[:, None]
        p = push_out(p, extra)
        if tuck:   # side hair goes BEHIND the jaw and the ear from ear level down (photos show her jawline and neck)
            rz_ = p[:, 2] - ec[2]
            ramp = np.clip((-0.01 - rz_) / 0.05, 0, 1) * np.clip((np.abs(p[:, 0] - ec[0]) - 0.04) / 0.02, 0, 1)
            neck_ = np.clip((-0.08 - rz_) / 0.06, 0, 1)   # below the jaw: back past the neck, onto her back
            ylim2 = ec[1] + 0.02 + tuck * (0.075 + 0.07 * neck_) * ramp
            m_ = ~front_strand & (p[:, 1] < ylim2) & (i >= 3)
            # ease back over several steps (a full jump in one step flung strands up and back into spikes)
            p[m_, 1] = np.minimum(ylim2[m_], p[m_, 1] + 0.5 * seg[m_])
        # collide with her body (shoulders, chest, back) so hair rests on her instead of passing through
        for j in range(ng):
            loc, nor, _, dist = bvh.find_nearest(Vector(p[j]))
            if loc is None:
                continue
            off = Vector(p[j]) - loc
            gap = 0.002 + extra[j] * 0.3
            if dist < 0.03 and off.dot(nor) < gap:
                np_ = loc + nor * gap
                if (Vector(np_) - Vector(p[j])).length < 0.015:   # ignore far, wrong-side surfaces
                    p[j] = np_
        g[:, i] = p
        # the strand keeps heading the way it actually moved: if it kept its old heading after being pushed
        # aside, it sprang back once the push let go (below the ear, past the cheek) and bent into a loop
        mv = p - prev
        mvn = np.linalg.norm(mv, axis=1)[:, None]
        d = np.where(mvn > 1e-6, mv / (mvn + 1e-12), d)
    # iron out remaining kinks: a few passes of neighbour averaging along each strand, re-checked against the head
    for _ in range(hs.get('kink_smooth', 3)):
        g[:, 1:-1] = 0.5 * g[:, 1:-1] + 0.25 * (g[:, :-2] + g[:, 2:])
        for i in range(1, k):
            g[:, i] = push_out(g[:, i].copy(), extra)

    # --- children clump around guides
    nc_ = hs['count']
    croots, _ = _sample_triangles(V, T, w, nc_, rng)
    from mathutils.kdtree import KDTree
    kd = KDTree(ng)
    for i, r in enumerate(roots):
        kd.insert(r, i)
    kd.balance()
    # neighbouring guides lie together: average each guide's path with its nearest neighbours, so the
    # hair reads as one combed surface instead of stacked rows/ridges at the crown and sides
    sm = hs.get('guide_smooth', 0.6)
    if sm:
        nb = np.array([[n[1] for n in kd.find_n(r, 7)] for r in roots])
        rel = g - roots[:, None, :]
        avg = rel[nb].mean(axis=1)
        tw = np.linspace(0, 1, k)[None, :, None]
        wsm = sm * (1 - 0.6 * tw)   # strongest near the scalp, locks still separate toward the ends
        g = roots[:, None, :] + rel * (1 - wsm) + avg * wsm
        g[:, 1:] = np.array([push_out(g[:, i].copy(), extra) for i in range(1, k)]).transpose(1, 0, 2)
    nearest = np.array([kd.find(c)[1] for c in croots])
    off = croots - roots[nearest]
    t = np.linspace(0, 1, k)[None, :, None]
    clump = 1 - 0.85 * t ** 0.8   # locks gather toward the ends
    kids = g[nearest] + off[:, None, :] * clump
    wave = hs.get('wave', 0.0)
    if wave:
        phase = rng.random(nc_)[:, None] * 6.28
        kids[:, :, 0] += wave * np.sin(t[..., 0] * 14 + phase) * t[..., 0]
        kids[:, :, 1] += wave * np.cos(t[..., 0] * 14 + phase) * t[..., 0]
    # each lock gets its own gentle drift, so the hair separates into locks instead of one smooth sheet
    gk = rng.normal(0, 1, (ng, 2, 3)) * np.array([0.007, 0.005, 0.003])
    tt = t[..., 0]
    drift = (gk[:, 0][:, None, :] * np.sin(tt * 3.1)[..., None] + gk[:, 1][:, None, :] * np.sin(tt * 7.3)[..., None])
    kids += drift[nearest] * tt[..., None]
    kids += rng.normal(0, 0.0012, kids.shape) * t
    # strays / flyaways
    kids[:, :, :] += rng.normal(0, 0.003, (nc_, 1, 3)) * (rng.random((nc_, 1, 1)) < 0.03) * t
    mat = _hair_material('hair', hs['color_melanin'], hs['redness'], rough=hs.get('roughness', 0.22), root_melanin=hs.get('root_melanin'),
                         root_len=hs.get('root_fade', 0.16), ash=hs.get('ash', 0.8),
                         lowlights=hs.get('lowlights', 0.8), rgb=hair_rgb(hs), under=hs.get('under', 0.6))
    lock = rng.random(ng) ** 1.3   # more light locks than dark ones
    return _make_curves('hair', kids, 0.00006, 0.000025, mat, lock=lock[nearest], under=(1 - hz)[nearest])


def build_brows_lashes(spec, bvh, L, eyes, seed=11):
    rng = np.random.default_rng(seed)
    ec = (L['eye_l'] + L['eye_r']) / 2
    bs = spec['brows']
    strands = []
    for side, eye in ((1, L['eye_l']), (-1, L['eye_r'])):
        # 1.7.1: fuller (x1.3 hairs), lower and a bit darker brows (x1.85 and melanin 0.68 read as drawn-on bars), as in the reference close-up; 1300 hairs read thin and faint
        n = int(bs['count'] * bs.get('density', 1.3)) // 2
        u = rng.random(n)                                  # 0 = inner end, 1 = tail
        # round 22: a narrower band (spread 0.9 mm) of shorter hairs (5-8 mm); wider and longer read as a fuzzy smudge
        x = eye[0] + side * (-0.019 + 0.040 * u)
        arch = 0.0055 * np.sin(np.clip(u, 0, 1) * np.pi * 0.85)
        z = eye[2] + bs.get('lift', 0.009) + arch + rng.normal(0, bs.get('spread', 0.0011) * (1.2 - u * 0.6), n) - 0.004 * u
        for xi, zi, ui in zip(x, z, u):
            loc, nor = surface_from_front(bvh, xi, zi)
            if loc is None:
                continue
            dirv = Vector((side * (0.4 + ui), 0, 0.7 - ui * 0.9)).normalized()
            dirv = (dirv - nor * dirv.dot(nor)).normalized()
            ln = bs.get('hair_len', 0.005) * (1 + 0.57 * rng.random())
            pts = [loc + nor * 0.0002 + (dirv * ln * f) + nor * (0.0006 * f) for f in np.linspace(0, 1, 5)]
            strands.append([tuple(p) for p in pts])
    brows = _make_curves('brows', np.array(strands), 0.00006, 0.000015,
                         _brow_material(max(bs['melanin'], bs.get('melanin_min', 0.55)), spec['hair'].get('ash', 0.8)))

    # lashes: find the upper lid edge by scanning down to where the eyeball shows
    lash = []
    eye_names = {e.name for e in eyes}
    ls = spec.get('lashes', {})
    for side, eye in ((1, L['eye_l']), (-1, L['eye_r'])):
        for a in np.linspace(-0.9, 0.9, int(ls.get('density', 85))):
            x = eye[0] + a * 0.0115
            edge = None
            for zz in np.linspace(eye[2] + 0.012, eye[2] - 0.004, 60):
                hit = bpy.context.scene.ray_cast(bpy.context.evaluated_depsgraph_get(), Vector((x, -1, zz)), Vector((0, 1, 0)))
                if hit[0] and (hit[4].name in eye_names or hit[4].name.endswith('-cornea')):
                    edge = (hit[1], zz)
                    break
            if edge is None:
                continue
            # root the lashes IN the lid margin (the skin just above the opening), not behind it on the eyeball,
            # otherwise they poke out above the lid as a floating dark bar
            lid = bpy.context.scene.ray_cast(bpy.context.evaluated_depsgraph_get(), Vector((x, -1, edge[1] + 0.0009)), Vector((0, 1, 0)))
            ry = (lid[1].y + 0.0004) if (lid[0] and lid[4].name not in eye_names and not lid[4].name.endswith('-cornea')) else edge[0].y - 0.0006
            # real lashes: 2 rows, uneven lengths and angles, longest just past the middle toward the outer
            # corner, and the tips gather into small clumps (perfectly even fans read as CG)
            for j in range(2):
                if rng.random() < 0.08:
                    continue
                p0 = Vector((x + rng.normal(0, 0.00025), ry + j * 0.0003, edge[1] + 0.0006 + j * 0.0002))
                outer = side * a   # +1 at the outer corner
                ln = ls.get('len', 1.0) * (0.0048 + 0.0018 * rng.random()) * (1 - 0.55 * abs(a) ** 2.2) * (1 + 0.15 * max(outer, 0))
                out = Vector((outer * 0.35 + rng.normal(0, 0.08), -1.0, ls.get('tilt', -0.05) + rng.normal(0, 0.08))).normalized()
                curl = ls.get('curl', 0.6) + rng.normal(0, 0.12)
                cn = ls.get('clumps', 14.0); clump_c = round(a * cn) / cn   # nearby lashes share a clump centre
                pull = Vector(((eye[0] + clump_c * 0.0115) - x, 0, 0)) * ls.get('clump', 0.35)
                pts = [p0 + out * ln * f + Vector((0, 0, 1)) * ln * (f ** 2) * curl + pull * f ** 1.5
                       for f in np.linspace(0, 1, 6)]
                lash.append([tuple(q) for q in pts])
    lower = []
    # sparse short lower lashes, pointing down and out
    for side, eye in ((1, L['eye_l']), (-1, L['eye_r'])):
        for a in np.linspace(-0.75, 0.85, 34):
            if rng.random() < 0.3:
                continue
            x = eye[0] + a * 0.0115
            edge = None
            for zz in np.linspace(eye[2] - 0.012, eye[2] + 0.004, 60):
                hit = bpy.context.scene.ray_cast(bpy.context.evaluated_depsgraph_get(), Vector((x, -1, zz)), Vector((0, 1, 0)))
                if hit[0] and (hit[4].name in eye_names or hit[4].name.endswith('-cornea')):
                    edge = (hit[1], zz)
                    break
            if edge is None:
                continue
            p0 = Vector((x, edge[0].y - 0.0004, edge[1] - 0.0006))
            ln = 0.0022 + 0.0015 * rng.random()
            out = Vector((side * a * 0.3, -0.8, -1.0)).normalized()
            lower.append([tuple(p0 + out * ln * f) for f in np.linspace(0, 1, 6)])
    lash = lash + lower
    # lashes are much darker than a blonde's brows: dense mid-brown lashes read as an orange brush (round 21)
    lash_mel = float(np.clip(bs['melanin'] + 0.3, ls.get('melanin_min', 0.9), 1.0))   # lashes are darker than blonde brows (light ones read as an orange fringe)
    lashes = _make_curves('lashes', np.array(lash), ls.get('root_r', 0.00006), ls.get('tip_r', 0.00001),
                          _hair_material('lashes', lash_mel, 0.05, 0.5)) if lash else None
    # tear line: a thin film of water along the lower lid where it meets the eye. Every real eye has this
    # tiny wet highlight; without it the lid edge looks dry and painted.
    for side, eye in ((1, L['eye_l']), (-1, L['eye_r'])):
        pts = []
        for a in np.linspace(-0.85, 0.85, 40):
            x = eye[0] + a * 0.0115
            edge = None
            for zz in np.linspace(eye[2] - 0.012, eye[2] + 0.004, 60):
                hit = bpy.context.scene.ray_cast(bpy.context.evaluated_depsgraph_get(), Vector((x, -1, zz)), Vector((0, 1, 0)))
                if hit[0] and (hit[4].name in eye_names or hit[4].name.endswith('-cornea')):
                    edge = (hit[1], zz)
                    break
            if edge is not None:
                pts.append((x, edge[0].y - 0.0002, edge[1] - 0.0002))
        if len(pts) > 4:
            cu = bpy.data.curves.new(f'tearline{side}', 'CURVE'); cu.dimensions = '3D'
            cu.bevel_depth = 0.00035; cu.bevel_resolution = 3
            sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
            for k, p in enumerate(pts):
                sp.points[k].co = (*p, 1)
            m = bpy.data.materials.new('tearline'); m.use_nodes = True
            b = m.node_tree.nodes['Principled BSDF']
            b.inputs['Base Color'].default_value = (0.9, 0.75, 0.72, 1)
            b.inputs['Roughness'].default_value = 0.02
            b.inputs['Transmission Weight'].default_value = 0.9
            b.inputs['IOR'].default_value = 1.336
            cu.materials.append(m)
            o = bpy.data.objects.new(f'tearline{side}', cu); bpy.context.scene.collection.objects.link(o)
    line = None
    if 'make_mesh' in L and spec.get('makeup', {}).get('lash_strip'):
        line, _ = L['make_mesh']('lash-line', [g for g in L['groups'] if g.endswith('eyelashes-2')], True, 1)   # upper lids only
        m = bpy.data.materials.new('lash-line'); m.use_nodes = True
        b = m.node_tree.nodes['Principled BSDF']
        b.inputs['Base Color'].default_value = (0.012, 0.01, 0.01, 1)
        b.inputs['Roughness'].default_value = 0.6
        b.inputs['Alpha'].default_value = spec.get('makeup', {}).get('lash_line', 0.85)
        line.data.materials.append(m)
    return brows, lashes
