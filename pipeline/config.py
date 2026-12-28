"""Settings come from environment variables (GitHub Actions secrets, or a local .env file)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def get(name, default=None, required=False):
    val = os.environ.get(name, default)
    if required and not val:
        raise SystemExit(f"Missing setting {name}. Add it to .env or to the GitHub repo secrets.")
    return val


PERSONA = get("PERSONA", "mara")
# Model names are settings so they can be swapped without code changes.
CLAUDE_MODEL = get("CLAUDE_MODEL", "claude-sonnet-5-5")
IMAGE_MODEL = get("IMAGE_MODEL", "gemini-nano-banana-2.1")  # tested against 3.1 Flash Image on 2026-11-30: same face, sharper skin
# Batch mode: Google makes batched images at half price; results come back within minutes to hours.
IMAGE_BATCH = get("IMAGE_BATCH", "1") not in ("0", "false", "no", "")
BATCH_WAIT_MIN = int(get("BATCH_WAIT_MIN", "90"))  # give up (and cancel, nothing charged) after this long
CHECK_MODEL = get("CHECK_MODEL", "gemini-3.1-flash")
# Paid video reels are OFF until a working video model is set. Google shut down the Veo 3.1 preview models
# in the Gemini API on 2026-10-22 (veo-3.1-fast-generate-001 is a Vertex AI name and 404s here). The
# replacement, gemini-omni-1.1-flash, uses a different API (v1beta/interactions) that isn't built yet.
# While this is empty, the planner makes only free laptop photo reels and no veo reel is generated.
VIDEO_MODEL = get("VIDEO_MODEL", "")
GRAPH_VERSION = get("GRAPH_VERSION", "v24.0")
MAX_ATTEMPTS = int(get("MAX_ATTEMPTS", "3"))
