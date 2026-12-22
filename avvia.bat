@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" goto start

where uv >nul 2>nul
if not errorlevel 1 goto sync
echo.
echo DEV HUB needs uv, which installs Python and the libraries it uses.
echo DEV HUB usa uv, che installa Python e le librerie necessarie.
echo https://docs.astral.sh/uv/
echo.
where winget >nul 2>nul
if errorlevel 1 goto manual
choice /c YN /m "Install uv now with winget? / Installare uv adesso con winget?"
if errorlevel 2 goto manual
winget install --id astral-sh.uv --exact --source winget
rem winget aggiorna il PATH solo per le finestre nuove
set "PATH=%PATH%;%LOCALAPPDATA%\Microsoft\WinGet\Links"
where uv >nul 2>nul
if errorlevel 1 goto manual

:sync
uv sync --no-dev
if errorlevel 1 goto failed

:start
start "" ".venv\Scripts\pythonw.exe" -m devhub
exit /b 0

:manual
echo.
echo Install uv, then open avvia.bat again.
echo Installa uv, poi riapri avvia.bat.
pause
exit /b 1

:failed
echo.
echo Installation failed: read the message above.
echo Installazione non riuscita: leggi il messaggio qui sopra.
pause
exit /b 1
