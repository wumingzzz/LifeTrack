@echo off
REM Build LifeTrack Windows executable with PyInstaller.
cd /d %~dp0
call conda activate lifetrack
if errorlevel 1 (
  echo Failed to activate conda environment "lifetrack".
  pause
  exit /b 1
)
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m PyInstaller --noconfirm --clean LifeTrack.spec
if errorlevel 1 (
  echo Build failed.
  pause
  exit /b 1
)
echo.
echo Build finished: dist\LifeTrack\LifeTrack.exe
pause
