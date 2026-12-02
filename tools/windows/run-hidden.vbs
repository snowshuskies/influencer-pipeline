Rem Starts the Instahoor laptop helper with no window (used by the hourly scheduled task).
CreateObject("WScript.Shell").Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""C:\Instahoor\Tools\instahoor-sync.ps1""", 0, True
