INSTAHOOR REEL MAKER  (free photo reels made on this laptop)
=============================================================

What it does
  Turns a model's photos into a 9:16 Instagram/TikTok reel: a slow 3D camera move over each photo
  (the background glides behind her), crossfades, a hook line at the start, and music from
  C:\Instahoor\Music picked to match the reel's mood (cozy, golden, upbeat or night: song file names
  with words like lofi, bossa, golden, indie, pop, vlog or deep-house tell it which mood a song fits).
  Each post's reel is made in 3 versions; you pick the best in the Model Hub (Review tab), or tap
  "New reel versions" for 3 more. Photo reels are prepared a week ahead, so there's always a buffer. 1080x1920, 30 fps. Costs $0 (a Veo video clip costs about $1.20).
  Faces are held perfectly still in shape: the tool finds every face and keeps it rigid, so it can
  never stretch or warp. Frame 1 is exactly the photo.

ONE-TIME SETUP (about 15 minutes, mostly downloading)
  1. Open C:\Instahoor\Tools\ReelMaker and double-click "Setup Reel Maker.bat".
     - If Windows shows "Windows protected your PC": click "More info", then "Run anyway".
     - It installs Blender (free). If Windows asks "Do you want to allow this app to make changes?", click Yes.
     - If it can't install Blender itself, a web page opens: click Download, run the installer with the
       normal options, then double-click "Setup Reel Maker.bat" again.
     - Wait for "All set." in green, then press Enter.
  2. Double-click "Sign in for reels.bat". Type the email and password you use for the Model Hub.
     (Only a renewable sign-in key is saved on this laptop, never your password.)
  3. Put a few free songs (mp3) in C:\Instahoor\Music. Safe sources: YouTube Studio > Audio Library,
     or Pixabay Music. Don't use chart songs: a copyright strike can hurt the account.
     A model-only song folder also works: C:\Instahoor\Portfolios\<Model>\Music

EVERY DAY: nothing to do
  At 9 AM and 9 PM (and when the laptop wakes up) the laptop helper makes every photo reel her posts are
  waiting for, uploads it and attaches it to the post. It also updates this Reel Maker by itself.
  If something needs you (like signing in again), a Windows notice pops up and the hub's Today page says so. You then approve the post in the Model Hub as usual.
  A copy of each reel is kept in C:\Instahoor\Portfolios\<Model>\Reels.
  Want it now? Double-click "Make reels.bat".
  Just checking speed and quality? Double-click "Test reel.bat" (3 of Mara's photos, nothing uploaded).

READY-MADE REELS (also with no internet)
  Every run also makes a few reels from her portfolio photos that are already on this laptop
  (C:\Instahoor\Portfolios\<Model>\Pictures, her outdoor and lifestyle shots, not the grey studio ones),
  until 8 per model are waiting. This works offline: the laptop helper runs at 9 AM and 9 PM even with no
  internet, and "Make reels.bat" does it any time. They are kept in C:\Instahoor\Portfolios\<Model>\Reels\Stock.
  When the internet is back, they go up to the Model Hub by themselves: Review > Ready-made. There you
  put the best one on one of her planned reel posts (that post then needs no new AI images, so it costs $0),
  or download it, or hide it (the laptop then makes a new one).
  Change how many: "stock_reels" in settings.json (0 = off); "stock_per_run" (default 3) per run.

MAKE A REEL FROM ANY PHOTOS
  Select 1 to 8 photos in File Explorer and drag them onto "Make reels.bat". Type the opening text
  (or press Enter), and the model name (or Enter for mara). The reel appears in C:\Instahoor\Reels\Done.
  Or make a folder in C:\Instahoor\Reels\Inbox with the photos (plus optional title.txt, model.txt and an mp3):
  the next run turns it into a reel.

SETTINGS (optional): settings.json in this folder, for example
  { "seconds_per_photo": 3.2, "depth_strength": 0.18, "motion": 1.0, "handles": {"mara": "@mara.vance42"} }
  depth_strength 0 = flat Ken Burns zoom; motion 0.5 = calmer camera.

IF SOMETHING GOES WRONG
  Read reelmaker.log in this folder (last lines). "Not signed in" or "Sign-in expired": run
  "Sign in for reels.bat" again. "Pipeline not reachable": no internet; it tries again next run.
  Running "Setup Reel Maker.bat" again is always safe and also updates the Reel Maker.
