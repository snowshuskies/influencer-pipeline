"""STEP 5 - Clothes: a fitted top cut from the body surface itself, so it always fits."""
import numpy as np
import bpy
import bmesh
from mathutils import Vector


def build_top(spec, body, L):
    ec = (L['eye_l'] + L['eye_r']) / 2
    o = body.copy(); o.data = body.data.copy(); o.name = 'top'
    o.modifiers.clear()
    bpy.context.scene.collection.objects.link(o)
    bm = bmesh.new(); bm.from_mesh(o.data)
    kill = []
    aw = L.get('arm_w')
    for f in bm.faces:
        c = f.calc_center_median()
        armf = aw is not None and max(aw[v.index] for v in f.verts) > 0.5
        rel = c.z - ec.z if hasattr(ec, 'z') else c.z - ec[2]
        ax = abs(c.x)
        # torso band from hips to chest, plus two shoulder straps
        # crew-neck T-shirt: torso from hip to neck, short sleeves on the upper arm
        torso = -0.56 < rel < -0.14 and ax < 0.155 and not armf
        sleeve = armf and -0.30 < rel < -0.13 and ax < 0.24
        neck = rel > -0.175 and ax < 0.07
        if not ((torso or sleeve) and not neck):
            kill.append(f)
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    bm.to_mesh(o.data); bm.free()
    sol = o.modifiers.new('thickness', 'SOLIDIFY'); sol.thickness = 0.0025; sol.offset = 1.0
    o.modifiers.new('smooth', 'SUBSURF').render_levels = 2
    disp = o.modifiers.new('push', 'DISPLACE'); disp.strength = 0.002; disp.mid_level = 0.0
    o.modifiers.move(2, 0)

    m = bpy.data.materials.new('cotton'); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*spec['outfit']['color_rgb'], 1)
    b.inputs['Roughness'].default_value = 0.85
    b.inputs['Sheen Weight'].default_value = 0.6
    knit = nt.nodes.new('ShaderNodeTexWave'); knit.inputs['Scale'].default_value = 900
    bump = nt.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.15
    nt.links.new(knit.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], b.inputs['Normal'])
    o.data.materials.clear(); o.data.materials.append(m)
    return o


def build_jeans(spec, body, L):
    ec = L['eye_l']
    o = body.copy(); o.data = body.data.copy(); o.name = 'jeans'
    o.modifiers.clear()
    bpy.context.scene.collection.objects.link(o)
    bm = bmesh.new(); bm.from_mesh(o.data)
    aw = L.get('arm_w')
    def keep(f):
        c = f.calc_center_median()
        armf = aw is not None and max(aw[v.index] for v in f.verts) > 0.2
        return c.z - ec[2] < -0.53 and c.z > 0.09 and abs(c.x) < 0.2 and not armf
    kill = [f for f in bm.faces if not keep(f)]
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    bm.to_mesh(o.data); bm.free()
    disp = o.modifiers.new('push', 'DISPLACE'); disp.strength = 0.004; disp.mid_level = 0.0
    sol = o.modifiers.new('thickness', 'SOLIDIFY'); sol.thickness = 0.003; sol.offset = 1.0
    o.modifiers.new('smooth', 'SUBSURF').render_levels = 2
    m = bpy.data.materials.new('denim'); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*spec['outfit'].get('bottom_rgb', [0.10, 0.15, 0.25]), 1)
    b.inputs['Roughness'].default_value = 0.9
    tw = nt.nodes.new('ShaderNodeTexWave'); tw.inputs['Scale'].default_value = 1500; tw.bands_direction = 'DIAGONAL'
    bump = nt.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.2
    nt.links.new(tw.outputs['Fac'], bump.inputs['Height']); nt.links.new(bump.outputs['Normal'], b.inputs['Normal'])
    o.data.materials.clear(); o.data.materials.append(m)
    return o


def _fabric(name, rgb, rough=0.75, sheen=0.5, scale=700):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*rgb, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Sheen Weight'].default_value = sheen
    b.inputs['Sheen Roughness'].default_value = 0.4
    weave = nt.nodes.new('ShaderNodeTexWave'); weave.inputs['Scale'].default_value = scale
    bump = nt.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.08
    nt.links.new(weave.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


def _cr(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _convex_hull(p):
    """Monotone-chain 2D convex hull (no scipy inside Blender)."""
    p = p[np.lexsort((p[:, 1], p[:, 0]))]
    def half(pts):
        out = []
        for q in pts:
            while len(out) >= 2 and _cr(out[-1] - out[-2], q - out[-2]) <= 0:
                out.pop()
            out.append(q)
        return out
    lo, hi = half(p), half(p[::-1])
    return np.array(lo[:-1] + hi[:-1])


def _box(a, size, axis, wrap=False):
    k = np.ones(size) / size
    pad = size // 2
    a = np.moveaxis(a, axis, 0)
    ap = np.concatenate([a[-pad:], a, a[:pad]]) if wrap else np.concatenate([a[:1].repeat(pad, 0), a, a[-1:].repeat(pad, 0)])
    out = np.stack([np.convolve(ap[:, j], k, 'valid') for j in range(a.shape[1])], 1)
    return np.moveaxis(out, 0, axis)


def _hull_ring(pts2, centre, n):
    """Radius of the 2D convex hull of pts2 in n directions around centre."""
    h = _convex_hull(pts2)
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    dirs = np.stack([np.cos(ang), np.sin(ang)], 1)
    a, b = h - centre, np.roll(h, -1, axis=0) - centre
    r = np.full(n, 0.0)
    for i, d in enumerate(dirs):
        # ray from centre along d against every hull edge
        e = b - a
        den = d[0] * e[:, 1] - d[1] * e[:, 0]
        with np.errstate(divide='ignore', invalid='ignore'):
            t = (a[:, 0] * e[:, 1] - a[:, 1] * e[:, 0]) / den
            u = (a[:, 0] * d[1] - a[:, 1] * d[0]) / den
        ok = (t > 0) & (u >= -1e-9) & (u <= 1 + 1e-9)
        r[i] = t[ok].max() if ok.any() else 0.0
    return r


def _seams(mat, J, cy):
    """Sewn seams as fine grooves: a waist seam and two princess seams at the front."""
    nt = mat.node_tree; b = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(tc.outputs['Object'], sep.inputs[0])
    waist_z = (J['joint-spine-3'][2] + J['joint-spine-2'][2]) / 2 if 'joint-spine-3' in J else J['joint-pelvis'][2] + 0.2
    def groove(socket, centre, width):
        d = nt.nodes.new('ShaderNodeMath'); d.operation = 'SUBTRACT'; d.inputs[1].default_value = centre
        nt.links.new(socket, d.inputs[0])
        a = nt.nodes.new('ShaderNodeMath'); a.operation = 'ABSOLUTE'; nt.links.new(d.outputs[0], a.inputs[0])
        r = nt.nodes.new('ShaderNodeMapRange'); r.inputs['From Min'].default_value = 0; r.inputs['From Max'].default_value = width
        r.inputs['To Min'].default_value = 0; r.inputs['To Max'].default_value = 1
        nt.links.new(a.outputs[0], r.inputs['Value'])
        return r.outputs['Result']
    ax = nt.nodes.new('ShaderNodeMath'); ax.operation = 'ABSOLUTE'; nt.links.new(sep.outputs['X'], ax.inputs[0])
    g1 = groove(sep.outputs['Z'], waist_z, 0.0015)
    g2 = groove(ax.outputs[0], 0.055, 0.0015)
    front = nt.nodes.new('ShaderNodeMath'); front.operation = 'LESS_THAN'; front.inputs[1].default_value = cy
    nt.links.new(sep.outputs['Y'], front.inputs[0])
    inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1
    nt.links.new(g2, inv.inputs[1])
    m2 = nt.nodes.new('ShaderNodeMath'); m2.operation = 'MULTIPLY'
    nt.links.new(inv.outputs[0], m2.inputs[0]); nt.links.new(front.outputs[0], m2.inputs[1])
    inv2 = nt.nodes.new('ShaderNodeMath'); inv2.operation = 'SUBTRACT'; inv2.inputs[0].default_value = 1
    nt.links.new(m2.outputs[0], inv2.inputs[1])
    h = nt.nodes.new('ShaderNodeMath'); h.operation = 'MINIMUM'
    nt.links.new(g1, h.inputs[0]); nt.links.new(inv2.outputs[0], h.inputs[1])
    bump = nt.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.5; bump.inputs['Distance'].default_value = 0.0015
    nt.links.new(h.outputs[0], bump.inputs['Height'])
    old = [l for l in nt.links if l.to_socket == b.inputs['Normal']]
    if old:   # keep the weave bump underneath
        nt.links.new(old[0].from_socket, bump.inputs['Normal'])
    nt.links.new(bump.outputs['Normal'], b.inputs['Normal'])


def build_dress(spec, body, L, bvh):
    """Fitted midi dress, lofted around her body slice by slice: clean lines, always fits.
    Spaghetti straps are traced over the shoulders."""
    o_spec = spec['outfit']
    V = L['verts']; aw = L['arm_w']
    J = L['joints']
    sh_z = J['joint-l-shoulder'][2]
    chest = V[(aw < 0.15) & (V[:, 2] > sh_z - 0.38) & (V[:, 2] < sh_z - 0.08) & (np.abs(V[:, 0]) < 0.12)]
    bust_z = chest[chest[:, 1].argmin(), 2]            # most forward point of the bust
    # straight neckline well above the bust (modest), never above the armpits
    # 1.7.0: 3 cm higher by default; the half-body reference's neckline sits close under the shoulders
    top_z = min(bust_z + 0.085, sh_z - 0.065) - o_spec.get('neckline_drop_m', -0.03)
    hem_z = J['joint-l-knee'][2] - o_spec.get('hem_below_knee_m', 0.18)   # 1.7.2: mid-calf midi, as in the full-body reference (0.08 sat just under the knee)
    torso = V[(aw < 0.15) & (L['foot_w'] < 0.1)]
    n, step = 160, 0.008
    zs = np.arange(hem_z, top_z + 1e-6, step)
    cy = np.median(torso[(torso[:, 2] > top_z - 0.3) & (torso[:, 2] < top_z), 1])
    centre = np.array([0.0, cy])
    rings = []
    for z in zs:
        band = torso[np.abs(torso[:, 2] - z) < step * 1.5][:, :2]
        rings.append(_hull_ring(band, centre, n))
    R = np.array(rings)
    # smooth up/down so the fabric skims rather than clings, a touch of ease
    R = _box(np.maximum(_box(R, 7, 0), R), 5, 0) + 0.006
    R = _box(R, 3, 1, wrap=True)
    # the top edge hugs her (elastic bodice): no gap where you can see inside the dress
    raw = _box(np.array(rings), 3, 1, wrap=True)
    for j, z in enumerate(zs):
        k = np.clip((z - (top_z - 0.05)) / 0.05, 0, 1)
        if k > 0:
            R[j] = R[j] * (1 - k) + np.minimum(R[j], raw[j] + 0.0025) * k
    # skirt: straight from the hips down (pencil), slight flare at the hem
    hip_i = int(np.argmax(R[: len(zs) // 2].mean(axis=1)))
    for i in range(hip_i):
        frac = (hip_i - i) / max(1, hip_i)
        R[i] = np.maximum(R[i], R[hip_i] * (1 + 0.04 * frac ** 2))
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    # fabric lies flat over the tummy: from the hips up to the waist, the front can't bulge out
    top_i = hip_i + int((len(zs) - hip_i) * 0.6)
    for i in np.where(np.sin(ang) < -0.2)[0]:
        col = R[hip_i:top_i, i]
        if len(col) > 2:
            w = int(np.argmin(col))
            line = np.linspace(col[0], col[w], w + 1)
            R[hip_i:hip_i + w + 1, i] = np.minimum(col[:w + 1], line)
    # soft vertical folds that open up towards the hem (real fabric hangs in waves, not a perfect tube)
    rng = np.random.default_rng(5)
    hz = np.clip((zs[hip_i] - zs) / max(1e-6, zs[hip_i] - zs[0]), 0, 1)[:, None]
    folds = np.zeros_like(R)
    for k, a_ in ((7, 0.0035), (11, 0.002), (17, 0.0009)):
        ph = rng.random() * 6.28
        folds += a_ * np.sin(k * ang[None, :] + ph + 0.6 * np.sin(zs[:, None] * 9 + k))
    R = R + folds * hz ** 1.3 * o_spec.get('folds', 1.0)
    # soft horizontal tension creases at the waist and under the bust, where a fitted dress always gathers
    waist_i = hip_i + int(np.argmin(R[hip_i:top_i].mean(axis=1))) if top_i > hip_i + 1 else hip_i
    zw = zs[waist_i]
    for zc, width, amp in ((zw, 0.05, 0.0012), (zw + 0.11, 0.03, 0.0008)):
        env = np.exp(-((zs - zc) / width) ** 2)[:, None]
        crease = np.sin(zs[:, None] * 260 + 0.8 * np.sin(ang[None, :] * 3)) * (0.6 + 0.4 * np.sin(ang[None, :] * 2 + 1.0))
        R = R + amp * env * crease * o_spec.get('folds', 1.0)
    # 1.7.3: folds never cut into her: a fuller calf or thigh poked through the skirt as a skin-coloured hole
    legs = V[(aw < 0.5) & (L['foot_w'] < 0.1)]
    for j in range(hip_i + 1):
        band = legs[np.abs(legs[:, 2] - zs[j]) < 0.03][:, :2]   # the base mesh rows are ~2.5 cm apart on the legs
        if len(band) > 2:
            R[j] = np.maximum(R[j], _hull_ring(band, centre, n) + 0.008)
    print('MB:INFO skirt clears the legs below the hips', flush=True)
    verts, faces = [], []
    for j, z in enumerate(zs):
        for i in range(n):
            verts.append((centre[0] + R[j, i] * np.cos(ang[i]), centre[1] + R[j, i] * np.sin(ang[i]), z))
    for j in range(len(zs) - 1):
        for i in range(n):
            a, b = j * n + i, j * n + (i + 1) % n
            faces.append((a, b, b + n, a + n))
    me = bpy.data.meshes.new('dress'); me.from_pydata(verts, [], faces); me.update()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new('dress', me); bpy.context.scene.collection.objects.link(o)
    sol = o.modifiers.new('thickness', 'SOLIDIFY'); sol.thickness = 0.0025; sol.offset = 1.0
    o.modifiers.new('smooth', 'SUBSURF').render_levels = 1
    # soft, uneven drape (no fabric is perfectly smooth)
    tex = bpy.data.textures.new('drape', 'CLOUDS'); tex.noise_scale = 0.06; tex.noise_depth = 2
    dp = o.modifiers.new('drape', 'DISPLACE'); dp.texture = tex; dp.strength = 0.003; dp.mid_level = 0.5
    o.modifiers.move(len(o.modifiers) - 1, 0)
    # a smooth woven crepe: a soft sheen at grazing angles and a faint highlight (it read as matte felt)
    mat = _fabric('dress', o_spec.get('color_rgb', [0.25, 0.33, 0.48]), rough=0.62, sheen=0.55, scale=1400)
    mat.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value = 0.3
    _seams(mat, J, cy)
    o.data.materials.append(mat)

    # spaghetti straps over each shoulder
    for side in (1, -1):
        x = side * 0.1   # over the middle of the collarbone, not hugging the neck
        sh_z = J['joint-l-shoulder'][2]
        cpts = []
        for phi in np.linspace(0, np.pi, 40):
            d = Vector((0, -np.cos(phi), np.sin(phi)))
            start = Vector((x, cy, top_z)) + d * 0.6
            loc, nor, _, _ = bvh.ray_cast(start, -d)
            if loc is None:
                continue
            if loc.z < sh_z + 0.03:
                cpts.append(loc + nor * 0.0025)
        cpts = [p for p in cpts if p.z >= top_z - 0.01]
        if len(cpts) < 3:
            continue
        cu = bpy.data.curves.new(f'strap{side}', 'CURVE'); cu.dimensions = '3D'
        cu.bevel_depth = 0.0022; cu.bevel_resolution = 2
        sp = cu.splines.new('POLY'); sp.points.add(len(cpts) - 1)
        for k, p in enumerate(cpts):
            sp.points[k].co = (*p, 1)
        so = bpy.data.objects.new(f'strap{side}', cu); bpy.context.scene.collection.objects.link(so)
        cu.materials.append(mat)
    return o


def _pump(V, fw, side, ank):
    """Lofts a pump around one foot: closed toe box, heel counter, open over the instep."""
    sel = (fw > 0.6) & (np.sign(V[:, 0]) == side) & (V[:, 2] < ank[2] - 0.02)
    F = V[sel]
    tip = F[F[:, 1].argmin()]
    back = F[F[:, 1] > np.percentile(F[:, 1], 97)].mean(axis=0)
    a = tip - back; length = np.linalg.norm(a); a /= length
    up = np.array([0, 0, 1.0]) - a * a[2]; up /= np.linalg.norm(up)
    sd = np.cross(a, up)
    t = (F - back) @ a
    loc2 = np.stack([(F - back) @ sd, (F - back) @ up], 1)
    n, step = 56, 0.006
    ts = np.arange(-0.004, length + 1e-6, step)
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    dirs = np.stack([np.cos(ang), np.sin(ang)], 1)
    rings, centres = [], []
    for tt in ts:
        m = np.abs(t - tt) < step
        if m.sum() < 4:
            continue
        P = loc2[m]; c = P.mean(axis=0)
        rings.append(_hull_ring(P, c, n)); centres.append((tt, c))
    # smooth the slice centres too, then re-measure every slice around its smoothed centre
    C = _box(np.array([c for _, c in centres]), 7, 0)
    rings = []
    for j, (tt, _) in enumerate(centres):
        m = np.abs(t - tt) < step
        rings.append(_hull_ring(loc2[m], C[j], n) + 0.004)
        centres[j] = (tt, C[j])
    R = np.array(rings)
    R = _box(_box(np.maximum(_box(R, 7, 0), R), 7, 0), 9, 1, wrap=True)   # one smooth last, not toe-by-toe lumps
    # sleek last: the front third tapers to a soft point, a smooth toe box instead of toe shapes
    for j, (tt, c) in enumerate(centres):
        if tt / length > 0.62:
            R[j] = np.maximum(R[j], R[j].mean() * 0.6 + R[j] * 0.4)   # rounder, never smaller: toes stay inside
    # pointed toe: a few rings past the toes that narrow to a soft point near the sole
    sole0 = loc2[:, 1].min()
    lastR, (lt, lc) = R[-1], centres[-1]
    extra_rings = []
    for k in range(1, 6):
        f = k / 5
        c = np.array([lc[0], lc[1] + (sole0 + 0.008 - lc[1]) * f])
        extra_rings.append(lastR * (1 - 0.8 * f ** 1.3) * np.array([1.0] * n))
        centres.append((lt + 0.006 * k, c))
    R = np.vstack([R] + extra_rings)
    sole = loc2[:, 1].min()
    verts, keep = [], []
    for j, (tt, c) in enumerate(centres):
        frac = tt / length
        topline = 0.050 if frac < 0.15 else (0.030 if frac < 0.62 else 1.0)
        for i in range(n):
            p2 = c + dirs[i] * R[j, i]
            verts.append(back + a * tt + sd * p2[0] + up * p2[1])
            keep.append(p2[1] - sole < topline)
    faces = []
    for j in range(len(centres) - 1):
        for i in range(n):
            q = (j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)
            if all(keep[k] for k in q):
                faces.append(q)
    # round toe cap
    tipv = len(verts); verts.append(back + a * (centres[-1][0] + 0.004) + sd * centres[-1][1][0] + up * centres[-1][1][1])
    last = (len(centres) - 1) * n
    faces += [(last + i, last + (i + 1) % n, tipv) for i in range(n)]
    # back of the heel: close the first ring
    first = len(verts); verts.append(back + sd * centres[0][1][0] + up * centres[0][1][1] - a * 0.003)
    faces += [((i + 1) % n, i, first) for i in range(n) if keep[i] and keep[(i + 1) % n]]
    return verts, faces, back, a, up, sole


def build_heels(spec, body, L):
    """Closed-toe pumps (lofted around each foot) with stiletto heels."""
    sh = spec.get('shoes', {})
    if not sh.get('heel_cm'):
        return None
    J = L['joints']; fw = L['foot_w']; V = L['verts']
    m = bpy.data.materials.new('patent'); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*sh.get('rgb', [0.03, 0.025, 0.025]), 1)
    b.inputs['Roughness'].default_value = sh.get('roughness', 0.3)
    b.inputs['Coat Weight'].default_value = 0.5
    out = []
    for side, s in (('l', 1), ('r', -1)):
        verts, faces, back, a, up, sole = _pump(V, fw, s, J[f'joint-{side}-ankle'])
        me = bpy.data.meshes.new(f'shoe-{side}'); me.from_pydata([tuple(v) for v in verts], [], faces); me.update()
        for p in me.polygons:
            p.use_smooth = True
        o = bpy.data.objects.new(f'shoe-{side}', me); bpy.context.scene.collection.objects.link(o)
        sol = o.modifiers.new('thickness', 'SOLIDIFY'); sol.thickness = 0.0025; sol.offset = 1.0
        o.modifiers.new('smooth', 'SUBSURF').render_levels = 2
        me.materials.append(m)
        # stiletto under the heel
        hp = back + up * (sole + 0.004) + a * 0.012
        top = max(0.02, hp[2])
        bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.0045, radius2=0.010, depth=top,
                                        location=(hp[0], hp[1], top / 2))
        st = bpy.context.active_object; st.name = f'stiletto-{side}'
        st.data.materials.append(m)
        bpy.ops.object.shade_smooth()
        out.append(o)
    return out
