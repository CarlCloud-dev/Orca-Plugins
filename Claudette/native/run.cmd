@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
set "action="
for %%A in (install restore status) do if /i "%~1"=="%%A" set "action=%%A"
if not defined action exit /b 2

set "pythonExe="
set "pythonArgs="
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*" "%ProgramFiles%\Python3*") do (
    if exist "%%~fD\python.exe" (
        set "pythonExe=%%~fD\python.exe"
        goto run
    )
)
for %%L in ("%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" "%SystemRoot%\py.exe") do (
    if exist "%%~fL" (
        set "pythonExe=%%~fL"
        set "pythonArgs=-3"
        goto run
    )
)
for %%L in (py.exe) do set "pythonExe=%%~$PATH:L"
if defined pythonExe (
    set "pythonArgs=-3"
    goto run
)
for %%L in (python.exe) do set "pythonExe=%%~$PATH:L"
if defined pythonExe goto run
echo Python 3 was not found. Install Python 3.11 or newer and retry. 1>&2
exit /b 1

:run
"%pythonExe%" %pythonArgs% -E -s -B -X utf8 "%~dp0install.py" %action%
exit /b %errorlevel%
