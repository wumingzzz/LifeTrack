@echo off
REM Build LifeTrack Windows executable with PyInstaller.
REM 使用 anaconda base 环境（Python 3.13 + PyQt5 + PyInstaller），与现有 dist 产物一致。
cd /d %~dp0
call conda activate base
if errorlevel 1 (
  echo Failed to activate conda environment "base".
  pause
  exit /b 1
)
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean LifeTrack.spec
if errorlevel 1 (
  echo Build failed.
  pause
  exit /b 1
)
echo.
echo Build finished: dist\LifeTrack\LifeTrack.exe
pause
