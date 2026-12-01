"""A model's rebuild kit: everything it took to make her, in one place.

Every creation step (new profile, face options, touch-ups, board, portfolio) appends a line to
persona/<id>/creation-log.jsonl with the exact prompts, settings and AI models used.
`python -m pipeline.run archive` (also run at the end of every portfolio run) packs it all into
persona/<id>/portfolio/<id>-portfolio.zip, which unzips as:

  <Name>/
    README.md            what's here and how to rebuild her
    Profile/             <id>.yaml (her locked look, voice, bio), background.md (life story)
    Creation/            CREATION.md (the story of how she was made), creation-log.jsonl, prompts.md, settings.md
    Face options/        every face that was generated, including touch-ups
    Character board/     board.jpg and face.jpg (the approved face every image is built from)
    Pictures/            the portfolio photos
    Portfolio/           contact-sheet.jpg and portfolio.json (scores and the prompt for each photo)
    Content/             her content calendars, if any
"""
import datetime as dt, json, zipfile
from pathlib import Path
from . import persona
from .config import ROOT, CLAUDE_MODEL, IMAGE_MODEL, CHECK_MODEL, VIDEO_MODEL


def model_dir(pid=None):
    d = ROOT / "persona" / (pid or persona.current())
    d.mkdir(parents=True, exist_ok=True)
    return d


def record(step, pid=None, **data):
    """Append one creation step to the model's log. Never breaks a run."""
    try:
        line = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "step": step,
                "models": {"text": CLAUDE_MODEL, "image": IMAGE_MODEL, "check": CHECK_MODEL}, **data}
        with open(model_dir(pid) / "creation-log.jsonl", "a") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    except Exception as e:  # pragma: no cover
        print(f"Creation log skipped: {e}")


def _log(pid):
    f = model_dir(pid) / "creation-log.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []


def prompts_md(pid):
    """Every prompt that shapes her, so a rebuild uses exactly the same words."""
    from . import board, portfolio
    p = persona.load(pid)
    out = [f"# {p['name']}: prompts\n", "Generated from the pipeline code at archive time. Reference images are attached "
           "before each prompt: face.jpg first, then board.jpg.\n", "## Face options (character board step)\n",
           "```\n" + board.base_prompt(p) + "\n```\n", "## Character board angles\n"]
    out += [f"**{label}**\n```\n{text}\n```\n" for label, text in board.ANGLES]
    out += ["## Portfolio photos\n"]
    out += [f"**{s[2]}** (`{s[0]}`, {s[3]})\n```\n{portfolio.shot_prompt(p, s, 2)}\n```\n" for s in portfolio.SHOTS]
    out += ["## Background story (system prompt)\n", "```\n" + portfolio.BACKGROUND_SYSTEM + "\n```\n"]
    return "\n".join(out)


def settings_md():
    return ("# AI models and settings used\n\n"
            f"- Text (profile, background, captions): `{CLAUDE_MODEL}`\n- Images: `{IMAGE_MODEL}`\n"
            f"- Face check: `{CHECK_MODEL}`\n- Video: `{VIDEO_MODEL}`\n\n"
            "Portfolio photos are made at 2K and must score 8/10 or higher on the face check; up to 3 tries each.\n"
            "Each line of creation-log.jsonl also names the models used at that step.\n")


def readme(p, pid):
    return f"""# {p['name']}: rebuild kit

Everything it took to create {p['name']}, so she can be rebuilt exactly the same if anything is lost.
All images are AI-generated; she is a fictional adult character. Keep the AI label on anything posted.

| Folder | What's in it |
|---|---|
| Profile | `{pid}.yaml`: her locked look, voice, bio, hashtags, schedule. `background.md`: her life story. `plan.json`: her growth and money plan |
| Creation | `CREATION.md`: how she was made, step by step. `COSTS.md` + `costs.jsonl`: what every step cost. `creation-log.jsonl`: every step with exact prompts and settings. `prompts.md`: every prompt. `settings.md`: AI models used |
| Face options | Every face generated while choosing hers, including touch-ups |
| Character board | `face.jpg`: the approved face every image starts from. `board.jpg`: the 6-view board |
| Pictures | Her portfolio photos (every angle, expressions, light, outfits). Reference set for video tools |
| Pictures/No background | The same photos as transparent PNG cutouts, for 3D model tools (copied by the laptop sync, not in this zip: too big; also in `persona/{pid}/portfolio/no-background/`) |
| Portfolio | `contact-sheet.jpg` overview, `portfolio.json` score and prompt for each photo |
| Content | Her content calendars |

## Rebuild her
1. Put `Profile/{pid}.yaml` back at `persona/{pid}.yaml` in the influencer-pipeline repo.
2. Put `Character board/face.jpg` and `board.jpg` in her board folder (`{p.get('board_dir') or 'persona/' + pid + '/board'}`).
   Never regenerate her face: the board is what keeps her the same person.
3. Put `Profile/background.md`, `Pictures/` and `Portfolio/` files in `persona/{pid}/portfolio/` (photos go in `pictures/`).
4. Add her in the Model Hub (Models). To remake any photo, use her Portfolio page; the prompts are in `Creation/prompts.md`.
"""


def plan(pid=None):
    """What goes in her kit: single files, whole folders, and the generated docs (kit path -> text)."""
    pid = pid or persona.current()
    p = persona.load(pid)
    from . import portfolio, costs
    md, bd, pf = model_dir(pid), persona.board_dir(pid), portfolio.out_dir(pid)
    files = [(ROOT / "persona" / f"{pid}.yaml", f"Profile/{pid}.yaml"), (pf / "background.md", "Profile/background.md"),
             (md / "plan.json", "Profile/plan.json"),
             (md / "CREATION.md", "Creation/CREATION.md"), (md / "creation-log.jsonl", "Creation/creation-log.jsonl"),
             (md / "costs.jsonl", "Creation/costs.jsonl"),
             (bd / "board.jpg", "Character board/board.jpg"), (bd / "face.jpg", "Character board/face.jpg"),
             (bd / "mark-map.jpg", "Character board/mark-map.jpg"),
             (pf / "contact-sheet.jpg", "Portfolio/contact-sheet.jpg"), (pf / "portfolio.json", "Portfolio/portfolio.json")]
    if pid == "mara":  # her first calendar predates per-model folders
        files += [(ROOT / "content" / n, f"Content/{n}") for n in ("calendar.md", "calendar.json")]
    # (folder, kit folder, file pattern, in the zip?) No-background PNGs are too big for the zip; the laptop sync copies them.
    folders = [(bd / "candidates", "Face options", "*.jpg", True), (pf / "pictures", "Pictures", "*.jpg", True),
               (md / "content", "Content", "*", True), (pf / "no-background", "Pictures/No background", "*.png", False)]
    docs = {"README.md": readme(p, pid), "Creation/COSTS.md": costs.report(pid),
            "Creation/prompts.md": prompts_md(pid), "Creation/settings.md": settings_md()}
    return p["name"].split()[0], files, folders, docs


def write_kit(pid=None):
    """persona/<id>/portfolio/kit/: the generated docs plus sync.json, the map the laptop sync follows to copy
    her kit file by file (only new or changed files download, instead of the whole zip)."""
    pid = pid or persona.current()
    from . import portfolio
    name, files, folders, docs = plan(pid)
    kit = portfolio.out_dir(pid) / "kit"
    kit.mkdir(parents=True, exist_ok=True)
    rel = lambda f: f.relative_to(ROOT).as_posix() if f.is_relative_to(ROOT) else f.as_posix()
    for arc, text in docs.items():
        (kit / Path(arc).name).write_text(text)
    manifest = {"name": name,
                "files": [[rel(s), a] for s, a in files] + [[rel(kit / Path(a).name), a] for a in docs],
                "folders": [[rel(d), a, pat] for d, a, pat, _ in folders]}
    (kit / "sync.json").write_text(json.dumps(manifest, indent=1) + "\n")
    return kit


def build(pid=None):
    pid = pid or persona.current()
    from . import portfolio
    name, files, folders, docs = plan(pid)
    write_kit(pid)
    z = portfolio.out_dir(pid) / f"{pid}-portfolio.zip"
    for d, arc, pat, zipped in folders:
        if zipped:
            files += [(f, f"{arc}/{f.name}") for f in sorted(d.glob(pat)) if f.is_file()]
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for arc, text in docs.items():
            zf.writestr(f"{name}/{arc}", text)
        for src, arc in files:
            if src.exists():
                zf.write(src, f"{name}/{arc}")
    return z
