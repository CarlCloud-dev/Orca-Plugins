@echo off
setlocal DisableDelayedExpansion
call "%~dp0native\run.cmd" restore
set "result=%errorlevel%"
pause
exit /b %result%
