"""STEP 5 - Clothes: a fitted top cut from the body surface itself, so it always fits."""
import numpy as np
import bpy
import bmesh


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
