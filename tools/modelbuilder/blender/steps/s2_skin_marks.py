"""STEP 2 - Skin and identity marks (moles, freckles, blush, lips).

Every mark is pinned to an exact spot on the 3D head (measured in mm from
the centre of the face), so it can never move, vanish or swap sides
between photos. That is the "mark map" rule, enforced by code.
"""
import numpy as np
import bpy
from mathutils import Vector
from util import node, link, new_material, surface_from_front
import os


SKIN_DIRS = [os.environ.get('INSTAHOOR_SKINS', ''), r'C:\Instahoor\Assets\skins01\skins',
             os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'skins')]


def pick_photo_skin(spec):
    """Finds the CC0 MakeHuman photo skin for her (downloaded once by the laptop sync). None = procedural only."""
    s = spec.get('skin', {})
    want = s.get('photo', 'auto')
    if want in (None, '', 'none'):
        return None
    dirs = [d for d in [s.get('photo_dir', '')] + SKIN_DIRS if d and os.path.isdir(d)]
    if not dirs:
        return None
    if want == 'auto':
        eth = spec.get('body', {}).get('ethnicity', {})
        fr = spec.get('freckles', {}).get('amount', 0)
        if eth.get('african', 0) > 0.5:
            want = 'callharvey3d_midtoned_female'
        elif fr >= 0.3:
            want = 'toigo_light_skin_female_freckles'
        else:
            want = 'onlytheghosts_young_eurasian_female'
    if 'genitals' in want:
        return None
    for d in dirs:
        folder = os.path.join(d, want)
        if os.path.isdir(folder):
            pngs = sorted(f for f in os.listdir(folder) if f.lower().endswith(('.png', '.jpg')) and 'thumb' not in f.lower())
            if pngs:
                return os.path.join(folder, pngs[0])
    return None


def _photo_gain(img, tone):
    """Per-channel gain that moves the photo skin's typical colour onto her tone (keeps all its detail)."""
    px = np.empty(len(img.pixels), dtype=np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(-1, 4)[::7, :3]
    if img.colorspace_settings.name == 'sRGB' and not img.is_float:
        px = np.where(px <= 0.04045, px / 12.92, ((px + 0.055) / 1.055) ** 2.4)
    med = np.maximum(np.median(px, axis=0), 1e-3)
    return tuple(float(min(4.0, t / m)) for t, m in zip(tone, med))


def _spot(nt, coord, centre, radius, soft, loc):
    """Returns a 0..1 mask: 1 inside a round spot at `centre`."""
    d = node(nt, 'ShaderNodeVectorMath', loc)
    d.operation = 'DISTANCE'
    d.inputs[1].default_value = centre
    link(nt, coord, d.inputs[0])
    m = node(nt, 'ShaderNodeMapRange', (loc[0] + 180, loc[1]))
    m.inputs['From Min'].default_value = radius
    m.inputs['From Max'].default_value = radius + soft
    m.inputs['To Min'].default_value = 1.0
    m.inputs['To Max'].default_value = 0.0
    link(nt, d.outputs['Value'], m.inputs['Value'])
    return m.outputs['Result']


def _mix(nt, fac, a, b, loc, blend='MIX'):
    mx = nt.nodes.new('ShaderNodeMix'); mx.location = loc
    mx.data_type = 'RGBA'; mx.blend_type = blend
    link(nt, fac, mx.inputs['Factor'])
    for slot, val in (('A', a), ('B', b)):
        sock = mx.inputs[6 if slot == 'A' else 7]
        if isinstance(val, (tuple, list)):
            sock.default_value = (*val, 1.0)
        else:
            link(nt, val, sock)
    return mx.outputs[2]


def resolve_marks(spec, bvh, L):
    """Turn 'right side, 28 mm out, 35 mm down' into an exact 3D point on the skin."""
    ec = (L['eye_l'] + L['eye_r']) / 2
    pts = []
    for mk in spec['marks']:
        sgn = -1 if mk['side'] == 'right' else 1   # model faces -Y, her right is -X
        x = ec[0] + sgn * mk['out_mm'] / 1000
        z = ec[2] + mk['up_mm'] / 1000
        loc, _ = surface_from_front(bvh, x, z)
        pts.append((mk, loc))
    return pts


def find_mouth(bvh, ec, ipd):
    """The lip seam on HER final mesh (after face sliders and the smile): scan the mouth area from the front and
    find, at each x, the groove (or gap) where the lips meet. Returns the seam as z = a + b*dx^2, the half width
    of the mouth (corners) and the depth of the lip surface, or None when no seam is found."""
    xs = np.linspace(-0.6 * ipd, 0.6 * ipd, 25)
    zs = np.arange(ec[2] - 1.45 * ipd, ec[2] - 0.95 * ipd, 0.00025)
    pts = []
    for x in xs:
        ys = []
        for z in zs:
            hit = bvh.ray_cast(Vector((ec[0] + x, ec[1] - 1.0, z)), Vector((0, 1, 0)))
            ys.append(hit[0].y if hit[0] is not None else np.nan)
        ys = np.array(ys)
        if np.isnan(ys).all():
            continue
        ys = np.where(np.isnan(ys), np.nanmax(ys), ys)
        k = 12   # 3 mm either side
        prom = np.full(len(ys), -1.0)
        prom[k:-k] = ys[k:-k] - 0.5 * (ys[:-2 * k] + ys[2 * k:])
        i = int(np.argmax(prom))
        if prom[i] > 0.0003:
            pts.append((x, zs[i], min(ys[i], np.median(ys))))
    if len(pts) < 5:
        return None
    P = np.array(pts)
    W = float(np.abs(P[:, 0]).max())
    A = np.stack([np.ones(len(P)), P[:, 0] ** 2], 1)
    a, b = np.linalg.lstsq(A, P[:, 1], rcond=None)[0]
    return {'a': float(a), 'b': float(b), 'W': W, 'y': float(np.median(P[:, 2])), 'n': len(P)}


def lip_shape_mask(nt, co, ec, ipd, m, upper=0.105, lower=0.155, edge=0.00035, loc=(-1500, -1500)):
    """A crisp, smooth lip shape (cupid's bow on top, a rounded lower lip) drawn in the shader around the lip seam
    found by find_mouth. The vertex weights from MakeHuman's lip shapes also covered skin around the mouth, so the
    lip colour sat below the lips as a soft stain; per-vertex masks came out jagged on this coarse mesh."""
    x0, y0 = loc
    def M(op, a, b=None, dx=0, dy=0):
        n = node(nt, 'ShaderNodeMath', (x0 + dx, y0 + dy)); n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                link(nt, v, n.inputs[i])
        return n.outputs[0]
    def SS(lo, hi, v, dy):
        n = node(nt, 'ShaderNodeMapRange', (x0 + 900, y0 + dy)); n.interpolation_type = 'SMOOTHSTEP'
        for nm, val in (('From Min', lo), ('From Max', hi)):
            if isinstance(val, (int, float)):
                n.inputs[nm].default_value = val
            else:
                link(nt, val, n.inputs[nm])
        link(nt, v, n.inputs['Value'])
        return n.outputs['Result']
    sep = node(nt, 'ShaderNodeSeparateXYZ', (x0, y0)); link(nt, co, sep.inputs[0])
    X, Y, Z = sep.outputs['X'], sep.outputs['Y'], sep.outputs['Z']
    W = m['W']
    dx = M('SUBTRACT', X, float(ec[0]), 150)
    ax = M('ABSOLUTE', dx, None, 300)
    u = M('MINIMUM', M('DIVIDE', ax, W, 450), 1.0, 600)
    zs = M('ADD', M('MULTIPLY', M('MULTIPLY', dx, dx, 450, -150), m['b'], 600, -150), m['a'], 750, -150)
    # upper lip: tallest a little off centre (the two peaks of the cupid's bow), a small dip in the middle
    fu = M('POWER', M('SUBTRACT', 1.0, M('POWER', u, 2.2, 750, -300), 900, -300), 0.6, 1050, -300)
    g = M('EXPONENT', M('MULTIPLY', -1.0, M('POWER', M('DIVIDE', ax, 0.14 * W, 450, -450), 2.0, 600, -450), 750, -450), None, 900, -450)
    bow = M('SUBTRACT', 1.0, M('MULTIPLY', g, 0.22, 1050, -450), 1200, -450)
    top = M('ADD', zs, M('MULTIPLY', M('MULTIPLY', fu, bow, 1200, -300), upper * ipd, 1350, -300), 1500, -300)
    fl = M('POWER', M('SUBTRACT', 1.0, M('POWER', u, 2.0, 750, -600), 900, -600), 0.55, 1050, -600)
    bot = M('SUBTRACT', zs, M('MULTIPLY', fl, lower * ipd, 1200, -600), 1350, -600)
    m1 = SS(M('SUBTRACT', bot, edge, 1500, -650), M('ADD', bot, edge, 1500, -700), Z, -650)
    m2 = SS(M('SUBTRACT', top, edge, 1650, -350), M('ADD', top, edge, 1650, -400), Z, -350)
    m3 = SS(0.96 * W, 1.0 * W, ax, -800)
    m4 = SS(m['y'] + 0.008, m['y'] + 0.012, Y, -950)
    k = M('MULTIPLY', m1, M('SUBTRACT', 1.0, m2, 1800, -350), 1950, -500)
    k = M('MULTIPLY', k, M('SUBTRACT', 1.0, m3, 1800, -800), 2100, -600)
    k = M('MULTIPLY', k, M('SUBTRACT', 1.0, m4, 1800, -950), 2250, -700)
    return k


def build_skin(spec, obj, bvh, L):
    s = spec['skin']
    ec = (L['eye_l'] + L['eye_r']) / 2
    mat, nt = new_material('skin')
    nt.nodes.clear()
    out = node(nt, 'ShaderNodeOutputMaterial', (1600, 0))
    bsdf = node(nt, 'ShaderNodeBsdfPrincipled', (1300, 0))
    tc = node(nt, 'ShaderNodeTexCoord', (-1400, 0))
    co = tc.outputs['Object']

    # base tone with soft blotchy variation (real skin is never one flat colour)
    blotch = node(nt, 'ShaderNodeTexNoise', (-1100, 300), Scale=35.0, Detail=6.0, Roughness=0.6)
    link(nt, co, blotch.inputs['Vector'])
    tone = tuple(s['tone_rgb'])
    darker = tuple(c * 0.82 for c in (tone[0], tone[1] * 0.95, tone[2]))
    col = _mix(nt, blotch.outputs['Fac'], darker, tone, (-850, 300))

    # 1.8.1: HER mouth, found on the finished face. The fixed 61 mm below the eyes missed it once the head and mouth
    # sliders changed, so the mouth-area skin fixes sat on the upper lip as a grey-green patch
    ipd0 = float(np.linalg.norm(np.array(L['eye_l']) - np.array(L['eye_r'])))
    MTH = find_mouth(bvh, ec, ipd0)
    def mouth_point():
        if MTH is not None:
            return Vector((ec[0], MTH['y'], MTH['a'])), None
        return surface_from_front(bvh, 0.0, ec[2] + spec['lips']['up_mm'] / 1000)
    if MTH is not None:
        print('MB:INFO mouth found %.1f mm below the eyes' % ((ec[2] - MTH['a']) * 1000), flush=True)

    # real photographed skin (CC0 MakeHuman scan-based textures), colour-matched to her tone
    photo_lum = None
    photo = pick_photo_skin(spec)
    if photo and obj.data.uv_layers:
        img = bpy.data.images.load(photo, check_existing=True)
        tex = node(nt, 'ShaderNodeTexImage', (-1100, 900)); tex.image = img; tex.interpolation = 'Cubic'
        uvn = node(nt, 'ShaderNodeUVMap', (-1300, 900)); uvn.uv_map = obj.data.uv_layers[0].name
        link(nt, uvn.outputs['UV'], tex.inputs['Vector'])
        gain = _photo_gain(img, tone)
        mm = nt.nodes.new('ShaderNodeMix'); mm.location = (-850, 900); mm.data_type = 'RGBA'; mm.blend_type = 'MULTIPLY'
        mm.inputs['Factor'].default_value = 1.0
        link(nt, tex.outputs['Color'], mm.inputs[6]); mm.inputs[7].default_value = (*gain, 1.0)
        amt = node(nt, 'ShaderNodeValue', (-1100, 1100)); amt.outputs[0].default_value = s.get('photo_amount', 1.0)
        # the scan's own mouth sits elsewhere on our mesh and left a pale grey ring around her lips
        # ("milk moustache"); fade the photo out there and let the plain tone and perioral warmth show
        pm = s.get('photo_mouth_fade', 0.9)
        if pm and 'lips' in spec:
            mloc0, _ = mouth_point()
            if mloc0 is not None:
                ms = _spot(nt, co, mloc0, s.get('photo_mouth_r', 0.024), 0.02, (-1500, 1100))
                # the scan's own mouth area lands higher on her face (her mouth sits lower than the base mesh's):
                # fade it out from the nose down to her mouth too
                hi, _ = surface_from_front(bvh, 0.0, (ec[2] + spec['lips']['up_mm'] / 1000 + mloc0.z) / 2)
                if hi is not None:
                    ms2 = _spot(nt, co, hi, s.get('photo_mouth_r', 0.024), 0.02, (-1500, 1250))
                    mx = node(nt, 'ShaderNodeMath', (-1400, 1200)); mx.operation = 'MAXIMUM'
                    link(nt, ms, mx.inputs[0]); link(nt, ms2, mx.inputs[1]); ms = mx.outputs[0]
                mf = node(nt, 'ShaderNodeMath', (-1300, 1200)); mf.operation = 'MULTIPLY_ADD'
                link(nt, ms, mf.inputs[0]); mf.inputs[1].default_value = -pm; mf.inputs[2].default_value = 1.0
                ma = node(nt, 'ShaderNodeMath', (-1200, 1200)); ma.operation = 'MULTIPLY'
                link(nt, mf.outputs[0], ma.inputs[0]); link(nt, amt.outputs[0], ma.inputs[1])
                amt = ma
        col = _mix(nt, amt.outputs[0], col, mm.outputs[2], (-650, 700))
        # a heavily freckled photo skin speckles the whole body; real freckles gather on the face and shoulders.
        # Below the collarbones blend to a clean skin from the same pack.
        body_skin = s.get('photo_body', 'onlytheghosts_young_eurasian_female' if 'freckles' in photo else None)
        bpath = pick_photo_skin(dict(spec, skin=dict(s, photo=body_skin))) if body_skin else None
        if bpath and bpath != photo:
            img2 = bpy.data.images.load(bpath, check_existing=True)
            tex2 = node(nt, 'ShaderNodeTexImage', (-1100, 1300)); tex2.image = img2; tex2.interpolation = 'Cubic'
            link(nt, uvn.outputs['UV'], tex2.inputs['Vector'])
            mm2 = nt.nodes.new('ShaderNodeMix'); mm2.location = (-850, 1300); mm2.data_type = 'RGBA'; mm2.blend_type = 'MULTIPLY'
            mm2.inputs['Factor'].default_value = 1.0
            link(nt, tex2.outputs['Color'], mm2.inputs[6]); mm2.inputs[7].default_value = (*_photo_gain(img2, tone), 1.0)
            sepz = node(nt, 'ShaderNodeSeparateXYZ', (-1100, 1500)); link(nt, co, sepz.inputs[0])
            fm = node(nt, 'ShaderNodeMapRange', (-950, 1500))
            fm.inputs['From Min'].default_value = ec[2] - 0.26; fm.inputs['From Max'].default_value = ec[2] - 0.17
            link(nt, sepz.outputs['Z'], fm.inputs['Value'])
            both = _mix(nt, fm.outputs['Result'], mm2.outputs[2], mm.outputs[2], (-750, 1300))
            col = _mix(nt, amt.outputs[0], col, both, (-600, 1100))
        bw = node(nt, 'ShaderNodeRGBToBW', (-850, 1100)); link(nt, tex.outputs['Color'], bw.inputs[0])
        photo_lum = bw.outputs[0]
        print('MB:STAGE Photo skin ' + os.path.basename(os.path.dirname(photo)), flush=True)

    # blush on both cheeks
    for i, side in enumerate((1, -1)):
        loc, _ = surface_from_front(bvh, ec[0] + side * 0.042, ec[2] - 0.028)
        m = _spot(nt, co, loc, 0.0, 0.02, (-1100, -100 - i * 160))
        f = node(nt, 'ShaderNodeMath', (-700, -100 - i * 160)); f.operation = 'MULTIPLY'
        link(nt, m, f.inputs[0]); f.inputs[1].default_value = s.get('blush', 0.3) * 0.5
        col = _mix(nt, f.outputs[0], col, (0.78, 0.42, 0.40), (-450, 200 - i * 120))

    # around the mouth real skin is a little redder (thin skin, the smile folds); here it read grey-green next to
    # the pink lips. A soft warm ring centred on the mouth, about 3.5 cm across.
    pw = s.get('perioral', 0.8)   # 1.8.1: 0.8 (0.35 left a grey-green band round the mouth)
    if pw and 'lips' in spec:
        mloc, _ = mouth_point()
        if mloc is not None:
            m = _spot(nt, co, mloc, 0.008, 0.022, (-1100, -420))
            f = node(nt, 'ShaderNodeMath', (-700, -420)); f.operation = 'MULTIPLY'
            link(nt, m, f.inputs[0]); f.inputs[1].default_value = pw
            col = _mix(nt, f.outputs[0], col, (0.62, 0.36, 0.3), (-450, -300))
    mk = spec.get('makeup', {})
    # scalp under the hair takes the root colour, so partings never show bare skin
    hs = spec.get('hair', {})
    if hs:
        sep = node(nt, 'ShaderNodeSeparateXYZ', (-1100, 700)); link(nt, co, sep.inputs[0])
        top = node(nt, 'ShaderNodeMapRange', (-900, 700))
        hl = hs.get('hairline', 0.062)   # follow the hair's own hairline, with a soft 2.5 cm fade (a hard band showed)
        top.inputs['From Min'].default_value = ec[2] + hl - 0.006; top.inputs['From Max'].default_value = ec[2] + hl + 0.019
        link(nt, sep.outputs['Z'], top.inputs['Value'])
        back = node(nt, 'ShaderNodeMapRange', (-900, 550))
        back.inputs['From Min'].default_value = ec[1] + 0.10; back.inputs['From Max'].default_value = ec[1] + 0.12
        link(nt, sep.outputs['Y'], back.inputs['Value'])
        hi = node(nt, 'ShaderNodeMapRange', (-900, 400))
        hi.inputs['From Min'].default_value = ec[2] - 0.05; hi.inputs['From Max'].default_value = ec[2] - 0.03
        link(nt, sep.outputs['Z'], hi.inputs['Value'])
        bb = node(nt, 'ShaderNodeMath', (-700, 500)); bb.operation = 'MULTIPLY'
        link(nt, back.outputs['Result'], bb.inputs[0]); link(nt, hi.outputs['Result'], bb.inputs[1])
        sc_ = node(nt, 'ShaderNodeMath', (-550, 600)); sc_.operation = 'MAXIMUM'
        link(nt, top.outputs['Result'], sc_.inputs[0]); link(nt, bb.outputs[0], sc_.inputs[1])
        mel = hs.get('root_melanin', hs.get('color_melanin', 0.5))
        root = (0.22 * (1 - mel) + 0.03, 0.17 * (1 - mel) + 0.022, 0.12 * (1 - mel) + 0.016)   # ash, not orange
        sc2 = node(nt, 'ShaderNodeMath', (-450, 650)); sc2.operation = 'MULTIPLY'
        link(nt, sc_.outputs[0], sc2.inputs[0])
        # round 28: 0.35 at the hairline (a soft edge), rising to full root colour 3 cm higher; at 0.35 the
        # parting showed as a pale stripe of bare skin running up from the forehead
        sa = node(nt, 'ShaderNodeMapRange', (-700, 800))
        sa.inputs['From Min'].default_value = ec[2] + hl; sa.inputs['From Max'].default_value = ec[2] + hl + 0.03
        sa.inputs['To Min'].default_value = 0.35; sa.inputs['To Max'].default_value = hs.get('scalp_tint', 1.0)
        link(nt, sep.outputs['Z'], sa.inputs['Value']); link(nt, sa.outputs['Result'], sc2.inputs[1])
        col = _mix(nt, sc2.outputs[0], col, root, (-350, 600))

    # lips: exact lip shape from the UV mask (falls back to an ellipse)
    lip_mask = lip_full = None
    if 'lips' in obj.data.attributes:
        la = node(nt, 'ShaderNodeAttribute', (-900, -500)); la.attribute_name = 'lips'
        # a defined lip edge (vermilion border): the soft vertex weights spread the lip colour into the skin
        # around the mouth as a wide pink band
        le = node(nt, 'ShaderNodeMapRange', (-700, -560)); le.interpolation_type = 'SMOOTHSTEP'
        le.inputs['From Min'].default_value = s.get('lip_edge', (0.25, 0.75))[0]
        le.inputs['From Max'].default_value = s.get('lip_edge', (0.25, 0.75))[1]
        link(nt, la.outputs['Fac'], le.inputs['Value'])
        lm = le.outputs['Result']
        # 1.7.3: the lip colour follows a drawn lip shape around HER lip seam (Doc: "lips don't look right")
        shp = s.get('lip_shape', {'upper': 0.12, 'lower': 0.165})
        if shp:
            ipd = ipd0
            mth = MTH
            if mth is not None:
                print('MB:INFO lip seam found at %d points, mouth half width %.1f mm' % (mth['n'], mth['W'] * 1000), flush=True)
                lm = lip_shape_mask(nt, co, ec, ipd, mth, shp.get('upper', 0.12), shp.get('lower', 0.165))
        lf = node(nt, 'ShaderNodeMath', (-450, -500)); lf.operation = 'MULTIPLY'
        link(nt, lm, lf.inputs[0]); lf.inputs[1].default_value = s.get('lip_amount', 0.7)   # natural lips: tinted, not painted
        col = _mix(nt, lf.outputs[0], col, tuple(spec['lips']['rgb']), (-200, 0))
        lip_mask = lf.outputs[0]
        lip_full = lm
    else:
        mouth, _ = surface_from_front(bvh, 0.0, ec[2] + spec['lips']['up_mm'] / 1000)
        lips_map = node(nt, 'ShaderNodeMapping', (-1100, -500))
        lips_map.inputs['Location'].default_value = (-mouth.x, -mouth.y, -mouth.z)
        lips_map.inputs['Scale'].default_value = (1 / spec['lips']['half_width_mm'] * 1000, 1, 1 / spec['lips']['half_height_mm'] * 1000)
        link(nt, co, lips_map.inputs['Vector'])
        lips = node(nt, 'ShaderNodeVectorMath', (-900, -500)); lips.operation = 'LENGTH'
        link(nt, lips_map.outputs[0], lips.inputs[0])
        lr = node(nt, 'ShaderNodeMapRange', (-700, -500))
        lr.inputs['From Min'].default_value = 0.75; lr.inputs['From Max'].default_value = 1.0
        lr.inputs['To Min'].default_value = 1.0; lr.inputs['To Max'].default_value = 0.0
        link(nt, lips.outputs['Value'], lr.inputs['Value'])
        col = _mix(nt, lr.outputs['Result'], col, tuple(spec['lips']['rgb']), (-200, 0))

    # soft eye make-up on the lids (amount 0 = bare)
    shadow = mk.get('eyeshadow', 0.0)
    if shadow and 'lids' in obj.data.attributes:
        lda = node(nt, 'ShaderNodeAttribute', (-900, -700)); lda.attribute_name = 'lids'
        em = lda.outputs['Fac']
        ef = node(nt, 'ShaderNodeMath', (-450, -700)); ef.operation = 'MULTIPLY'
        link(nt, em, ef.inputs[0]); ef.inputs[1].default_value = shadow
        col = _mix(nt, ef.outputs[0], col, tuple(mk.get('eyeshadow_rgb', [0.28, 0.2, 0.17])), (-100, -150))

    # freckles: tiny dots, only on nose + cheeks
    fr = spec['freckles']
    if fr.get('amount', 0) > 0:
        vor = node(nt, 'ShaderNodeTexVoronoi', (-1100, -800), Scale=900.0, Randomness=1.0)
        link(nt, co, vor.inputs['Vector'])
        dots = node(nt, 'ShaderNodeMapRange', (-900, -800))
        dots.inputs['From Min'].default_value = 0.10; dots.inputs['From Max'].default_value = 0.28
        dots.inputs['To Min'].default_value = 1.0; dots.inputs['To Max'].default_value = 0.0
        link(nt, vor.outputs['Distance'], dots.inputs['Value'])
        keep = node(nt, 'ShaderNodeTexWhiteNoise', (-1100, -1000))
        keep.noise_dimensions = '3D'
        vor2 = vor.outputs['Position']
        link(nt, vor2, keep.inputs['Vector'])
        thr = node(nt, 'ShaderNodeMath', (-900, -1000)); thr.operation = 'GREATER_THAN'
        thr.inputs[1].default_value = 1.0 - fr['amount'] * 0.6
        link(nt, keep.outputs['Value'], thr.inputs[0])
        nose, _ = surface_from_front(bvh, 0.0, ec[2] - 0.022)
        region = _spot(nt, co, nose, 0.012, 0.035, (-1100, -1200))
        f1 = node(nt, 'ShaderNodeMath', (-700, -900)); f1.operation = 'MULTIPLY'
        link(nt, dots.outputs['Result'], f1.inputs[0]); link(nt, thr.outputs[0], f1.inputs[1])
        f2 = node(nt, 'ShaderNodeMath', (-550, -900)); f2.operation = 'MULTIPLY'
        link(nt, f1.outputs[0], f2.inputs[0]); link(nt, region, f2.inputs[1])
        f3 = node(nt, 'ShaderNodeMath', (-400, -900)); f3.operation = 'MULTIPLY'
        link(nt, f2.outputs[0], f3.inputs[0]); f3.inputs[1].default_value = 0.55
        col = _mix(nt, f3.outputs[0], col, (0.52, 0.30, 0.20), (0, -300))

    # natural colour zones: warmer nose tip and ears, slightly darker, cooler under the eyes
    zones = [((0.0, -0.035), 0.008, 0.014, (0.62, 0.32, 0.28), 0.15),           # nose tip
             ((0.072, -0.02), 0.01, 0.03, (0.6, 0.3, 0.27), 0.45), ((-0.072, -0.02), 0.01, 0.03, (0.6, 0.3, 0.27), 0.45),  # ears
             ((0.032, -0.012), 0.004, 0.012, (0.36, 0.24, 0.24), 0.28), ((-0.032, -0.012), 0.004, 0.012, (0.36, 0.24, 0.24), 0.28)]  # under-eye
    for zi, ((zx, zz), r0, soft, zc, amt) in enumerate(zones):
        zp, _ = surface_from_front(bvh, ec[0] + zx, ec[2] + zz)
        if zp is None and abs(zx) > 0.06:   # ears: sample from the side
            from mathutils import Vector as _V
            hit = bvh.ray_cast(_V((np.sign(zx) * 1.0, ec[1] + 0.05, ec[2] + zz)), _V((-np.sign(zx), 0, 0)))
            zp = hit[0]
        if zp is None:
            continue
        m = _spot(nt, co, zp, r0, soft, (-300, -2000 - 160 * zi))
        f = node(nt, 'ShaderNodeMath', (-100, -2000 - 160 * zi)); f.operation = 'MULTIPLY'
        link(nt, m, f.inputs[0]); f.inputs[1].default_value = amt
        col = _mix(nt, f.outputs[0], col, zc, (100, -800 - 120 * zi))

    # the eye socket skin right around the eyeball (visible in the corners) is shaded, moist and pink, not lit skin
    ey = spec.get('eyes', {})
    er = ey.get('radius_m', 0.0115)
    eye_c = [(e[0], e[1] + ey.get('forward_m', 0.0), e[2]) for e in (L['eye_l'], L['eye_r'])]
    for i, e in enumerate(eye_c):
        m = _spot(nt, co, e, er + 0.0006, 0.0012, (-300, -2900 - 160 * i))
        col = _mix(nt, m, col, tuple(ey.get('rim_rgb', (0.5, 0.34, 0.3))), (100, -1600 - 120 * i))   # 1.7.1: lighter; (0.32, 0.18, 0.16) drew a dark ring round the eye

    # identity marks (moles) - exact, pinned, identical in every render
    marks = resolve_marks(spec, bvh, L)
    for i, (mk, p) in enumerate(marks):
        r = mk['radius_mm'] / 1000
        m = _spot(nt, co, p, r * 0.6, r * 0.5, (-300, -1300 - 160 * i))
        col = _mix(nt, m, col, (0.22, 0.12, 0.08), (300, -400 - 120 * i))

    link(nt, col, bsdf.inputs['Base Color'])
    bsdf.inputs['Subsurface Weight'].default_value = 1.0
    bsdf.inputs['Subsurface Radius'].default_value = (0.9, 0.45, 0.3)   # less red bleed in the shadows
    bsdf.inputs['Subsurface Scale'].default_value = s.get('subsurface', 0.006)
    # thin skin at the eye corners and lid rims glowed orange: much less scatter right around the eyes
    near = None
    for i, e in enumerate(eye_c):
        m = _spot(nt, co, e, er + 0.0015, 0.004, (1000, 700 + 160 * i))
        if near is None:
            near = m
        else:
            mx = node(nt, 'ShaderNodeMath', (1150, 700)); mx.operation = 'MAXIMUM'
            link(nt, near, mx.inputs[0]); link(nt, m, mx.inputs[1]); near = mx.outputs[0]
    ssm = node(nt, 'ShaderNodeMapRange', (1150, 500))
    ssm.inputs['To Min'].default_value = s.get('subsurface', 0.006); ssm.inputs['To Max'].default_value = s.get('subsurface', 0.006) * 0.08
    link(nt, near, ssm.inputs['Value'])
    link(nt, ssm.outputs['Result'], bsdf.inputs['Subsurface Scale'])
    bsdf.inputs['Roughness'].default_value = 0.48
    # skin is never one roughness: oilier T-zone/nose, glossy lips
    rn = node(nt, 'ShaderNodeTexNoise', (700, 300), Scale=60.0, Detail=3.0)
    link(nt, co, rn.inputs['Vector'])
    rr = node(nt, 'ShaderNodeMapRange', (900, 300))
    rr.inputs['To Min'].default_value = 0.3; rr.inputs['To Max'].default_value = 0.5   # a soft natural sheen, like the photo
    link(nt, rn.outputs['Fac'], rr.inputs['Value'])
    rough = rr.outputs['Result']
    if lip_mask is not None:
        lm2 = node(nt, 'ShaderNodeMix', (1100, 300)); lm2.data_type = 'FLOAT'
        link(nt, lip_full if lip_full is not None else lip_mask, lm2.inputs['Factor']); link(nt, rough, lm2.inputs[2])
        lm2.inputs[3].default_value = s.get('lip_rough', 0.22)   # 1.7.3: the whole lip shape gets the moist sheen (the tint amount had halved it)
        rough = lm2.outputs[0]
    link(nt, rough, bsdf.inputs['Roughness'])
    bsdf.inputs['Specular IOR Level'].default_value = 0.55
    bsdf.inputs['Coat Weight'].default_value = 0.08
    bsdf.inputs['Sheen Weight'].default_value = 0.18      # fine facial fuzz catches the light at the edges
    bsdf.inputs['Sheen Roughness'].default_value = 0.35
    bsdf.inputs['Sheen Tint'].default_value = (1.0, 0.92, 0.85, 1)
    bsdf.inputs['Coat Roughness'].default_value = 0.35

    # pores + fine wrinkles as bump
    pores = node(nt, 'ShaderNodeTexVoronoi', (600, -600), Scale=1300.0)   # pores ~0.8 mm apart, like the reference close-up
    link(nt, co, pores.inputs['Vector'])
    fine = node(nt, 'ShaderNodeTexNoise', (600, -850), Scale=900.0, Detail=8.0)
    link(nt, co, fine.inputs['Vector'])
    # pores are small PITS at the cell centres (the plain cell distance made soft bumps that vanished in close-ups)
    pits = node(nt, 'ShaderNodeMapRange', (750, -600))
    pits.inputs['From Min'].default_value = 0.0; pits.inputs['From Max'].default_value = 0.22
    pits.inputs['To Min'].default_value = -1.0; pits.inputs['To Max'].default_value = 0.0
    link(nt, pores.outputs['Distance'], pits.inputs['Value'])
    # pores also show in colour and sheen: slightly darker and less shiny in the pits (bump alone stayed faint)
    cav = node(nt, 'ShaderNodeMapRange', (900, -500))
    cav.inputs['From Min'].default_value = -1.0; cav.inputs['From Max'].default_value = 0.0
    cav.inputs['To Min'].default_value = 1.0 - s.get('pore_cavity', 0.12); cav.inputs['To Max'].default_value = 1.0
    link(nt, pits.outputs['Result'], cav.inputs['Value'])
    cavm = nt.nodes.new('ShaderNodeMix'); cavm.location = (1100, 100); cavm.data_type = 'RGBA'; cavm.blend_type = 'MULTIPLY'
    cavm.inputs['Factor'].default_value = 1.0
    link(nt, col, cavm.inputs[6]); link(nt, cav.outputs['Result'], cavm.inputs[7])
    link(nt, cavm.outputs[2], bsdf.inputs['Base Color'])
    rp = node(nt, 'ShaderNodeMath', (1150, 300)); rp.operation = 'MULTIPLY_ADD'
    link(nt, pits.outputs['Result'], rp.inputs[0]); rp.inputs[1].default_value = -0.1
    link(nt, rough, rp.inputs[2])
    link(nt, rp.outputs[0], bsdf.inputs['Roughness'])
    add = node(nt, 'ShaderNodeMath', (850, -700)); add.operation = 'MULTIPLY_ADD'
    link(nt, fine.outputs['Fac'], add.inputs[0]); add.inputs[1].default_value = 0.35
    link(nt, pits.outputs['Result'], add.inputs[2])
    bump = node(nt, 'ShaderNodeBump', (1050, -600), Strength=min(1.0, 2.0 * s.get('pore_strength', 0.25)), Distance=s.get('pore_depth', 0.002))   # 0.4 and 1.2 mm left pores faint even in eye close-ups
    height = add.outputs[0]
    if photo_lum is not None:   # the photo's own pores and creases add to the bump
        pl = node(nt, 'ShaderNodeMath', (850, -900)); pl.operation = 'MULTIPLY_ADD'
        link(nt, photo_lum, pl.inputs[0]); pl.inputs[1].default_value = s.get('photo_bump', 1.5)
        link(nt, height, pl.inputs[2])
        height = pl.outputs[0]
    if lip_mask is not None:    # real lips have fine vertical lines, not a smooth rubber surface
        lmap = node(nt, 'ShaderNodeMapping', (500, -1100))
        lmap.inputs['Scale'].default_value = (2200.0, 300.0, 70.0)
        link(nt, co, lmap.inputs['Vector'])
        lw = node(nt, 'ShaderNodeTexNoise', (650, -1100), Scale=1.0, Detail=4.0, Roughness=0.5)
        link(nt, lmap.outputs[0], lw.inputs['Vector'])
        lm3 = node(nt, 'ShaderNodeMath', (800, -1100)); lm3.operation = 'MULTIPLY'
        link(nt, lw.outputs['Fac'], lm3.inputs[0]); link(nt, lip_mask, lm3.inputs[1])
        lm4 = node(nt, 'ShaderNodeMath', (950, -1100)); lm4.operation = 'MULTIPLY_ADD'
        link(nt, lm3.outputs[0], lm4.inputs[0]); lm4.inputs[1].default_value = 2.5
        link(nt, height, lm4.inputs[2])
        height = lm4.outputs[0]
    link(nt, height, bump.inputs['Height'])
    normal = bump.outputs['Normal']
    cb = spec['body'].get('collarbones', 1.0)
    J = L.get('joints', {})
    if cb and 'joint-l-clavicle' in J:
        # collarbones, per pixel (the base mesh is too coarse there to sculpt): a soft ridge along each
        # clavicle and a hollow just above it, so the light picks out the bones like in the photo
        sep = node(nt, 'ShaderNodeSeparateXYZ', (700, -1400)); link(nt, co, sep.inputs[0])
        def m(op, a, b=None, loc=(900, -1400)):
            n_ = node(nt, 'ShaderNodeMath', loc); n_.operation = op
            for k_, v_ in enumerate((a, b)):
                if v_ is None:
                    continue
                if isinstance(v_, (int, float)):
                    n_.inputs[k_].default_value = float(v_)
                else:
                    link(nt, v_, n_.inputs[k_])
            return n_.outputs[0]
        X, Y, Z = sep.outputs[0], sep.outputs[1], sep.outputs[2]
        total = None
        for c_, s_ in (('joint-l-clavicle', 'joint-l-shoulder'), ('joint-r-clavicle', 'joint-r-shoulder')):
            ax, az = float(J[c_][0]), float(J[c_][2]); bx, bz = float(J[s_][0]), float(J[s_][2])
            ux, uz = bx - ax, bz - az; ll = ux * ux + uz * uz
            t = m('ADD', m('MULTIPLY', m('SUBTRACT', X, ax), ux / ll), m('MULTIPLY', m('SUBTRACT', Z, az), uz / ll))
            t = m('MINIMUM', m('MAXIMUM', t, 0.0), 1.0)
            dz = m('SUBTRACT', m('SUBTRACT', Z, az + 0.012), m('MULTIPLY', t, uz))
            along = m('POWER', m('SINE', m('MULTIPLY', m('MINIMUM', m('MULTIPLY', t, 1.1), 1.0), np.pi)), 0.7)
            ridge = m('EXPONENT', m('MULTIPLY', m('POWER', m('DIVIDE', dz, 0.007), 2.0), -1.0))
            hol = m('EXPONENT', m('MULTIPLY', m('POWER', m('DIVIDE', m('SUBTRACT', dz, 0.02), 0.01), 2.0), -1.0))
            h = m('MULTIPLY', m('SUBTRACT', m('MULTIPLY', ridge, 0.003), m('MULTIPLY', hol, 0.004)), along)
            total = h if total is None else m('ADD', total, h)
        front = m('LESS_THAN', Y, float(J['joint-neck'][1]) - 0.01)
        total = m('MULTIPLY', m('MULTIPLY', total, front), cb)
        cbump = node(nt, 'ShaderNodeBump', (1250, -1400), Strength=1.0, Distance=1.0)
        link(nt, total, cbump.inputs['Height']); link(nt, normal, cbump.inputs['Normal'])
        normal = cbump.outputs['Normal']
    link(nt, normal, bsdf.inputs['Normal'])
    link(nt, bsdf.outputs[0], out.inputs['Surface'])
    obj.data.materials.append(mat)
    return marks
