@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ====================================================================
echo   VIBE CONTENT STUDIO PRO - CAI DAT TU DONG LAN DAU (1 CHAM)
echo ====================================================================
echo.
where node >nul 2>&1
if %errorlevel% neq 0 (
  echo [!] May ban chua cai Node.js LTS!
  echo     Dang mo trang tai Node.js chinh chu -> cai xong hay chay lai file nay.
  start "" https://nodejs.org/
  pause
  exit /b 1
)
where python >nul 2>&1
if %errorlevel% neq 0 (
  echo [!] May ban chua cai Python 3!
  echo     Dang mo trang tai Python -> nho tick "Add Python to PATH" khi cai!
  start "" https://www.python.org/downloads/
  pause
  exit /b 1
)
echo [1/2] Dang cai thu vien giong doc My & dung video MP4 (edge-tts, pillow, numpy, imageio-ffmpeg)...
python -m pip install --upgrade edge-tts pillow numpy imageio imageio-ffmpeg
echo.
echo [2/2] HOAN TAT! Tu nay ban chi can nhap dup "Vibe-Content-Studio.vbs"
echo       (hoac "Mo-App-VibeStudio.bat") de mo App nhu phan mem may tinh!
echo.
pause
