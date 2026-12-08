"""STEP 3 - Eyes: eyeball, iris colour, wet cornea, set into the eye sockets."""
import math
import bpy
from mathutils import Vector
from util import node, link, new_material


def _eye_material(spec):
    e = spec['eyes']
    mat, nt = new_material('eye')
    nt.nodes.clear()
    out = node(nt, 'ShaderNodeOutputMaterial', (1200, 0))
    bsdf = node(nt, 'ShaderNodeBsdfPrincipled', (900, 0), Roughness=0.05)
    tc = node(nt, 'ShaderNodeTexCoord', (-1200, 0))
    sep = node(nt, 'ShaderNodeSeparateXYZ', (-1000, 0))
    link(nt, tc.outputs['Object'], sep.inputs[0])
    # radial distance from the front axis (-Y) of the eyeball, in object units (radius = 1)
    comb = node(nt, 'ShaderNodeCombineXYZ', (-800, 0))
    link(nt, sep.outputs['X'], comb.inputs['X']); link(nt, sep.outputs['Z'], comb.inputs['Y'])
    r = node(nt, 'ShaderNodeVectorMath', (-600, 0)); r.operation = 'LENGTH'
    link(nt, comb.outputs[0], r.inputs[0])
    front = node(nt, 'ShaderNodeMath', (-600, -200)); front.operation = 'LESS_THAN'
    link(nt, sep.outputs['Y'], front.inputs[0]); front.inputs[1].default_value = 0.0

    iris_r = 0.52 * e.get('iris_size', 1.0)
    ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.location = (-350, 0)
    cr = ramp.color_ramp
    cr.elements[0].position = 0.0; cr.elements[0].color = (0.01, 0.01, 0.01, 1)   # pupil
    cr.elements[1].position = 1.0; cr.elements[1].color = (0.8, 0.77, 0.75, 1)   # sclera: 0.62 read grey-beige under the neutral view; never pure white
    ir = tuple(e['iris_rgb'])
    # a real pupil in soft studio light is ~4 mm (about 1/3 of the iris), with a warm collarette around it,
    # a slightly darker, greyer outer iris and a soft limbal ring that blends into the sclera
    pu = e.get('pupil', 0.165)
    warm = (ir[0] * 0.9 + 0.04, ir[1] * 0.92 + 0.02, ir[2] * 0.82)
    for pos, c in ((pu, (0.008, 0.008, 0.008)), (pu + 0.015, tuple(x * 0.5 for x in warm)), (pu + 0.06, warm),
                   (pu + 0.12, tuple(min(1, x * 1.15 + 0.02) for x in ir)),
                   (iris_r - 0.08, tuple(x * 0.85 for x in ir)), (iris_r - 0.025, tuple(x * 0.3 for x in ir)),
                   (iris_r + 0.06, (0.76, 0.73, 0.71))):
        el = cr.elements.new(pos); el.color = (*c, 1)
    link(nt, r.outputs['Value'], ramp.inputs['Fac'])
    # iris fibres: streaks that run outward from the pupil (noise on angle x radius), plus darker crypts
    ang = node(nt, 'ShaderNodeMath', (-800, -300)); ang.operation = 'ARCTAN2'
    link(nt, sep.outputs['Z'], ang.inputs[0]); link(nt, sep.outputs['X'], ang.inputs[1])
    polar = node(nt, 'ShaderNodeCombineXYZ', (-600, -300))
    sa = node(nt, 'ShaderNodeMath', (-700, -400)); sa.operation = 'MULTIPLY'; sa.inputs[1].default_value = 9.0
    link(nt, ang.outputs[0], sa.inputs[0]); link(nt, sa.outputs[0], polar.inputs['X'])
    sr = node(nt, 'ShaderNodeMath', (-700, -500)); sr.operation = 'MULTIPLY'; sr.inputs[1].default_value = 0.7
    link(nt, r.outputs['Value'], sr.inputs[0]); link(nt, sr.outputs[0], polar.inputs['Y'])
    fib = node(nt, 'ShaderNodeTexNoise', (-400, -300), Scale=6.0, Detail=10.0, Roughness=0.65)
    link(nt, polar.outputs[0], fib.inputs['Vector'])
    fr = node(nt, 'ShaderNodeMapRange', (-200, -300))
    fr.inputs['From Min'].default_value = 0.3; fr.inputs['From Max'].default_value = 0.7
    fr.inputs['To Min'].default_value = 0.55; fr.inputs['To Max'].default_value = 1.35
    link(nt, fib.outputs['Fac'], fr.inputs['Value'])
    mixf = node(nt, 'ShaderNodeMix', (0, -100)); mixf.data_type = 'RGBA'; mixf.blend_type = 'MULTIPLY'
    irisband = node(nt, 'ShaderNodeMapRange', (-200, -500))   # fibres only inside the iris
    irisband.inputs['From Min'].default_value = iris_r - 0.02; irisband.inputs['From Max'].default_value = iris_r + 0.01
    irisband.inputs['To Min'].default_value = 1.0; irisband.inputs['To Max'].default_value = 0.0
    link(nt, r.outputs['Value'], irisband.inputs['Value'])
    link(nt, irisband.outputs['Result'], mixf.inputs['Factor'])
    fc = node(nt, 'ShaderNodeCombineColor', (-50, -350))
    for ch in ('Red', 'Green', 'Blue'):
        link(nt, fr.outputs['Result'], fc.inputs[ch])
    link(nt, ramp.outputs['Color'], mixf.inputs[6]); link(nt, fc.outputs[0], mixf.inputs[7])
    # back of the eye is just sclera
    sel = node(nt, 'ShaderNodeMix', (300, 0)); sel.data_type = 'RGBA'
    link(nt, front.outputs[0], sel.inputs['Factor'])
    sel.inputs[6].default_value = (0.8, 0.77, 0.75, 1)
    link(nt, mixf.outputs[2], sel.inputs[7])
    # the lids and the socket shade the eyeball (corners and under the upper lid); without it the eye looked
    # like a flat painted disc pasted into the opening
    ao = node(nt, 'ShaderNodeAmbientOcclusion', (300, 250)); ao.samples = 8
    ao.inputs['Distance'].default_value = e.get('socket_shadow_m', 0.004)
    aop = node(nt, 'ShaderNodeMath', (450, 250)); aop.operation = 'POWER'; aop.inputs[1].default_value = 1.5
    link(nt, ao.outputs['AO'], aop.inputs[0])
    aoc = node(nt, 'ShaderNodeCombineColor', (600, 250))
    for ch in ('Red', 'Green', 'Blue'):
        link(nt, aop.outputs[0], aoc.inputs[ch])
    aom = node(nt, 'ShaderNodeMix', (700, 100)); aom.data_type = 'RGBA'; aom.blend_type = 'MULTIPLY'
    aom.inputs['Factor'].default_value = 1.0
    link(nt, sel.outputs[2], aom.inputs[6]); link(nt, aoc.outputs[0], aom.inputs[7])
    link(nt, aom.outputs[2], bsdf.inputs['Base Color'])
    bsdf.inputs['Subsurface Weight'].default_value = 0.15
    bsdf.inputs['Subsurface Scale'].default_value = 0.0004   # the default 5 cm glowed red at the eye corners
    bsdf.inputs['Roughness'].default_value = 0.3       # the clear cornea in front gives the wet shine
    # the iris sits behind the cornea and has no shine of its own (it made a grey disc over the pupil)
    sp = node(nt, 'ShaderNodeMapRange', (600, -300))
    sp.inputs['To Min'].default_value = 0.5; sp.inputs['To Max'].default_value = 0.0
    link(nt, irisband.outputs['Result'], sp.inputs['Value'])
    sp2 = node(nt, 'ShaderNodeMath', (750, -300)); sp2.operation = 'MULTIPLY'
    link(nt, sp.outputs['Result'], sp2.inputs[0]); link(nt, front.outputs[0], sp2.inputs[1])
    sp3 = node(nt, 'ShaderNodeMath', (850, -400)); sp3.operation = 'MAXIMUM'
    inv = node(nt, 'ShaderNodeMath', (750, -450)); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.0
    link(nt, front.outputs[0], inv.inputs[1])
    sp4 = node(nt, 'ShaderNodeMath', (800, -500)); sp4.operation = 'MULTIPLY'; sp4.inputs[1].default_value = 0.5
    link(nt, inv.outputs[0], sp4.inputs[0])
    link(nt, sp2.outputs[0], sp3.inputs[0]); link(nt, sp4.outputs[0], sp3.inputs[1])
    link(nt, sp3.outputs[0], bsdf.inputs['Specular IOR Level'])
    link(nt, bsdf.outputs[0], out.inputs['Surface'])
    return mat


def _cornea_material():
    """1.7.2: a wet, reflective but NON-refracting shell. The glass dome (IOR 1.376) bent the sclera at its rim
    into a bright white ring round the iris (the doll-eye look in close-ups); with plain reflection the iris keeps
    its dark limbal edge and texture, and the catchlight and wet shine stay."""
    m = bpy.data.materials.new('cornea'); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    gl = nt.nodes.new('ShaderNodeBsdfGlossy'); gl.inputs['Roughness'].default_value = 0.02
    fr = nt.nodes.new('ShaderNodeFresnel'); fr.inputs['IOR'].default_value = 1.376   # real cornea reflectance
    mx = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(fr.outputs[0], mx.inputs[0]); nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(gl.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs['Surface'])
    return m


def build_eyes(spec, L):
    """Each eye = eyeball with a slightly sunken, flat iris + a clear, wet cornea dome in front.
    The cornea reflects (wet shine, catchlight) but does not bend light: see _cornea_material."""
    mat = _eye_material(spec)
    cmat = _cornea_material()
    eyes = []
    radius = spec['eyes'].get('radius_m', 0.0115)
    for key in ('eye_l', 'eye_r'):
        c = L[key]
        bpy.ops.mesh.primitive_uv_sphere_add(segments=192, ring_count=128, radius=1.0, location=tuple(c))   # dense: no banding in the shine
        o = bpy.context.active_object
        o.name = key
        # flatten the iris into a shallow disc behind where the cornea will sit
        for v in o.data.vertices:
            if v.co.y < -0.86:
                v.co.y = -0.86
        o.scale = (radius, radius, radius)
        o.location = Vector(c) + Vector((0, spec['eyes'].get('forward_m', 0.0), 0))
        bpy.ops.object.shade_smooth()
        o.data.materials.append(mat)
        eyes.append(o)
        # cornea: the front cap of a slightly larger sphere, pushed forward into a dome
        bpy.ops.mesh.primitive_uv_sphere_add(segments=192, ring_count=128, radius=1.0, location=tuple(o.location))
        k = bpy.context.active_object; k.name = key + '-cornea'
        import bmesh
        bm = bmesh.new(); bm.from_mesh(k.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().y > -0.845], context='FACES')   # edge hides in the dark limbal ring
        for v in bm.verts:
            v.co.x *= 1.0; v.co.z *= 1.0
            v.co.y = -0.845 + (v.co.y + 0.845) * 1.6     # bulge
        bm.to_mesh(k.data); bm.free()
        k.scale = (radius * 1.012, radius * 1.012, radius * 1.012)
        bpy.ops.object.shade_smooth()
        k.data.materials.append(cmat)
        # shadow rays can't bend through the glass dome, so the cornea blacked out direct light on the iris and
        # it looked dull and flat; the real eye's iris is lit through the cornea
        k.visible_shadow = False
    return eyes
