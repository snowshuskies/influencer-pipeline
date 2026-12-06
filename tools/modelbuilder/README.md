# Instahoor Model Builder (Windows app)

Builds a model entirely from code in Blender, on the laptop, and renders her 42-photo portfolio.
Optional "photo finish" turns the renders into real-looking photos with Google's image model (paid, capped).

**Getting it:** nothing to do. The laptop helper (`tools/windows/instahoor-sync.ps1`) installs the newest
release by itself (hidden, no admin) and updates it while the app is closed. The app also offers updates.
A desktop icon "Instahoor Model Builder" appears.

**Where things go:** `C:\Instahoor\Portfolios\<Name>\3D model\`
`model_spec.json` (her whole identity), `history\` (undo), `preview\`, `renders\` (42 shots),
`finished\` (photo finish), `marks.json`, `facemap.jpg`, `<id>.blend`, `costs.jsonl`, `build.log`.

**Code:**
- `app/` window (pywebview + `ui/`), `engine.py` (models, Blender runs, photo finish, updates), `catalog.py` (sliders), `secrets_store.py` (Google key, Windows DPAPI).
- `blender/build_model.py` + `blender/steps/` runs inside Blender: s1 body, s2 skin and marks, s3 eyes, s4 hair, s5 outfit, s6 lights and the 42 camera angles.
- `blender/assets/` MakeHuman base mesh and shape targets (CC0).
- `packaging/` icon and Inno Setup script; `.github/workflows/modelbuilder.yml` builds, tests and publishes.
- `dev/` test harness: runs the real engine behind a local web page (`python dev/serve.py`, `dev/shim.js`).

**Releasing a new version:** raise `app/VERSION`, describe it in `CHANGES.md`, merge to main.
