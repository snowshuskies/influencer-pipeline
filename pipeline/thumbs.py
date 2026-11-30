"""Small preview images for the Model Hub's Photos page.

Writes docs/thumbs/<repo path>.jpg (about 400 px, ~30 KB) for every model photo,
so the phone loads previews fast and only downloads full photos you save.
Run: python -m pipeline.thumbs   (the Thumbnails workflow runs it for you)
"""
import pathlib
import sys

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "thumbs"
SIZE = 400
# Folders the hub shows: board, portfolio pictures, no-background cutouts.
PATTERNS = [
    "persona/board/*.jpg",
    "persona/*/board/*.jpg",
    "persona/*/portfolio/pictures/*.jpg",
    "persona/*/portfolio/no-background/*.png",
]


def wanted():
    seen = set()
    for pat in PATTERNS:
        for p in sorted(ROOT.glob(pat)):
            if p not in seen:
                seen.add(p)
                yield p


def make(src: pathlib.Path) -> bool:
    rel = src.relative_to(ROOT).as_posix()
    dst = OUT / (rel + ".jpg")
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im.thumbnail((SIZE, SIZE * 2))
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (246, 245, 242))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        im.convert("RGB").save(dst, "JPEG", quality=72, optimize=True, progressive=True)
    return True


def main() -> int:
    made = sum(make(p) for p in wanted())
    # Drop previews whose photo is gone.
    removed = 0
    if OUT.exists():
        for t in OUT.rglob("*.jpg"):
            src = ROOT / t.relative_to(OUT).as_posix()[:-4]
            if not src.exists():
                t.unlink()
                removed += 1
    print(f"thumbnails: {made} made, {removed} removed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
