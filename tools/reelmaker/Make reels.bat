@echo off
REM Double-click: make every reel that is waiting. Or drag photos onto this file: make a reel from them.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0make-reels.ps1" %*
