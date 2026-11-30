@echo off
REM Makes one test reel from 3 of Mara's portfolio photos and shows how long it took. Nothing is uploaded.
set P=C:\Instahoor\Portfolios\Mara\Pictures
set OUT=C:\Instahoor\Reels\Done\test reel.mp4
echo Making a test reel from 3 of Mara's photos. Please wait, about 1 to 5 minutes...
echo Started %TIME%
powershell -NoProfile -ExecutionPolicy Bypass -Command "$b=(Get-Content '%~dp0blender-path.txt').Trim(); & $b -b --factory-startup --python-exit-code 1 -P '%~dp0reelmaker.py' -- make --model mara --title 'a slow sunday in lisbon' --out '%OUT%' '%P%\walking.jpg' '%P%\tram.jpg' '%P%\golden-hour.jpg' 2>&1 | Where-Object { $_ -match '^\d{4}-\d\d-\d\d ' }"
echo Finished %TIME%
if exist "%OUT%" (start "" "%OUT%") else (echo Something went wrong. The last lines of reelmaker.log say why.)
pause
