"""STEP 2 - Skin and identity marks (moles, freckles, blush, lips).

Every mark is pinned to an exact spot on the 3D head (measured in mm from
the centre of the face), so it can never move, vanish or swap sides
between photos. That is the "mark map" rule, enforced by code.
"""
import numpy as np
import bpy
from mathutils import Vector
from util import node, link, new_material, surface_from_front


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


def _soft_mask(path, blur):
    """Loads a black/white UV mask and softens its edge (numpy box blur, no extra libraries)."""
    import os
    if not os.path.exists(path):
        return None
    src = bpy.data.images.load(path)
    w, h = src.size
    px = np.empty(w * h * 4, np.float32); src.pixels.foreach_get(px)
    a = px.reshape(h, w, 4)[..., 0]
    k = np.ones(blur) / blur
    for _ in range(2):
        a = np.apply_along_axis(lambda r: np.convolve(r, k, 'same'), 1, a)
        a = np.apply_along_axis(lambda c: np.convolve(c, k, 'same'), 0, a)
    img = bpy.data.images.new(os.path.basename(path) + '-soft', w, h)
    out = np.repeat(a[..., None], 4, axis=2); out[..., 3] = 1
    img.pixels.foreach_set(out.ravel().astype(np.float32))
    img.colorspace_settings.name = 'Non-Color'
    bpy.data.images.remove(src)
    return img


def _uv_mask(nt, img, loc):
    uv = node(nt, 'ShaderNodeUVMap', (loc[0] - 200, loc[1])); uv.uv_map = 'UV'
    t = nt.nodes.new('ShaderNodeTexImage'); t.location = loc; t.image = img
    t.interpolation = 'Cubic'
    link(nt, uv.outputs['UV'], t.inputs['Vector'])
    return t.outputs['Color']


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

    # blush on both cheeks
    for i, side in enumerate((1, -1)):
        loc, _ = surface_from_front(bvh, ec[0] + side * 0.035, ec[2] - 0.03)
        m = _spot(nt, co, loc, 0.0, 0.03, (-1100, -100 - i * 160))
        f = node(nt, 'ShaderNodeMath', (-700, -100 - i * 160)); f.operation = 'MULTIPLY'
        link(nt, m, f.inputs[0]); f.inputs[1].default_value = s.get('blush', 0.3) * 0.5
        col = _mix(nt, f.outputs[0], col, (0.78, 0.42, 0.40), (-450, 200 - i * 120))

    import os
    tex = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'textures')
    mk = spec.get('makeup', {})
    # scalp under the hair takes the root colour, so partings never show bare skin
    hs = spec.get('hair', {})
    if hs:
        sep = node(nt, 'ShaderNodeSeparateXYZ', (-1100, 700)); link(nt, co, sep.inputs[0])
        top = node(nt, 'ShaderNodeMapRange', (-900, 700))
        top.inputs['From Min'].default_value = ec[2] + 0.068; top.inputs['From Max'].default_value = ec[2] + 0.085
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
        root = (0.32 * (1 - mel) + 0.03, 0.22 * (1 - mel) + 0.02, 0.12 * (1 - mel) + 0.015)
        col = _mix(nt, sc_.outputs[0], col, root, (-350, 600))

    # lips: exact lip shape from the UV mask (falls back to an ellipse)
    lip_img = _soft_mask(os.path.join(tex, 'mask_lips.png'), 9)
    if lip_img:
        lm = _uv_mask(nt, lip_img, (-700, -500))
        lf = node(nt, 'ShaderNodeMath', (-450, -500)); lf.operation = 'MULTIPLY'
        link(nt, lm, lf.inputs[0]); lf.inputs[1].default_value = 0.92
        col = _mix(nt, lf.outputs[0], col, tuple(spec['lips']['rgb']), (-200, 0))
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
    lid_img = _soft_mask(os.path.join(tex, 'mask_eyelids.png'), 15) if shadow else None
    if lid_img:
        em = _uv_mask(nt, lid_img, (-700, -700))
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

    # identity marks (moles) - exact, pinned, identical in every render
    marks = resolve_marks(spec, bvh, L)
    for i, (mk, p) in enumerate(marks):
        r = mk['radius_mm'] / 1000
        m = _spot(nt, co, p, r * 0.6, r * 0.5, (-300, -1300 - 160 * i))
        col = _mix(nt, m, col, (0.22, 0.12, 0.08), (300, -400 - 120 * i))

    link(nt, col, bsdf.inputs['Base Color'])
    bsdf.inputs['Subsurface Weight'].default_value = 1.0
    bsdf.inputs['Subsurface Radius'].default_value = (1.0, 0.35, 0.2)
    bsdf.inputs['Subsurface Scale'].default_value = s.get('subsurface', 0.006)
    bsdf.inputs['Roughness'].default_value = 0.48
    bsdf.inputs['Specular IOR Level'].default_value = 0.45
    bsdf.inputs['Coat Weight'].default_value = 0.08
    bsdf.inputs['Coat Roughness'].default_value = 0.35

    # pores + fine wrinkles as bump
    pores = node(nt, 'ShaderNodeTexVoronoi', (600, -600), Scale=2600.0)
    link(nt, co, pores.inputs['Vector'])
    fine = node(nt, 'ShaderNodeTexNoise', (600, -850), Scale=900.0, Detail=8.0)
    link(nt, co, fine.inputs['Vector'])
    add = node(nt, 'ShaderNodeMath', (850, -700)); add.operation = 'ADD'
    link(nt, pores.outputs['Distance'], add.inputs[0]); link(nt, fine.outputs['Fac'], add.inputs[1])
    bump = node(nt, 'ShaderNodeBump', (1050, -600), Strength=s.get('pore_strength', 0.25), Distance=0.0004)
    link(nt, add.outputs[0], bump.inputs['Height'])
    link(nt, bump.outputs['Normal'], bsdf.inputs['Normal'])
    link(nt, bsdf.outputs[0], out.inputs['Surface'])
    obj.data.materials.append(mat)
    return marks
