@echo off
setlocal
title Markdown Studio
rem Everything is kept inside this folder. Delete the folder and it is all gone.
cd /d "%~dp0"

if not exist "pyproject.toml" goto unzipped

set "UV_HOME=%CD%\.uv"
set "UV=%UV_HOME%\uv.exe"
set "UV_CACHE_DIR=%UV_HOME%\cache"
set "UV_PYTHON_INSTALL_DIR=%UV_HOME%\python"

if exist "%UV%" goto run
echo Setting up for the first time. This needs the internet and takes a few minutes.
set "UV_UNMANAGED_INSTALL=%UV_HOME%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://github.com/astral-sh/uv/releases/download/0.11.32/uv-installer.ps1 | iex"
if not exist "%UV%" goto failed

:run
echo Starting Markdown Studio...
"%UV%" run --locked --no-dev --managed-python python -m app
if errorlevel 1 goto failed
goto end

:unzipped
echo.
echo Unzip the whole folder first, then double-click start.bat inside it.
pause
goto end

:failed
echo.
echo Markdown Studio could not start. The message above says why.
echo On the first run, check your internet connection and try again.
pause

:end
endlocal
