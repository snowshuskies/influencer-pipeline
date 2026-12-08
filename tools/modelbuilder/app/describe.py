"""Turns a plain description ("5'10\" blonde, blue eyes, 150 lbs, C cup, in heels") into her settings.

Runs entirely on this computer (no AI, no cost). Anything it does not understand is
simply left as it was; the app shows a list of what it picked up.
"""
import re

HAIR = {  # word: (melanin, redness)
    'platinum': (0.08, 0.02), 'blonde': (0.16, 0.14), 'blond': (0.16, 0.14), 'honey': (0.3, 0.25),
    'dark blonde': (0.36, 0.1), 'dark blond': (0.36, 0.1), 'dirty blonde': (0.36, 0.1), 'ash blonde': (0.2, 0.04),
    'strawberry': (0.35, 0.75), 'light brown': (0.55, 0.15), 'brunette': (0.8, 0.12), 'brown': (0.75, 0.12),
    'dark brown': (0.88, 0.1), 'black': (0.98, 0.05), 'auburn': (0.6, 0.9), 'red': (0.45, 1.0), 'ginger': (0.4, 1.0),
}
EYES = {  # linear rgb
    'blue': [0.2, 0.27, 0.34], 'light blue': [0.26, 0.38, 0.5], 'green': [0.2, 0.33, 0.24],
    'hazel': [0.26, 0.2, 0.08], 'brown': [0.1, 0.045, 0.018], 'dark brown': [0.03, 0.015, 0.007],
    'grey': [0.2, 0.25, 0.28], 'gray': [0.2, 0.25, 0.28],
}
SKIN = {
    'very fair': [0.58, 0.4, 0.32], 'pale': [0.56, 0.38, 0.3], 'fair': [0.5, 0.34, 0.26], 'light': [0.46, 0.3, 0.22],
    'olive': [0.36, 0.24, 0.14], 'tan': [0.28, 0.16, 0.09], 'tanned': [0.3, 0.18, 0.1],
    'medium': [0.34, 0.2, 0.13], 'brown': [0.18, 0.09, 0.05], 'dark': [0.1, 0.05, 0.028], 'deep': [0.08, 0.04, 0.022],
}
CUPS = {'aa': -0.45, 'a': -0.2, 'b': 0.1, 'c': 0.35, 'd': 0.6, 'dd': 0.8, 'e': 0.85, 'f': 1.0}
COLOURS = {
    'dusty blue': [0.1, 0.155, 0.25], 'steel blue': [0.1, 0.155, 0.25], 'powder blue': [0.3, 0.42, 0.58],
    'black': [0.02, 0.02, 0.022], 'white': [0.8, 0.79, 0.76], 'ivory': [0.78, 0.72, 0.6], 'cream': [0.75, 0.68, 0.55],
    'red': [0.45, 0.03, 0.04], 'navy': [0.03, 0.05, 0.14], 'blue': [0.2, 0.27, 0.4], 'green': [0.1, 0.2, 0.12],
    'emerald': [0.03, 0.22, 0.12], 'pink': [0.7, 0.35, 0.4], 'beige': [0.55, 0.45, 0.33], 'grey': [0.3, 0.3, 0.3],
    'gray': [0.3, 0.3, 0.3], 'yellow': [0.75, 0.6, 0.15], 'brown': [0.2, 0.11, 0.06], 'burgundy': [0.2, 0.02, 0.04],
}


def _has(t, *words):
    return any(re.search(r'\b' + re.escape(w) + r'\b', t) for w in words)


def _height_m(t):
    m = re.search(r"(\d)\s*(?:'|ft|feet|foot|’)\s*(\d{1,2})?\s*(?:\"|in|inches|”|'')?", t)
    if m:
        return round((int(m.group(1)) * 12 + int(m.group(2) or 0)) * 0.0254, 3)
    m = re.search(r'(1[.,]\d{2})\s*m\b', t)
    if m:
        return float(m.group(1).replace(',', '.'))
    m = re.search(r'(1[4-9]\d)\s*cm', t)
    if m:
        return int(m.group(1)) / 100
    return None


def _weight_kg(t):
    m = re.search(r'(\d{2,3})\s*(?:lbs?|pounds?)\b', t)
    if m:
        return int(m.group(1)) * 0.4536
    m = re.search(r'(\d{2,3})\s*kg\b', t)
    if m:
        return float(m.group(1))
    return None


def parse(text, height_now=1.68):
    """Returns (changes, notes): changes is {dotted.path: value}; notes say what was understood."""
    t = ' ' + (text or '').lower().replace('-', ' ') + ' '
    ch, notes = {}, []
    h = _height_m(t)
    if h and 1.4 <= h <= 2.0:
        ch['body.height_m'] = h
        notes.append(f'Height {round(h * 100)} cm')
    elif _has(t, 'tall'):
        ch['body.height_m'] = h = 1.76; notes.append('Tall (176 cm)')
    elif _has(t, 'petite', 'short'):
        ch['body.height_m'] = h = 1.58; notes.append('Petite (158 cm)')
    kg = _weight_kg(t)
    if kg:
        bmi = kg / (h or height_now) ** 2
        w = (bmi - 21.5) / (5.5 if bmi < 21.5 else 12)
        ch['body.weight'] = round(max(-1, min(1, w)), 2)
        notes.append(f'Weight {round(kg)} kg (BMI {bmi:.1f})')
    else:
        for words, w, label in ((('very slim', 'skinny'), -0.6, 'Very slim'), (('slim', 'slender', 'thin'), -0.3, 'Slim'),
                                (('curvy', 'thick'), 0.35, 'Curvy'), (('plus size', 'heavy'), 0.7, 'Plus size')):
            if _has(t, *words):
                ch['body.weight'] = w; notes.append(label); break
    if _has(t, 'athletic', 'fit', 'toned', 'muscular'):
        ch['body.muscle'] = 0.6 if _has(t, 'muscular') else 0.35; notes.append('Athletic build')
    m = re.search(r'\b(aa|dd|[a-f])\s*cups?\b', t)
    if m:
        ch['body.cup'] = CUPS[m.group(1)]; notes.append(f'{m.group(1).upper()} cup')
    # hair
    hair = next((w for w in sorted(HAIR, key=len, reverse=True) if _has(t, w + ' hair', w + ' haired')), None)
    hair = hair or next((w for w in ('dark blonde', 'dark blond', 'dirty blonde', 'ash blonde', 'platinum', 'blonde', 'blond', 'brunette', 'auburn', 'ginger') if _has(t, w)), None)
    if hair:
        ch['hair.color_melanin'], ch['hair.redness'] = HAIR[hair]
        ch['brows.melanin'] = round(min(0.9, max(0.5, ch['hair.color_melanin'] + 0.3)), 2)   # brows a shade or two darker (0.45 read washed out)
        if ch['hair.color_melanin'] < 0.4:
            ch['hair.ash'] = 0.3 if 'ash' in hair or 'dark' in hair or 'dirty' in hair else 0.2   # light hair: a strong ash tint turned honey blonde olive
        notes.append(f'{hair.capitalize()} hair')
    if _has(t, 'dark roots', 'darker roots', 'roots', 'balayage'):
        ch['hair.root_melanin'] = min(0.95, ch.get('hair.color_melanin', 0.3) + 0.3); notes.append('Darker roots')
    elif 'hair.color_melanin' in ch:
        ch['hair.root_melanin'] = None
    for words, ln, label in ((('pixie', 'very short hair'), 0.1, 'Very short hair'), (('bob', 'short hair', 'chin length'), 0.16, 'Short hair'),
                             (('shoulder length', 'medium hair', 'medium length'), 0.28, 'Shoulder-length hair'),
                             (('very long',), 0.55, 'Very long hair'), (('long hair', 'long'), 0.42, 'Long hair')):
        if _has(t, *words):
            ch['hair.length_m'] = ln; notes.append(label); break
    for words, wv, label in ((('curly', 'curls'), 0.01, 'Curly'), (('wavy', 'waves'), 0.005, 'Wavy'), (('straight',), 0.0012, 'Straight')):
        if _has(t, *words):
            ch['hair.wave'] = wv; notes.append(label + ' hair'); break
    m = re.search(r'\b(left|right|side|middle|center|centre)\s+part', t)
    if m:
        side = {'side': 'left', 'middle': 'center', 'centre': 'center'}.get(m.group(1), m.group(1))
        ch['hair.part'] = side; notes.append('Middle parting' if side == 'center' else f'Parting on her {side}')
    # eyes
    for word in sorted(EYES, key=len, reverse=True):
        if _has(t, word + ' eyes', word + ' eyed', word + ' eye'):
            ch['eyes.iris_rgb'] = EYES[word]; notes.append(f'{word.capitalize()} eyes'); break
    # skin
    for word in sorted(SKIN, key=len, reverse=True):
        if _has(t, word + ' skin', word + ' skinned', word + ' complexion'):
            ch['skin.tone_rgb'] = SKIN[word]; notes.append(f'{word.capitalize()} skin'); break
    if _has(t, 'freckles', 'freckled'):
        ch['freckles.amount'] = 0.5; notes.append('Freckles')
    elif _has(t, 'no freckles'):
        ch['freckles.amount'] = 0.0
    # outfit and shoes
    if _has(t, 'stilettos', 'heels', 'pumps', 'high heels'):
        ch['shoes.heel_cm'] = 9; notes.append('High heels')
    elif _has(t, 'flats', 'sneakers', 'barefoot', 'trainers'):
        ch['shoes.heel_cm'] = 0; notes.append('Flat shoes')
    if _has(t, 'dress'):
        ch['outfit.style'] = 'dress'; notes.append('Dress')
    elif _has(t, 'jeans', 't shirt', 'tee'):
        ch['outfit.style'] = 'tee-jeans'; notes.append('T-shirt and jeans')
    m = re.search(r'\b(' + '|'.join(COLOURS) + r')\s+(?:\w+\s+)?(dress|top|t shirt)\b', t)
    if m:
        ch['outfit.color_rgb'] = COLOURS[m.group(1)]
        notes = [n for n in notes if n not in ('Dress', 'T-shirt and jeans')] + [f'{m.group(1).capitalize()} {m.group(2)}']
    return ch, notes


def apply(spec, text):
    """Applies a description to a spec in place. Returns the notes."""
    ch, notes = parse(text, spec.get('body', {}).get('height_m', 1.68))
    for path, val in ch.items():
        keys = path.split('.')
        o = spec
        for k in keys[:-1]:
            o = o.setdefault(k, {})
        if val is None:
            o.pop(keys[-1], None)
        else:
            o[keys[-1]] = val
    spec['description'] = text.strip()
    return notes
