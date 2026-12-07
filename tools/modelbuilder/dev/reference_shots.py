"""One-off (Doc approved, hard cap $1.00, no retries): more finished photos of the blonde example's target woman,
for checking the Blender remake from every angle. Image 1 = the finished portrait (her identity), image 2 = a Blender
render that only sets the camera angle, pose and framing."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import engine
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'reference-shots')
CAP, CEILING = 1.00, 0.15          # worst case per call is well above the ~$0.05-0.10 list price
MODEL = 'gemini-nano-banana-2.1'    # the model that made the target portrait
ID = ("Image 1 is a real photograph of a woman. Image 2 is a 3D render that ONLY shows the camera angle, head turn, pose "
      "and framing to use; ignore its face, skin, hair and lighting. Make a new real photograph of the SAME woman as image 1: "
      "exactly her face shape and proportions, eyes, nose, lips, brows, light freckles, the single small mole on her cheek in "
      "the same place, her honey-blonde long straight hair with darker roots and the same parting, her skin tone, her slim "
      "neck and collarbones, and her soft closed-mouth smile. She wears the same dusty steel-blue crepe dress with thin "
      "spaghetti straps. Same warm taupe studio backdrop and soft light as image 1. Real skin texture, real hair strands, "
      "photorealistic, adult woman, tasteful studio photo, no text, no watermark.")
shots = [
    ('profile', 'head-turn+90', 'A pure side profile, exactly like the head turn in image 2.'),
    ('three-quarter-left', 'head-turn-35', 'Head turned about 35 degrees, exactly like image 2.'),
    ('three-quarter-right', 'head-turn+35', 'Head turned about 35 degrees, exactly like image 2.'),
    ('half-body', 'half+20', 'Waist-up framing and pose like image 2.'),
    ('full-body', 'full+0', 'Full-length standing photo like image 2, black stiletto pumps, the dress is a midi length.'),
    ('close-up', 'detail-eyes', 'A tight close-up of her eyes and cheeks like image 2, showing real skin pores, fine vellus '
                                'hair, natural lashes and brow hairs in sharp detail.'),
]
os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
ident = open(os.path.join(HERE, 'in', 'portrait.jpg'), 'rb').read()
spent, log = 0.0, []
for name, guide, how in shots:
    if spent + CEILING > CAP + 1e-9:
        log.append({'shot': name, 'skipped': 'cap'}); continue
    spent += CEILING
    try:
        out = engine.gemini_image(os.environ['GEMINI_API_KEY'], MODEL, f'{ID} {how}',
                                  [ident, open(os.path.join(HERE, 'in', guide + '.jpg'), 'rb').read()])
        open(os.path.join(HERE, 'out', name + '.jpg'), 'wb').write(out)
        log.append({'shot': name, 'ok': True})
    except Exception as e:
        log.append({'shot': name, 'ok': False, 'error': str(e)[:300]})
n = len([l for l in log if 'skipped' not in l])
json.dump({'calls': n, 'worst_case_usd': round(spent, 2), 'list_price_usd_estimate': round(0.0504 * n, 3), 'log': log},
          open(os.path.join(HERE, 'out', 'result.json'), 'w'), indent=2)
print(open(os.path.join(HERE, 'out', 'result.json')).read())
