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
    ('neck', 'neck-scale-horiz-decr-incr', 'Neck width', 'Body'),
    ('neck', 'measure-neck-height-decr-incr', 'Neck length', 'Body'),
    ('torso', 'measure-shoulder-dist-decr-incr', 'Shoulder width', 'Body'),
    ('torso', 'measure-bust-circ-decr-incr', 'Bust', 'Body'),
    ('torso', 'measure-waist-circ-decr-incr', 'Waist', 'Body'),
    ('torso', 'measure-hips-circ-decr-incr', 'Hips', 'Body'),
    ('breast', 'breast-volume-vert-down-up', 'Bust lift', 'Body'),
    ('buttocks', 'buttocks-volume-decr-incr', 'Glutes', 'Body'),
    ('stomach', 'stomach-tone-decr-incr', 'Toned stomach', 'Body'),
    ('legs', 'upperleg-fat-decr-incr', 'Thighs', 'Body'),
    ('arms', 'upperarm-fat-decr-incr', 'Upper arms', 'Body'),
]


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
