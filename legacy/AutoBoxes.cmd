@echo off
setlocal
set "runner=python"
if exist "%~dp0..\.venv\Scripts\python.exe" set "runner=%~dp0..\.venv\Scripts\python.exe"
if exist "%~dp0.venv\Scripts\python.exe" set "runner=%~dp0.venv\Scripts\python.exe"
"%runner%" "%~dp0auto_boxes.py" %*
set "result=%errorlevel%"
if not defined BOXES_NO_PAUSE pause
exit /b %result%
