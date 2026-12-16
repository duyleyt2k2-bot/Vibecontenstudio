@echo off
cd /d "%~dp0"
echo Dang don cong 3000 (neu co ban cu dang chay)...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :3000 ^| findstr LISTENING') do (
  taskkill /PID %%a /F >nul 2>&1
)
echo Dang khoi dong Vibe Content Studio v4 tai http://localhost:3000 ...
echo (Giu cua so den nay mo trong luc dung tool nhe!)
start "" cmd /c "timeout /t 1 /nobreak >nul & start http://localhost:3000"
node server.js
pause
