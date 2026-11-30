"""Models (personas). Each one is persona/<id>.yaml; runs work on one model at a time."""
import re
import yaml
from .config import ROOT, PERSONA

_current = None
ID_RE = re.compile(r"^[a-z][a-z0-9_-]{1,30}$")


def use(pid):
    """Switch every later call to this model."""
    global _current
    if not ID_RE.match(pid or ""):
        raise SystemExit(f"Bad model id {pid!r}: use lowercase letters, numbers, - or _.")
    if not (ROOT / "persona" / f"{pid}.yaml").exists():
        raise SystemExit(f"No persona/{pid}.yaml. Run the New model workflow first.")
    _current = pid


def current():
    return _current or PERSONA


def all_ids():
    """Every model that has a persona file."""
    return sorted(p.stem for p in (ROOT / "persona").glob("*.yaml") if ID_RE.match(p.stem))


def load(pid=None):
    return yaml.safe_load((ROOT / "persona" / f"{pid or current()}.yaml").read_text())


def identity(p):
    lk = p["look"]
    return (f"a {p['age']}-year-old woman with {lk['face']}, {lk['hair']}, {lk['eyes']}, "
            f"{lk['skin']}, {lk['build']}, {lk['marks']}")


def image_prompt(p, scene, aspect="4:5"):
    """Nano Banana style prompt: the character board is attached as reference image 1."""
    return (f"Create a realistic photo of the woman in reference image 1 (same face, hair and features: "
            f"{identity(p)}). Scene: {scene}. Style: {p['look']['style']}. Aspect ratio {aspect}. "
            "In public places (streets, cafes, markets, beaches, transit) include a few strangers in the background, "
            "small and softly out of focus, never looking at the camera, so the scene feels real; she stays the only subject. "
            f"Avoid: {p['negative']}.")


def board_dir(pid=None):
    pid = pid or current()
    rel = load(pid).get("board_dir") or f"persona/{pid}/board"
    d = ROOT / rel
    d.mkdir(parents=True, exist_ok=True)
    return d
