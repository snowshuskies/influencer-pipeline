"""One-off (Doc approved 2026-12-08, hard cap $1.00, no retries): the blonde example's reference photos relit with
flat, even, shadowless light, so the face and body shapes can be read clearly. Image 1 = the finished portrait (her
identity); image 2 = the reference photo to relight (same angle, pose and framing)."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import engine
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'flat-refs')
CAP, CEILING = 1.00, 0.15          # worst case per call is well above the ~$0.05 list price
MODEL = 'gemini-nano-banana-2.1'    # the model that made the target portrait
LIGHT = ("Relight it with flat, even, shadowless studio light: a very large soft light right behind the camera plus "
         "equal soft fill from both sides and from below, like a high-key beauty or product reference photo. No heavy "
         "shadows anywhere: both sides of the face equally lit, no dark side, no deep shadow under the chin, nose, jaw "
         "or cheekbones, no shadow on the neck or under the arms, low contrast, so the true 3D shape of the face, "
         "cheekbones, jaw, nose, lips, neck, collarbones, shoulders, waist, hips and legs is clearly readable. ")
KEEP = ("Keep everything else exactly the same: the same woman, same face shape and proportions, eyes, nose, lips, "
        "brows, light freckles, the single small mole in the same place, same honey-blonde hair, same expression, same "
        "head angle, pose, framing, dusty steel-blue dress and warm taupe backdrop. Real skin texture, photorealistic, "
        "adult woman, tasteful studio photo, no text, no watermark.")
shots = [
    ('front', 'Image 1 is a real photograph of a woman. Make the same photograph again. '),
    ('three-quarter-left', 'Image 1 is a real photograph of a woman (her identity). Image 2 is another photo of her. Make image 2 again. '),
    ('three-quarter-right', 'Image 1 is a real photograph of a woman (her identity). Image 2 is another photo of her. Make image 2 again. '),
    ('profile', 'Image 1 is a real photograph of a woman (her identity). Image 2 is a side-profile photo of her. Make image 2 again, a pure side profile. '),
    ('half-body', 'Image 1 is a real photograph of a woman (her identity). Image 2 is a waist-up photo of her. Make image 2 again. '),
    ('full-body', 'Image 1 is a real photograph of a woman (her identity). Image 2 is a full-length photo of her. Make image 2 again, full length, black stiletto pumps. '),
]
os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
ident = open(os.path.join(HERE, 'in', 'portrait.jpg'), 'rb').read()
spent, log = 0.0, []
for name, lead in shots:
    if spent + CEILING > CAP + 1e-9:
        log.append({'shot': name, 'skipped': 'cap'}); continue
    spent += CEILING
    refs = [ident] if name == 'front' else [ident, open(os.path.join(HERE, 'in', name + '.jpg'), 'rb').read()]
    try:
        out = engine.gemini_image(os.environ['GEMINI_API_KEY'], MODEL, lead + LIGHT + KEEP, refs)
        open(os.path.join(HERE, 'out', name + '.jpg'), 'wb').write(out)
        log.append({'shot': name, 'ok': True})
    except Exception as e:
        log.append({'shot': name, 'ok': False, 'error': str(e)[:300]})
n = len([l for l in log if 'skipped' not in l])
json.dump({'calls': n, 'worst_case_usd': round(spent, 2), 'list_price_usd_estimate': round(0.0504 * n, 3), 'log': log},
          open(os.path.join(HERE, 'out', 'result.json'), 'w'), indent=2)
print(open(os.path.join(HERE, 'out', 'result.json')).read())
