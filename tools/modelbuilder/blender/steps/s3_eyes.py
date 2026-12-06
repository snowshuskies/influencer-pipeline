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
    cr.elements[1].position = 1.0; cr.elements[1].color = (0.70, 0.66, 0.63, 1)   # sclera (never pure white)
    ir = tuple(e['iris_rgb'])
    for pos, c in ((0.20, (0.01, 0.01, 0.01)), (0.235, tuple(x * 0.6 for x in ir)), (0.33, tuple(min(1, x * 1.5) for x in ir)),
                   (iris_r - 0.06, ir), (iris_r - 0.03, (0.02, 0.025, 0.03)), (iris_r + 0.04, (0.66, 0.6, 0.57))):
        el = cr.elements.new(pos); el.color = (*c, 1)
    link(nt, r.outputs['Value'], ramp.inputs['Fac'])
    # iris fibres
    streak = node(nt, 'ShaderNodeTexWave', (-350, -300), Scale=2.0, Distortion=6.0, Detail=4.0)
    streak.wave_type = 'RINGS'; streak.rings_direction = 'Z'
    link(nt, tc.outputs['Object'], streak.inputs['Vector'])
    mixf = node(nt, 'ShaderNodeMix', (0, -100)); mixf.data_type = 'RGBA'; mixf.blend_type = 'MULTIPLY'
    mixf.inputs['Factor'].default_value = 0.35
    link(nt, ramp.outputs['Color'], mixf.inputs[6]); link(nt, streak.outputs['Color'], mixf.inputs[7])
    # back of the eye is just sclera
    sel = node(nt, 'ShaderNodeMix', (300, 0)); sel.data_type = 'RGBA'
    link(nt, front.outputs[0], sel.inputs['Factor'])
    sel.inputs[6].default_value = (0.66, 0.58, 0.55, 1)
    link(nt, mixf.outputs[2], sel.inputs[7])
    link(nt, sel.outputs[2], bsdf.inputs['Base Color'])
    bsdf.inputs['Subsurface Weight'].default_value = 0.15
    bsdf.inputs['Subsurface Scale'].default_value = 0.0004   # the default 5 cm glowed red at the eye corners
    bsdf.inputs['Coat Weight'].default_value = 1.0
    bsdf.inputs['Coat Roughness'].default_value = 0.0
    link(nt, bsdf.outputs[0], out.inputs['Surface'])
    return mat


def build_eyes(spec, L):
    mat = _eye_material(spec)
    eyes = []
    radius = spec['eyes'].get('radius_m', 0.0115)
    for key in ('eye_l', 'eye_r'):
        c = L[key]
        bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=1.0, location=tuple(c))
        o = bpy.context.active_object
        o.name = key
        o.scale = (radius, radius, radius)
        o.location = Vector(c) + Vector((0, spec['eyes'].get('forward_m', 0.0), 0))
        bpy.ops.object.shade_smooth()
        o.data.materials.append(mat)
        eyes.append(o)
    return eyes
