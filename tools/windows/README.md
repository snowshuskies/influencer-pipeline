# Windows tools

- `instahoor-sync.ps1`: copies every model's rebuild kit into `C:\Instahoor\Portfolios\<Name>\`. Free, no AI.
  Light on data: a 40-byte check first (stops there when nothing changed), then only files that are missing or
  different on the laptop download, one by one, following `persona/<id>/portfolio/kit/sync.json`. It never downloads
  the kit zip. A cut-off run picks up where it stopped. On a metered connection (phone hotspot) the scheduled run
  leaves photos for Wi-Fi; `Sync now.bat` asks first. Each run logs how many MB it used in `sync.log`.
- `Install Instahoor sync.bat` (+ `install-sync.ps1`): double-click once to run the sync at 9 AM and 9 PM
  daily, only when online, catching up after missed times (Task Scheduler, task "Instahoor sync").
  To stop it: Task Scheduler > Instahoor sync > Delete.
- `Sync now.bat`: double-click to sync right away (also puts back any kit file deleted on the laptop).

All go in `C:\Instahoor\Tools\`.
