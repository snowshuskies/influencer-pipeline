"""STEP 6 - Lighting presets and the portfolio camera angles.

The 42-photo portfolio is a list of camera positions and lights; every
shot is rendered from the same 3D person, so the set is perfectly
consistent.
"""
import math
import bpy
import numpy as np
from mathutils import Vector

# framing: distance m, lens mm, aim height relative to the eyes (m)
FRAMING = {'eye': (0.35, 100, 0.0), 'head': (0.95, 85, -0.035), 'half': (1.32, 70, -0.155),
           'full': (4.6, 70, -0.74), 'feet': (1.1, 70, -1.55)}


def _shots():
    s = []
    add = lambda name, yaw, pitch, framing, light='soft-studio': s.append(
        {'name': name, 'yaw': yaw, 'pitch': pitch, 'framing': framing, 'light': light})
    for y in (-90, -60, -35, -15, 0, 15, 35, 60, 90):               # 9 head turns
        add(f'head-turn{y:+d}', y, 0, 'head')
    for y in (-35, 0, 35):                                          # 6 high / low
        add(f'head-high{y:+d}', y, 22, 'head')
        add(f'head-low{y:+d}', y, -12, 'head')
    for y in (135, 180, -135):                                      # 3 back of head
        add(f'head-back{y:+d}', y, 0, 'head')
    for y in (-35, 0, 35):                                          # 3 window light
        add(f'head-window{y:+d}', y, 0, 'head', 'window')
    add('detail-eyes', 10, 0, 'eye')                                # 3 details
    add('detail-eyes-left', 35, 0, 'eye')
    add('detail-eyes-right', -35, 0, 'eye')
    for y in (-45, -20, 0, 20, 45):                                 # 10 half body
        add(f'half{y:+d}', y, 4, 'half')
        add(f'half-window{y:+d}', y, 4, 'half', 'window')
    for y in (0, 45, 90, 135, 180, -135, -90, -45):                 # 8 full body turnaround
        add(f'full{y:+d}', y, 3, 'full')
    return s


PORTFOLIO = _shots()          # 42 shots
assert len(PORTFOLIO) == 42, len(PORTFOLIO)
PREVIEW = [p for p in PORTFOLIO if p['name'] in ('head-turn+0', 'head-turn+35', 'half+20', 'full+0')]
# extra angles that are not part of the 42 (checks and hero shots)
EXTRA = [{'name': 'feet+30', 'yaw': 30, 'pitch': 8, 'framing': 'feet', 'light': 'soft-studio'},
         {'name': 'hero+20', 'yaw': 20, 'pitch': 2, 'framing': 'full', 'light': 'soft-studio'},
         {'name': 'hero-window+20', 'yaw': 20, 'pitch': 2, 'framing': 'full', 'light': 'window'}]
SHOTS = {p['name']: p for p in PORTFOLIO + EXTRA}


def _area(name, loc, size, energy, color, mirror=True):
    sc = bpy.context.scene
    L = bpy.data.lights.new(name, 'AREA'); L.shape = 'DISK'; L.size = size
    L.energy = energy; L.color = color
    o = bpy.data.objects.new(name, L); o.location = loc
    if not mirror:   # lights the skin but never shows up as a big grey disc over the pupils
        o.visible_glossy = False
    sc.collection.objects.link(o)
    # the rim aims at her head: aimed at chest height its narrow beam burnt the tops of the shoulders white
    o['aim_z'] = 1.72 if name == 'rim' else 1.5
    d = Vector((0, 0, o['aim_z'])) - Vector(loc)
    o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    if name == 'rim':   # the rim sits close to the backdrop: a narrow beam keeps it off the wall (it made a bright streak)
        L.spread = math.radians(35)
    return o


def _catchlight(name, loc, size, strength):
    """A softbox face seen ONLY in reflections. A real softbox is far brighter to look at than a big Cycles area
    light of the same power, so the eyes had no catchlight at all (the photo has a clear white one) and looked dead."""
    sc = bpy.context.scene
    me = bpy.data.meshes.new(name)
    r = size / 2   # round with a soft edge: a hard square read as a white box stuck on the pupil
    vs = [(0, 0, 0)] + [(r * math.cos(a), r * math.sin(a), 0) for a in np.linspace(0, 2 * math.pi, 33)[:-1]]
    me.from_pydata(vs, [], [(0, i, i % 32 + 1) for i in range(1, 33)])
    o = bpy.data.objects.new(name, me)
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (1.0, 0.97, 0.93, 1)
    tc = nt.nodes.new('ShaderNodeTexCoord'); ln = nt.nodes.new('ShaderNodeVectorMath'); ln.operation = 'LENGTH'
    nt.links.new(tc.outputs['Object'], ln.inputs[0])
    fall = nt.nodes.new('ShaderNodeMapRange'); fall.inputs['From Min'].default_value = 0.35 * r
    fall.inputs['From Max'].default_value = r; fall.inputs['To Min'].default_value = strength; fall.inputs['To Max'].default_value = 0.0
    nt.links.new(ln.outputs['Value'], fall.inputs['Value']); nt.links.new(fall.outputs['Result'], em.inputs['Strength'])
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(em.outputs[0], out.inputs['Surface'])
    me.materials.append(m)
    o.visible_camera = False; o.visible_diffuse = False; o.visible_shadow = False
    o.visible_transmission = False; o.visible_volume_scatter = False
    o.location = loc; o['aim_z'] = 1.6
    sc.collection.objects.link(o)
    d = Vector((0, 0, 1.6)) - Vector(loc)
    o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return o


def studio(bg_glow=0.55, rim=0.0, catch=1.0):
    """Builds both light presets once; set_light() switches between them per shot."""
    sc = bpy.context.scene
    w = bpy.data.worlds.new('world'); sc.world = w; w.use_nodes = True
    bg = w.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (0.32, 0.30, 0.29, 1); bg.inputs['Strength'].default_value = 0.08
    rigs = {
        # big soft key with a real but lower fill (about 4:1): the earlier 3:1 lit her evenly from every side,
        # which flattened the face and read as CG; real portraits model the face with one dominant light.
        # big soft key, real fill (not 8:1) and a low front bounce like a reflector under the face:
        # with too little fill the shadow side of the nose went deep red-brown and read as a painted stripe
        # round 21: key 4.5 m and fill 40 W; the 3.2 m key with 26 W fill drew a dark band down the shadow side of the nose
        # round 28: a smaller key further to the side plus a warm, low fill. The photo's lit cheek is ~237 and
        # its shadow cheek ~172 and warm; the big frontal key gave ~200 on both sides (flat, CG). Now 234 / 173.
        'soft-studio': [_area('key', (-1.4, -1.7, 2.3), 2.0, 120, (1.0, 0.96, 0.92)),
                        _area('fill', (1.6, -1.2, 1.4), 2.6, 24, (1.0, 0.8, 0.66)),
                        _area('bounce', (0.0, -1.7, 1.0), 2.0, 10, (1.0, 0.95, 0.9), mirror=False),
                        _area('rim', (0.9, 1.4, 2.1), 0.8, 40 * rim, (1.0, 0.93, 0.85))]
                       + ([_catchlight('catchlight', (-1.05, -1.35, 2.35), 0.8, 400 * catch)] if catch else []),
        'window': [_area('window', (-1.6, -0.6, 1.7), 2.2, 110, (1.0, 0.92, 0.82)),
                   _area('bounce', (1.2, -1.2, 1.2), 2.0, 20, (1.0, 0.9, 0.85))],
    }
    bpy.ops.mesh.primitive_plane_add(size=14, location=(0, 2.0, 0))
    wall = bpy.context.active_object; wall.name = 'backdrop'; wall.rotation_euler = (math.radians(90), 0, 0)
    bpy.ops.mesh.primitive_plane_add(size=14, location=(0, 0, 0))
    floor = bpy.context.active_object
    m = bpy.data.materials.new('backdrop'); m.use_nodes = True
    # not a perfectly even grey: a painted studio backdrop has soft, blotchy light and colour changes,
    # which the portrait lens blurs; a flat colour behind her is a strong CG cue
    nt = m.node_tree; pb = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord'); nz = nt.nodes.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 0.35; nz.inputs['Detail'].default_value = 2.0
    nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.3; ramp.color_ramp.elements[0].color = (0.3, 0.25, 0.205, 1)   # warm taupe studio paper (as bright as the photo's)
    ramp.color_ramp.elements[1].position = 0.7; ramp.color_ramp.elements[1].color = (0.46, 0.39, 0.32, 1)
    nt.links.new(nz.outputs['Fac'], ramp.inputs['Fac']); nt.links.new(ramp.outputs['Color'], pb.inputs['Base Color'])
    m.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.9
    floor.data.materials.append(m)
    # the wall gets a soft background light: a glow behind her head that falls off to the edges, like a
    # studio background light (the wall was lit only by spill and came out much darker than the photo's)
    mw = m.copy(); mw.name = 'backdrop-wall'; nt = mw.node_tree; pb = nt.nodes['Principled BSDF']
    tc2 = nt.nodes.new('ShaderNodeTexCoord')
    dist = nt.nodes.new('ShaderNodeVectorMath'); dist.operation = 'DISTANCE'
    dist.inputs[1].default_value = (0.0, 1.55, 0.0)    # wall-local: y is height
    nt.links.new(tc2.outputs['Object'], dist.inputs[0])
    fall = nt.nodes.new('ShaderNodeMapRange')
    fall.inputs['From Min'].default_value = 0.0; fall.inputs['From Max'].default_value = 2.6
    fall.inputs['To Min'].default_value = 1.0; fall.inputs['To Max'].default_value = 0.25
    nt.links.new(dist.outputs['Value'], fall.inputs['Value'])
    st = nt.nodes.new('ShaderNodeMath'); st.operation = 'MULTIPLY'; st.inputs[1].default_value = bg_glow
    nt.links.new(fall.outputs['Result'], st.inputs[0])
    nt.links.new(pb.inputs['Base Color'].links[0].from_socket, pb.inputs['Emission Color'])
    nt.links.new(st.outputs[0], pb.inputs['Emission Strength'])
    wall.data.materials.append(mw)
    return rigs


def set_light(rigs, name, yaw=0):
    """Turns one preset on. Lights turn with the camera so every angle is lit the same way."""
    for key, lights in rigs.items():
        for o in lights:
            o.hide_render = key != name
    rot = math.radians(yaw)
    for o in rigs[name]:
        if 'home' not in o:
            o['home'] = tuple(o.location)
        x, y, z = o['home']
        o.location = (x * math.cos(rot) - y * math.sin(rot), x * math.sin(rot) + y * math.cos(rot), z)
        d = Vector((0, 0, o.get('aim_z', 1.5))) - o.location
        o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def camera_for(shot, L):
    dist, lens, drop = FRAMING[shot['framing']]
    ec = (L['eye_l'] + L['eye_r']) / 2
    target = Vector((ec[0], ec[1] + 0.05, ec[2] + drop))
    y, p = math.radians(shot['yaw']), math.radians(shot['pitch'])
    off = Vector((math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p))) * dist
    cam = bpy.data.cameras.new(shot['name']); cam.lens = lens
    cam.dof.use_dof = shot['framing'] == 'head'   # eye close-ups: at 35 cm even f/8 kept only ~6 mm sharp, so the skin blurred
    # f/8 (round 26): at f/2.8 only ~2 cm stayed sharp, so the hair beside the face melted into a soft sheet;
    # the reference photos keep single strands sharp. The backdrop is far enough behind to stay soft.
    cam.dof.aperture_fstop = 8.0 if shot['framing'] == 'head' else 4.5
    # focus exactly on the front of the nearer eye (it was set 1 cm in front of the eyes, so close-ups
    # and the f/2.8 head shots came out soft and the skin detail was lost in the blur)
    pos = target + off
    cam.dof.focus_distance = min((pos - Vector(L['eye_l'])).length, (pos - Vector(L['eye_r'])).length) - 0.011
    o = bpy.data.objects.new('cam-' + shot['name'], cam); o.location = target + off
    o.rotation_euler = (target - o.location).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.scene.collection.objects.link(o)
    _backdrop_behind(off, ec)
    return o


def facemap_camera(L, width_m=0.30):
    """Straight-on flat (orthographic) camera: each pixel maps to an exact mm on her face,
    so the app can place a mole where you click."""
    ec = (L['eye_l'] + L['eye_r']) / 2
    cam = bpy.data.cameras.new('facemap'); cam.type = 'ORTHO'; cam.ortho_scale = width_m
    o = bpy.data.objects.new('cam-facemap', cam)
    o.location = (ec[0], ec[1] - 1.0, ec[2] - 0.03)
    o.rotation_euler = (math.radians(90), 0, 0)
    bpy.context.scene.collection.objects.link(o)
    _backdrop_behind(Vector((0, -1, 0)), ec)
    return o, {'width_mm': width_m * 1000, 'centre_up_mm': -30.0}


def _backdrop_behind(off, ec):
    wall = bpy.data.objects.get('backdrop')
    if wall:
        back = Vector((-off.x, -off.y, 0)).normalized() * 2.0
        wall.location = (back.x, ec[1] + back.y, 0)
        wall.rotation_euler = (math.radians(90), 0, math.atan2(-off.x, off.y) + math.pi)
