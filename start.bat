@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
  echo Python tidak ditemukan. Install Python 3.11+ lalu coba lagi.
  pause
  exit /b 1
)

where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo.
  echo FFmpeg belum ditemukan di PATH.
  echo Install FFmpeg lalu pastikan perintah "ffmpeg -version" berjalan.
  echo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Membuat virtual environment...
  python -m venv .venv
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r backend\requirements.txt

echo.
echo ==========================================
echo   VIDEO KLIPPER V1
echo   http://127.0.0.1:8787
echo ==========================================
echo.
start "" "http://127.0.0.1:8787"
python backend\server.py
pause
