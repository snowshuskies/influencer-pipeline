"""One-off test (blonde example, 2 photos, hard cap $0.20, no retries).
The Blender render IS the model: the AI only makes it look like a real photograph.
Shot 1 (portrait) is enhanced from the render; shot 2 (full body) uses shot 1 as her identity reference."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import engine
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'enhance-test')
CAP, CEILING = 0.20, 0.10
MODEL = 'gemini-nano-banana-2.1'
KEEP = ("Keep exactly from the render: her face shape and proportions, light blue eyes, long straight blonde hair with darker "
        "grown-out roots and the same parting, the single small mole on her left cheek (right side of the picture) and no other "
        "moles, her tall slim build and body proportions, her pose, the camera angle and the framing, the fitted dusty-blue midi "
        "slip dress with thin straps, and the black patent stiletto pumps.")
REAL = ("Make it a real photograph: real skin texture with fine pores, soft natural makeup, real hair strands with a few "
        "flyaways, real fabric with natural folds, natural relaxed hands, natural catchlights in the eyes. Remove every trace of "
        "CGI, 3D or plastic look. Expression: a playful, confident slight smile. Professional fashion photo studio with a warm-grey "
        "seamless paper backdrop and soft directional key light, shot on a full-frame camera. Adult woman, tasteful fashion "
        "photo. Photorealistic, no text, no watermark.")
shots = [
    ('portrait', [], f"Image 1 is a 3D render of a fictional woman. Turn it into a real photograph of the same woman. {KEEP} {REAL}"),
    ('full-body', ['out/portrait.jpg'], f"Image 1 is a photo of the woman (her identity: keep her face, eyes, hair and mole exactly). "
        f"Image 2 is a 3D render of her. Turn image 2 into a real full-length photograph of the woman from image 1. {KEEP} {REAL}"),
]
os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
spent, log = 0.0, []
for name, refs, prompt in shots:
    if spent + CEILING > CAP + 1e-9:
        log.append({'shot': name, 'skipped': 'cap'}); continue
    imgs = [open(os.path.join(HERE, r), 'rb').read() for r in refs if os.path.exists(os.path.join(HERE, r))]
    if refs and not imgs:
        log.append({'shot': name, 'skipped': 'no identity reference'}); continue
    imgs.append(open(os.path.join(HERE, 'in', name + '.jpg'), 'rb').read())
    spent += CEILING
    try:
        out = engine.gemini_image(os.environ['GEMINI_API_KEY'], MODEL, prompt, imgs)
        open(os.path.join(HERE, 'out', name + '.jpg'), 'wb').write(out)
        log.append({'shot': name, 'ok': True})
    except Exception as e:
        log.append({'shot': name, 'ok': False, 'error': str(e)[:300]})
n = len([l for l in log if 'skipped' not in l])
json.dump({'calls': n, 'worst_case_usd': round(spent, 2), 'list_price_usd': round(0.0504 * n, 3), 'log': log},
          open(os.path.join(HERE, 'out', 'result.json'), 'w'), indent=2)
print(open(os.path.join(HERE, 'out', 'result.json')).read())
