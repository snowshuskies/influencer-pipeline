import yaml
from .config import ROOT, PERSONA


def load(pid=None):
    return yaml.safe_load((ROOT / "persona" / f"{pid or PERSONA}.yaml").read_text())


def identity(p):
    lk = p["look"]
    return (f"a {p['age']}-year-old woman with {lk['face']}, {lk['hair']}, {lk['eyes']}, "
            f"{lk['skin']}, {lk['build']}, {lk['marks']}")


def image_prompt(p, scene, aspect="4:5"):
    """Nano Banana style prompt: the character board is attached as reference image 1."""
    return (f"Create a realistic photo of the woman in reference image 1 (same face, hair and features: "
            f"{identity(p)}). Scene: {scene}. Style: {p['look']['style']}. Aspect ratio {aspect}. "
            f"Avoid: {p['negative']}.")


def board_dir():
    d = ROOT / "persona" / "board"
    d.mkdir(parents=True, exist_ok=True)
    return d
