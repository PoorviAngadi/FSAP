@echo off
title ScamCheck - Telegram bot
cd /d "%~dp0backend"
if exist "%~dp0.venv\Scripts\activate.bat" (call "%~dp0.venv\Scripts\activate.bat") else if exist "%~dp0backend\.venv\Scripts\activate.bat" (call "%~dp0backend\.venv\Scripts\activate.bat") else (
  echo Run start-server.bat once first to set things up.
  pause
  exit /b 1
)
if not exist ".env" (
  echo backend\.env is missing.
  echo Notepad will open. Add this line with your token from BotFather, save, close, then run this file again:
  echo TELEGRAM_BOT_TOKEN=1234567890:AAH...
  notepad .env
  pause
  exit /b 1
)
findstr /b /c:"TELEGRAM_BOT_TOKEN=" .env >nul || (
  echo TELEGRAM_BOT_TOKEN line not found in backend\.env. Notepad will open - add it, save, close, run again.
  notepad .env
  pause
  exit /b 1
)
python -m app.bots.run telegram
pause
