"""Builds a model from her spec inside Blender and renders shots.

Run by the Model Builder app (never by hand):
  blender --background --factory-startup --python build_model.py -- --spec spec.json --out DIR --mode preview|portfolio|facemap [--shots a,b] [--gpu]

Prints machine-readable lines the app shows as progress:
  MB:STAGE <text>        MB:TOTAL <n>        MB:SHOT <i> <name> <file>        MB:DONE <json>
"""
import argparse, json, os, shutil, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'steps'))
import bpy
from s1_body import build_body
from s2_skin_marks import build_skin
from s3_eyes import build_eyes
from s4_hair import build_hair, build_brows_lashes
from s5_outfit import build_top, build_jeans, build_dress, build_heels
from s6_light_camera import studio, set_light, camera_for, facemap_camera, PORTFOLIO, PREVIEW, SHOTS
from util import bvh_of


def say(*a):
    print('MB:' + ' '.join(str(x) for x in a), flush=True)


def photo_finish(path, r):
    """Camera look on the saved frame: fine sensor grain and a soft lens vignette. A perfectly clean,
    evenly lit frame is one of the things that reads as CG; real photos always carry both."""
    import numpy as np
    grain, vig = r.get('grain', 0.014), r.get('vignette', 0.14)
    if not grain and not vig:
        return
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32); img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    yy, xx = np.mgrid[0:h, 0:w]
    rr = ((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2
    px[..., :3] *= (1 - vig * np.clip(rr / 2, 0, 1) ** 1.5)[..., None]
    rng = np.random.default_rng(len(path))
    lum = rng.normal(0, grain, (h, w, 1)).astype(np.float32)
    col = rng.normal(0, grain * 0.35, (h, w, 3)).astype(np.float32)
    px[..., :3] = np.clip(px[..., :3] + (lum + col) * (0.5 + 0.5 * np.sqrt(np.clip(px[..., :3], 0, 1))), 0, 1)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = path; img.file_format = 'JPEG'; img.save()
    bpy.data.images.remove(img)


def use_gpu(sc):
    prefs = bpy.context.preferences.addons['cycles'].preferences
    for kind in ('OPTIX', 'CUDA', 'HIP', 'ONEAPI'):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
        except (TypeError, ValueError):
            continue
        gpus = [d for d in prefs.devices if d.type == kind]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == kind
            sc.cycles.device = 'GPU'
            return f'{kind}: {gpus[0].name}'
    sc.cycles.device = 'CPU'
    return 'CPU'


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument('--spec', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--mode', default='preview', choices=['preview', 'portfolio', 'facemap'])
    ap.add_argument('--shots', default='')
    ap.add_argument('--gpu', action='store_true')
    a = ap.parse_args(argv)
    spec = json.load(open(a.spec, encoding='utf-8'))
    out = a.out
    os.makedirs(os.path.join(out, 'renders'), exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    t0 = time.time()
    say('STAGE Shaping body and face')
    body, L = build_body(spec, os.path.join(HERE, 'assets'))
    bvh = bvh_of(body)
    say('STAGE Skin and identity marks')
    marks = build_skin(spec, body, bvh, L)
    eyes = build_eyes(spec, L)
    fast = a.mode != 'portfolio'
    say('STAGE Growing hair')
    build_brows_lashes(spec, bvh, L, eyes)
    if a.mode != 'facemap':
        hs = dict(spec['hair'])
        if fast:
            hs['count'] = min(hs.get('count', 45000), 15000)
        build_hair(dict(spec, hair=hs), body, L)
        say('STAGE Dressing her')
        if spec.get('outfit', {}).get('style') == 'dress':
            build_dress(spec, body, L, bvh)
        else:
            build_top(spec, body, L); build_jeans(spec, body, L)
        build_heels(spec, body, L)
    rigs = studio(spec.get('render', {}).get('backdrop_glow', 0.55), spec.get('render', {}).get('rim', 0.0), spec.get('render', {}).get('catchlight', 1.0))   # rim off: shining through the hair on her shoulders it burnt a white patch; the reference photos have no back light
    # the catchlight shows ONLY in the eyes (light linking): seen by the skin and hair it made her look oily
    cl = bpy.data.objects.get('catchlight')
    if cl is not None:
        rc = bpy.data.collections.new('catchlight-receivers')
        for o in bpy.data.objects:
            if o.name.endswith('-cornea'):
                rc.objects.link(o)
        cl.light_linking.receiver_collection = rc
    with open(os.path.join(out, 'marks.json'), 'w', encoding='utf-8') as fh:
        json.dump([{**m, 'xyz_m': [round(c, 5) for c in p]} for m, p in marks], fh, indent=2)

    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    device = use_gpu(sc) if a.gpu else 'CPU'
    say('STAGE Rendering on', device)
    r = spec.get('render', {})
    sc.cycles.use_denoising = True   # previews stay fast; see the portfolio settings below
    for k, v in (('denoising_prefilter', 'ACCURATE'), ('denoising_quality', 'HIGH')):
        if hasattr(sc.cycles, k):
            try:
                setattr(sc.cycles, k, v)
            except Exception:
                pass
    # Khronos PBR Neutral keeps skin warm and saturated like a camera does; AgX drained the warmth out of
    # bright skin (she read pale grey-pink next to the photo). Exposures in saved specs were tuned for AgX,
    # so the neutral view gets the matching offset.
    view = r.get('view', 'Khronos PBR Neutral')
    sc.view_settings.view_transform = view
    sc.view_settings.look = r.get('look', 'None' if view != 'AgX' else 'AgX - Medium High Contrast')
    sc.view_settings.exposure = r.get('exposure', 0.0) + (-0.3 if view.startswith('Khronos') and 'view' not in r else 0.0)   # -0.3 with the round 28 side key (was -0.45)
    sc.render.image_settings.file_format = 'JPEG'
    sc.render.image_settings.quality = 92

    if a.mode == 'facemap':
        sc.cycles.samples = 24
        sc.render.resolution_x = sc.render.resolution_y = 800
        set_light(rigs, 'soft-studio', 0)
        cam, info = facemap_camera(L)
        sc.camera = cam
        sc.render.filepath = os.path.join(out, 'facemap.jpg')
        say('TOTAL 1')
        bpy.ops.render.render(write_still=True)
        with open(os.path.join(out, 'facemap.json'), 'w') as fh:
            json.dump(info, fh)
        say('SHOT 1 facemap', sc.render.filepath)
        say('DONE', json.dumps({'seconds': round(time.time() - t0), 'device': device}))
        return

    if a.mode == 'preview':
        shots = PREVIEW
        sc.cycles.samples = r.get('preview_samples', 24)
        sc.render.resolution_x, sc.render.resolution_y = 540, 675
    else:
        shots = PORTFOLIO
        sc.cycles.samples = r.get('samples', 64)
        # the noise filter smooths away pores, skin texture and single brow hairs (a big part of the waxy CG
        # look). Final photos are rendered clean with more samples instead; the leftover noise reads as grain
        if not r.get('denoise', False):
            sc.cycles.use_denoising = False
            sc.cycles.samples = max(sc.cycles.samples, r.get('clean_samples', 384))
        sc.render.resolution_x, sc.render.resolution_y = r.get('resolution', [1080, 1350])
    if a.shots:
        shots = [SHOTS[n] for n in a.shots.split(',') if n in SHOTS]
    folder = os.path.join(out, 'renders' if a.mode == 'portfolio' else 'preview')
    os.makedirs(folder, exist_ok=True)
    say('TOTAL', len(shots))
    for i, shot in enumerate(shots, 1):
        set_light(rigs, shot['light'], shot['yaw'])
        sc.camera = camera_for(shot, L)
        sc.render.filepath = os.path.join(folder, shot['name'] + '.jpg')
        bpy.ops.render.render(write_still=True)
        photo_finish(sc.render.filepath, r)
        say('SHOT', i, shot['name'], sc.render.filepath)
    if a.mode == 'portfolio':
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, spec['model_id'] + '.blend'))
    say('DONE', json.dumps({'seconds': round(time.time() - t0), 'device': device, 'shots': len(shots)}))


try:
    main()
except Exception as e:  # the app shows this line to the user
    import traceback; traceback.print_exc()
    say('ERROR', str(e).replace('\n', ' '))
    sys.exit(1)
