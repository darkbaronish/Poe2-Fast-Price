@echo off
rem Copies poe2-price.exe to %LOCALAPPDATA%\poe2-price, adds it to Startup and starts it.
set DEST=%LOCALAPPDATA%\poe2-price
if not exist "%DEST%" mkdir "%DEST%"
"%DEST%\poe2-price.exe" --quit 2>nul
timeout /t 1 /nobreak >nul
copy /y "%~dp0poe2-price.exe" "%DEST%\poe2-price.exe" >nul || (echo Copy failed & pause & exit /b 1)
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Startup')+'\poe2-price.lnk'); $s.TargetPath='%DEST%\poe2-price.exe'; $s.WorkingDirectory='%DEST%'; $s.Save()"
start "" "%DEST%\poe2-price.exe"
echo Installed and started: %DEST%\poe2-price.exe
echo To stop it: "%DEST%\poe2-price.exe" --quit
pause
