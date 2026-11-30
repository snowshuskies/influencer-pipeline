# Windows tools

- `instahoor-sync.ps1`: copies every model's rebuild kit (`persona/<id>/portfolio/<id>-portfolio.zip`)
  into `C:\Instahoor\Portfolios\<Name>\` when it changes. Free, no AI.
- `Install Instahoor sync.bat`: double-click once to run the sync every hour (Windows Task Scheduler,
  task name "Instahoor sync"). To stop it: Task Scheduler > Instahoor sync > Delete.

Both go in `C:\Instahoor\Tools\`.
