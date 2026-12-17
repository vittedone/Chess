@echo off
setlocal
cd /d "%~dp0"
if exist .venv\Scripts\pythonw.exe if exist .local\stockfish.exe if exist .local\ready goto run
py -3.12 -V >nul 2>nul
if errorlevel 1 (
    where pymanager >nul 2>nul || goto python_missing
    pymanager install 3.12 || goto python_missing
)
py -3.12 install.py || goto failed
:run
start "" ".venv\Scripts\pythonw.exe" -m chess_overlay
exit /b
:python_missing
echo Install Python 3.12 x64 with the Windows launcher from python.org.
:failed
echo Setup failed. See the message above.
pause
exit /b 1
