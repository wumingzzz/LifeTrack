@echo off
REM Build LifeTrack Windows executable with PyInstaller.
REM 默认使用 lifetrack 环境（Python 3.11 + pip 版 PyQt5 + PyInstaller）；
REM 可用 LIFETRACK_CONDA_ENV 覆盖环境名。
REM 注意：不要用 base 环境的 conda 版 Qt5——它在 Windows 上会导致系统托盘
REM 图标不显示（QSystemTrayIcon 缺陷）且字体渲染发虚。
cd /d %~dp0
if "%LIFETRACK_CONDA_ENV%"=="" set "LIFETRACK_CONDA_ENV=lifetrack"
call conda activate %LIFETRACK_CONDA_ENV%
if errorlevel 1 (
  echo Failed to activate conda environment "%LIFETRACK_CONDA_ENV%".
  echo Set LIFETRACK_CONDA_ENV to an existing Python 3.11 environment and retry.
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
