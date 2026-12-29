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
set "INSTALLED=%UV_HOME%\installed.ok"
set "FIRST="
if not exist "%INSTALLED%" set "FIRST=1"
if not exist "%UV%" set "FIRST=1"

echo.
echo   MARKDOWN STUDIO
echo   ===============
echo.
if not defined FIRST goto tool
title Markdown Studio - installing
echo This is the first start, so a few things need to be installed.
echo It needs the internet and takes a few minutes. Please keep this window open.
echo.

:tool
if exist "%UV%" goto tool_ready
echo [1/3] Downloading the setup tool...
set "UV_UNMANAGED_INSTALL=%UV_HOME%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://github.com/astral-sh/uv/releases/download/0.11.32/uv-installer.ps1 | iex"
if not exist "%UV%" goto failed

:tool_ready
echo [1/3] Setup tool: done.
echo.
if defined FIRST echo [2/3] Installing Python and the converter. This is the longest step...
if not defined FIRST echo [2/3] Checking that everything is installed...
"%UV%" sync --locked --no-dev --managed-python
if errorlevel 1 goto failed
echo ok> "%INSTALLED%"
if defined FIRST echo [2/3] Installation finished.
if not defined FIRST echo [2/3] Everything is in place.
echo.

echo [3/3] Starting Markdown Studio...
title Markdown Studio - running
"%UV%" run --no-sync python -m app
if errorlevel 1 goto failed
goto end

:unzipped
echo.
echo Unzip the whole folder first, then double-click start.bat inside it.
pause
goto end

:failed
title Markdown Studio - could not start
echo.
echo Markdown Studio could not start. The message above says why.
echo On the first run, check your internet connection and try again.
pause

:end
endlocal
