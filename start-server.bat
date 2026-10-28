@echo off
title ScamCheck - web server
cd /d "%~dp0backend"
if exist "%~dp0.venv\Scripts\activate.bat" (call "%~dp0.venv\Scripts\activate.bat") else if exist "%~dp0backend\.venv\Scripts\activate.bat" (call "%~dp0backend\.venv\Scripts\activate.bat") else (
  echo Creating virtual environment, first run only...
  python -m venv "%~dp0.venv" || (echo Python not found. Install Python 3.12 and tick "Add to PATH". & pause & exit /b 1)
  call "%~dp0.venv\Scripts\activate.bat"
  pip install -r requirements.txt
)
echo.
echo Open http://127.0.0.1:8000 in your browser. Close this window to stop.
echo.
uvicorn app.main:app --reload
pause
