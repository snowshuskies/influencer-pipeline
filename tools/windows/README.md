# Windows tools

- `instahoor-sync.ps1`: copies every model's rebuild kit (`persona/<id>/portfolio/<id>-portfolio.zip`)
  into `C:\Instahoor\Portfolios\<Name>\` when it changes. Free, no AI.
- `Install Instahoor sync.bat` (+ `install-sync.ps1`): double-click once to run the sync at 9 AM and 9 PM
  daily, only when online, catching up after missed times (Task Scheduler, task "Instahoor sync").
  To stop it: Task Scheduler > Instahoor sync > Delete.
- `Sync now.bat`: double-click to sync right away.

Both go in `C:\Instahoor\Tools\`.
