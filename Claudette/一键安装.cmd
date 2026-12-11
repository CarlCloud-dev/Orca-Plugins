@echo off
setlocal DisableDelayedExpansion
call "%~dp0native\run.cmd" install
set "result=%errorlevel%"
pause
exit /b %result%
