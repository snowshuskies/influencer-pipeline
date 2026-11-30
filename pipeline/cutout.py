"""Photos with no background: transparent PNG cutouts of every portfolio photo, for 3D model and video tools.

Free: BiRefNet (portrait model, via rembg) runs on the CPU; nothing is sent to an AI service.
The originals are not touched. Output: persona/<id>/portfolio/no-background/<shot>.png, cropped to her outline.
The laptop sync copies them to C:\\Instahoor\\Portfolios\\<Name>\\Pictures\\No background.

  python -m pipeline.run [--persona ID] cutouts [--only front,back] [--redo]
"""
import os, subprocess, sys
from pathlib import Path

MODEL = "birefnet-portrait"  # best hair edges of the free models we tried (Nov 2026)


def one(src, dst):
    """Cut out one photo. Runs in its own process: the model needs several GB and frees it on exit."""
    from rembg import new_session, remove
    from PIL import Image
    im = remove(Image.open(src).convert("RGB"), session=new_session(MODEL))
    box = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if box:  # crop to her outline with a small margin
        m = 24
        box = (max(0, box[0] - m), max(0, box[1] - m), min(im.width, box[2] + m), min(im.height, box[3] + m))
        im = im.crop(box)
    im.save(dst, "PNG", optimize=True)


def build(pid=None, only=None, redo=False):
    from . import portfolio, archive
    d = portfolio.out_dir(pid)
    out = d / "no-background"
    out.mkdir(exist_ok=True)
    made, failed = [], {}
    order = {"angles": 0, "body": 1, "details": 2, "expressions": 3, "life": 4}  # multi-angle shots first
    for sid, group, *_ in sorted(portfolio.SHOTS, key=lambda s: order.get(s[1], 9)):
        src, dst = d / "pictures" / f"{sid}.jpg", out / f"{sid}.png"
        if not src.exists() or (only and sid not in only) or (dst.exists() and not redo):
            continue
        r = subprocess.run([sys.executable, "-m", "pipeline.cutout", str(src), str(dst)], capture_output=True, text=True,
                           cwd=portfolio.ROOT)
        if r.returncode == 0 and dst.exists():
            made.append(sid)
        else:
            failed[sid] = (r.stderr or "failed").strip().splitlines()[-1][:200]
    archive.record("no-background cutouts", pid, model=MODEL, made=made, failed=failed)
    return {"made": len(made), "failed": failed, "folder": os.path.relpath(out, portfolio.ROOT)}


if __name__ == "__main__":
    one(Path(sys.argv[1]), Path(sys.argv[2]))
