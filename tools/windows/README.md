# Windows tools (the laptop helper)

All go in `C:\Instahoor\Tools\`. Free, no AI.

- `instahoor-sync.ps1`: the laptop helper. At 9 AM and 9 PM (set in `install-sync.ps1`), hidden, it:
  1. copies every model's rebuild kit into `C:\Instahoor\Portfolios\<Name>\`. Light on data: a 40-byte check first
     (stops there when nothing changed), then only files that are missing or different download, one by one,
     following `persona/<id>/portfolio/kit/sync.json`. It never downloads the kit zip. A cut-off run picks up where it
     stopped. On a metered connection (phone hotspot) the scheduled run leaves photos for Wi-Fi; `Sync now.bat` asks first.
  2. keeps the laptop tools up to date from GitHub (`tools/windows` here, `tools/reelmaker` into `ReelMaker\`).
  3. re-registers its own schedule when `install-sync.ps1` has a higher `$TasksVersion`.
  4. runs the Reel Maker (`ReelMaker\make-reels.ps1`), which makes waiting reels and checks in with the hub
     (a tiny `media/_system/laptop.json`; the hub's Today page shows "Laptop checked in ...").
  5. shows a Windows notice only when a person must act (sign-in ran out, setup missing), at most twice a day each.
  Logs: `sync.log` (MB used per run) and `ReelMaker\reelmaker.log`.
- `install-sync.ps1` + `run-hidden.vbs`: the scheduled task "Instahoor sync" (9 AM and 9 PM; change `$RunTimes` and raise `$TasksVersion`) (no window, also on battery, catches up
  after the laptop was off). Replaces the old separate "Instahoor reels" task.
- `Install Instahoor sync.bat`: only for a brand-new laptop: double-click once.
- `Sync now.bat`: double-click to run everything right away (also puts back any kit file deleted on the laptop).

To stop it: Task Scheduler > Instahoor sync > Delete.
