@echo off
set DEST=%LOCALAPPDATA%\poe2-price
"%DEST%\poe2-price.exe" --quit 2>nul
timeout /t 1 /nobreak >nul
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\poe2-price.lnk" 2>nul
rmdir /s /q "%DEST%"
echo Removed.
pause
