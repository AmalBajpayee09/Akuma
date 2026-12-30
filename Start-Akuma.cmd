@echo off
setlocal
cd /d "%~dp0" || exit /b 1
where git >nul 2>nul || goto :needgit
set "PY=.venv-studio\Scripts\python.exe"
if exist "%PY%" goto :install
echo Creating a private Python environment for AKUMA...
python -c "import sys;sys.exit(sys.version_info < (3,11))" >nul 2>nul
if errorlevel 1 (
  py -3 -m venv .venv-studio
) else (
  python -m venv .venv-studio
)
if errorlevel 1 goto :failed
:install
"%PY%" -c "import sys;sys.exit(sys.version_info < (3,11))" || goto :failed
echo Installing AKUMA from this checkout...
"%PY%" -m pip install --disable-pip-version-check . || goto :failed
"%PY%" -m pip check || goto :failed
".venv-studio\Scripts\akuma.exe" --version || goto :failed
if /i "%~1"=="--check" (
  ".venv-studio\Scripts\akuma.exe" studio --help || exit /b 1
  exit /b 0
)
echo Leave this window open while you use Studio. Press Ctrl+C to stop.
".venv-studio\Scripts\akuma.exe" studio
if errorlevel 1 goto :failed
exit /b 0
:needgit
echo Install Git for Windows and reopen this launcher.
goto :stop
:failed
echo Check Python 3.11 or newer, your internet connection and the error above.
:stop
if /i not "%~1"=="--check" pause
exit /b 1
