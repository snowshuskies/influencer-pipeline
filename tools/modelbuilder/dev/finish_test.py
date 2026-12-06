"""One-off test (Doc OK'd 3 photos, cap $0.30): the AI designs her look, Blender only sets angle, framing and mole spots.
Shot 1 creates her face from the description and becomes her identity reference for shots 2 and 3. No retries."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import engine
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'finish-test')
CAP, CEILING = 0.30, 0.10
MODEL = 'gemini-nano-banana-2.1'
HER = ("a strikingly attractive but natural-looking fictional American woman, 27, honey-blonde shoulder-length hair with soft "
       "natural waves, blue-grey eyes, light warm skin with a few faint freckles across the nose, defined cheekbones, full lips, "
       "a small dark mole on HER right cheek just below the eye (left side of the picture) and a tiny beauty mark just above the "
       "left corner of her lips (right side of the picture), and no other moles")
STYLE = ("Styled like a high-end lifestyle Instagram photo: soft natural makeup, warm golden window light, shallow depth of field, "
         "a bright cosy apartment softly blurred behind her, a fitted cream ribbed knit top, relaxed natural posture, a calm "
         "confident half-smile. Shot on a full-frame camera, 85mm, real skin texture with pores, real hair strands with flyaways, "
         "natural catchlights. Adult woman. Photorealistic, no text, no watermark.")
GUIDE = ("The 3D render is ONLY a guide for camera angle, head turn, framing and body pose, and shows where her two moles sit. "
         "Do NOT copy its face, its plastic look, its grey backdrop, its clothes or its hair; ")
shots = [
    ('front', [], f"Create a real photograph of {HER}. {GUIDE}match its straight-on head-and-shoulders framing. {STYLE}"),
    ('three-quarter', ['out/front.jpg'], f"Image 1 is the woman (her identity: keep her face, eyes, hair, skin and both moles exactly). "
        f"Image 2 is a 3D render. {GUIDE}match its three-quarter head turn and framing. Same woman as image 1. {STYLE}"),
    ('half-body', ['out/front.jpg'], f"Image 1 is the woman (her identity: keep her face, eyes, hair, skin and both moles exactly). "
        f"Image 2 is a 3D render. {GUIDE}match its waist-up framing, slight turn and relaxed arms. Same woman as image 1. "
        f"She wears the cream knit top with light-wash high-waisted jeans. {STYLE}"),
]
os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
spent, log = 0.0, []
for name, refs, prompt in shots:
    if spent + CEILING > CAP + 1e-9:
        log.append({'shot': name, 'skipped': 'cap'}); continue
    imgs = [open(os.path.join(HERE, r), 'rb').read() for r in refs if os.path.exists(os.path.join(HERE, r))]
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
