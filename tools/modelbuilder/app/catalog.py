"""The look sliders shown in the app, built from the free MakeHuman shape list.

A slider runs from -1 to +1. Negative applies the "less" shape, positive the
"more" shape. Sliders with a left and a right version move both sides together,
so the face stays symmetric.
"""
import json, os

# (section, category, friendly label, group) - the ones most people need
CURATED = [
    ('head', 'head-oval', 'Oval face', 'Face shape'),
    ('head', 'head-round', 'Round face', 'Face shape'),
    ('head', 'head-diamond', 'Diamond face', 'Face shape'),
    ('head', 'head-square', 'Square face', 'Face shape'),
    ('head', 'head-invertedtriangular', 'Heart face', 'Face shape'),
    ('head', 'head-scale-horiz-decr-incr', 'Face width', 'Face shape'),
    ('head', 'head-scale-vert-decr-incr', 'Face length', 'Face shape'),
    ('head', 'head-age-decr-incr', 'Younger / older face', 'Face shape'),
    ('forehead', 'forehead-scale-vert-decr-incr', 'Forehead height', 'Face shape'),
    ('eyes', 'eye-scale-decr-incr', 'Eye size', 'Eyes and brows'),
    ('eyes', 'eye-trans-in-out', 'Eyes closer / wider apart', 'Eyes and brows'),
    ('eyes', 'eye-corner1-down-up', 'Inner corner tilt', 'Eyes and brows'),
    ('eyes', 'eye-corner2-down-up', 'Outer corner tilt (cat eye)', 'Eyes and brows'),
    ('eyes', 'eye-eyefold-down-up', 'Eyelid fold', 'Eyes and brows'),
    ('eyes', 'eye-height2-decr-incr', 'Eye opening', 'Eyes and brows'),
    ('eyes', 'eye-bag-decr-incr', 'Under-eye bags', 'Eyes and brows'),
    ('eyebrows', 'eyebrows-angle-down-up', 'Brow arch', 'Eyes and brows'),
    ('eyebrows', 'eyebrows-trans-down-up', 'Brow height', 'Eyes and brows'),
    ('nose', 'nose-scale-horiz-decr-incr', 'Nose width', 'Nose'),
    ('nose', 'nose-scale-vert-decr-incr', 'Nose length', 'Nose'),
    ('nose', 'nose-scale-depth-decr-incr', 'Nose projection', 'Nose'),
    ('nose', 'nose-hump-decr-incr', 'Bridge bump', 'Nose'),
    ('nose', 'nose-point-width-decr-incr', 'Tip width', 'Nose'),
    ('nose', 'nose-point-down-up', 'Tip up / down', 'Nose'),
    ('nose', 'nose-nostrils-width-decr-incr', 'Nostril width', 'Nose'),
    ('nose', 'nose-greek-decr-incr', 'Straight (Greek) profile', 'Nose'),
    ('mouth', 'mouth-scale-horiz-decr-incr', 'Mouth width', 'Mouth and lips'),
    ('mouth', 'mouth-upperlip-volume-decr-incr', 'Upper lip fullness', 'Mouth and lips'),
    ('mouth', 'mouth-lowerlip-volume-decr-incr', 'Lower lip fullness', 'Mouth and lips'),
    ('mouth', 'mouth-cupidsbow-decr-incr', "Cupid's bow", 'Mouth and lips'),
    ('mouth', 'mouth-angles-down-up', 'Mouth corners', 'Mouth and lips'),
    ('mouth', 'mouth-dimples-in-out', 'Dimples', 'Mouth and lips'),
    ('cheek', 'cheek-bones-decr-incr', 'Cheekbones', 'Cheeks, jaw and chin'),
    ('cheek', 'cheek-volume-decr-incr', 'Cheek fullness', 'Cheeks, jaw and chin'),
    ('cheek', 'cheek-inner-decr-incr', 'Hollow cheeks', 'Cheeks, jaw and chin'),
    ('chin', 'chin-width-decr-incr', 'Chin width', 'Cheeks, jaw and chin'),
    ('chin', 'chin-prominent-decr-incr', 'Chin forward', 'Cheeks, jaw and chin'),
    ('chin', 'chin-height-decr-incr', 'Chin height', 'Cheeks, jaw and chin'),
    ('chin', 'chin-bones-decr-incr', 'Jawline', 'Cheeks, jaw and chin'),
    ('chin', 'chin-cleft-decr-incr', 'Chin dimple', 'Cheeks, jaw and chin'),
    ('nose', 'nose-volume-decr-incr', 'Nose size', 'Nose'),
    ('mouth', 'mouth-upperlip-height-decr-incr', 'Upper lip height', 'Mouth and lips'),
    ('mouth', 'mouth-lowerlip-height-decr-incr', 'Lower lip height', 'Mouth and lips'),
    ('mouth', 'mouth-upperlip-width-decr-incr', 'Lip width', 'Mouth and lips'),
    ('mouth', 'mouth-philtrum-volume-decr-incr', 'Groove above the lip', 'Mouth and lips'),
    ('mouth', 'mouth-trans-down-up', 'Mouth position (down / up)', 'Mouth and lips'),
    ('cheek', 'cheek-trans-down-up', 'Cheekbone height', 'Cheeks, jaw and chin'),
    ('chin', 'chin-jaw-drop-decr-incr', 'Jaw angle', 'Cheeks, jaw and chin'),
    ('chin', 'chin-triangle', 'V-shaped chin', 'Cheeks, jaw and chin'),
    ('eyes', 'eye-trans-down-up', 'Eye position (down / up)', 'Eyes and brows'),
    ('eyes', 'eye-height1-decr-incr', 'Upper eyelid', 'Eyes and brows'),
    ('neck', 'neck-scale-horiz-decr-incr', 'Neck width', 'Shoulders and neck'),
    ('neck', 'measure-neck-height-decr-incr', 'Neck length', 'Shoulders and neck'),
    ('torso', 'measure-shoulder-dist-decr-incr', 'Shoulder width', 'Shoulders and neck'),
    ('torso', 'torso-vshape-decr-incr', 'V-shaped back', 'Shoulders and neck'),
    ('arms', 'upperarm-fat-decr-incr', 'Upper arms', 'Shoulders and neck'),
    ('torso', 'measure-bust-circ-decr-incr', 'Bust size', 'Bust'),
    ('breast', 'breast-volume-vert-down-up', 'Bust lift', 'Bust'),
    ('breast', 'breast-dist-decr-incr', 'Bust spacing', 'Bust'),
    ('breast', 'breast-point-decr-incr', 'Bust shape (rounder / pointier)', 'Bust'),
    ('torso', 'measure-underbust-circ-decr-incr', 'Ribcage', 'Bust'),
    ('torso', 'measure-waist-circ-decr-incr', 'Waist', 'Waist and hips'),
    ('torso', 'measure-hips-circ-decr-incr', 'Hips', 'Waist and hips'),
    ('hip', 'hip-scale-horiz-decr-incr', 'Hip width', 'Waist and hips'),
    ('hip', 'hip-waist-down-up', 'Waist height', 'Waist and hips'),
    ('buttocks', 'buttocks-volume-decr-incr', 'Glutes', 'Waist and hips'),
    ('stomach', 'stomach-tone-decr-incr', 'Toned stomach', 'Waist and hips'),
    ('torso', 'torso-scale-vert-decr-incr', 'Torso length', 'Waist and hips'),
    ('legs', 'measure-thigh-circ-decr-incr', 'Thighs', 'Legs'),
    ('legs', 'upperleg-fat-decr-incr', 'Inner thighs', 'Legs'),
    ('legs', 'measure-calf-circ-decr-incr', 'Calves', 'Legs'),
    ('legs', 'measure-upperleg-height-decr-incr', 'Upper leg length', 'Legs'),
    ('legs', 'measure-lowerleg-height-decr-incr', 'Lower leg length', 'Legs'),
]


BODY_GROUPS = ['Shoulders and neck', 'Bust', 'Waist and hips', 'Legs']

# a natural, feminine starting face (every new model starts here, then gets her own sliders)
STARTING_FACE = {
    'head/head-oval': 0.5, 'head/head-scale-horiz-decr-incr': -0.4, 'head/head-age-decr-incr': 0.25,
    'nose/nose-scale-horiz-decr-incr': -0.35, 'nose/nose-scale-vert-decr-incr': -0.15, 'nose/nose-point-width-decr-incr': -0.4,
    'nose/nose-volume-decr-incr': -0.3, 'nose/nose-nostrils-width-decr-incr': -0.3, 'nose/nose-point-down-up': 0.2,
    'mouth/mouth-upperlip-volume-decr-incr': -0.15, 'mouth/mouth-lowerlip-volume-decr-incr': -0.25,
    'mouth/mouth-cupidsbow-decr-incr': 0.5, 'mouth/mouth-scale-horiz-decr-incr': -0.2,
    'chin/chin-width-decr-incr': -0.3, 'chin/chin-bones-decr-incr': -0.6, 'chin/chin-height-decr-incr': -0.1, 'chin/chin-triangle': 0.1,
    'cheek/cheek-bones-decr-incr': 0.3, 'cheek/cheek-volume-decr-incr': -0.5,
    # adult proportions: longer face, lower forehead, longer chin (the younger settings read as a doll)
    'head/head-scale-vert-decr-incr': 0.2, 'forehead/forehead-scale-vert-decr-incr': 0.0,
    'eyebrows/eyebrows-trans-down-up': 0.35, 'eyebrows/eyebrows-angle-down-up': 0.3,
    'neck/neck-scale-horiz-decr-incr': -0.4, 'neck/measure-neck-circ-decr-incr': -0.5, 'neck/neck-scale-vert-decr-incr': 0.2, 'eyes/eye-scale-decr-incr': 0.0, 'eyes/eye-height2-decr-incr': -0.15, 'eyes/eye-height1-decr-incr': -0.4,
    'eyes/eye-corner2-down-up': 0.2, 'eyes/eye-bag-decr-incr': -0.5,
    # 1.4.0: slimmer, more sculpted face (the old start read wide and flat)
    'head/head-fat-decr-incr': -0.25, 'head/head-invertedtriangular': 0.35, 'forehead/forehead-temple-decr-incr': -0.25,
    'nose/nose-scale-depth-decr-incr': 0.0, 'nose/nose-width1-decr-incr': -0.3, 'nose/nose-width2-decr-incr': -0.2,
    # 1.6.0: narrow, soft shoulders (the base reads broad, square and padded)
    'torso/measure-shoulder-dist-decr-incr': -0.85, 'arms/upperarm-shoulder-muscle-decr-incr': -0.6,
    'torso/torso-vshape-decr-incr': -0.3, 'arms/upperarm-fat-decr-incr': -0.3, 'torso/torso-muscle-dorsi-decr-incr': -0.4,
    # 1.6.0 head shape, golden-ratio face: hairline-to-chin length is 1.6x the cheek width (it was 1.4x and read
    # too wide), pupils about half the face width apart, mouth about 1.6x the nose width; shorter back of the skull
    'head/head-scale-horiz-decr-incr': -1.0, 'head/head-scale-vert-decr-incr': 0.5, 'head/head-fat-decr-incr': -0.5,
    'head/head-invertedtriangular': 0.2, 'head/head-oval': 0.9, 'cheek/cheek-volume-decr-incr': -0.8,
    'cheek/cheek-bones-decr-incr': 0.0, 'eyes/eye-trans-in-out': 0.8, 'nose/nose-scale-horiz-decr-incr': -0.1,
    'chin/chin-width-decr-incr': -0.15, 'head/head-back-scale-depth-decr-incr': -0.2,
    'ears/ear-wing-decr-incr': -0.7, 'ears/ear-flap-decr-incr': -0.4, 'ears/ear-scale-decr-incr': -0.2,   # smaller ears that lie flat
}


def load(target_json):
    data = json.load(open(target_json, encoding='utf-8'))
    cats = {}
    for section, v in data.items():
        for c in v['categories']:
            cats[(section, c['name'])] = c
    sliders, seen = [], set()

    def entry(section, cat, label, group):
        c = cats[(section, cat)]
        o = c.get('opposites')
        if o:
            neg = [o[k] for k in ('negative-left', 'negative-right', 'negative-unsided') if o.get(k)]
            pos = [o[k] for k in ('positive-left', 'positive-right', 'positive-unsided') if o.get(k)]
        else:  # one-sided: 0..1
            neg, pos = [], list(c['targets'])
        return {'id': f'{section}/{cat}', 'label': label, 'group': group,
                'neg': [f'{section}/{t}' for t in neg], 'pos': [f'{section}/{t}' for t in pos],
                'min': -1 if neg else 0}

    for section, cat, label, group in CURATED:
        if (section, cat) in cats:
            sliders.append(entry(section, cat, label, group)); seen.add((section, cat))
    skip = {'genitals', 'measure'}
    for (section, cat) in sorted(cats):
        if (section, cat) in seen or section in skip or 'nipple' in cat or 'bulge' in cat:
            continue
        nice = cat.replace('measure-', '').replace('-decr-incr', '').replace('-down-up', ' (down / up)') \
                  .replace('-in-out', ' (in / out)').replace('-backward-forward', ' (back / forward)').replace('-', ' ')
        sliders.append(entry(section, cat, nice[:1].upper() + nice[1:], 'More: ' + section))
    return sliders


def to_targets(sliders, values):
    """Slider values {id: -1..1} -> {target path: weight} for the Blender build."""
    by_id = {s['id']: s for s in sliders}
    out = {}
    for sid, v in values.items():
        s = by_id.get(sid)
        if not s or not v:
            continue
        for t in (s['pos'] if v > 0 else s['neg']):
            out[t] = round(abs(float(v)), 3)
    return out
