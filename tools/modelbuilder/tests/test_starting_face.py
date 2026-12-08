import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'app'))


def test_no_slider_hidden_in_a_comment():
    """A comment written before the next entries on the same line silently drops those sliders (it happened twice)."""
    src = open(os.path.join(HERE, '..', 'app', 'catalog.py'), encoding='utf-8').read()
    block = src[src.index('STARTING_FACE = {'):]
    block = block[:block.index('\n}')]
    for line in block.splitlines():
        if '#' in line:
            assert not re.search(r"'[a-z]+/[a-z0-9-]+':", line.split('#', 1)[1]), line


def test_starting_face_ids_exist():
    import catalog
    ids = {s['id'] for s in catalog.load(os.path.join(HERE, '..', 'blender', 'assets', 'target.json'))}
    missing = [k for k in catalog.STARTING_FACE if k not in ids]
    assert not missing, missing
