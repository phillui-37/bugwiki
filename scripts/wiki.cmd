@echo off
where py >nul 2>nul
if not errorlevel 1 (
  py -3 "%~dp0wiki.py" %*
  exit /b %ERRORLEVEL%
)
python "%~dp0wiki.py" %*
exit /b %ERRORLEVEL%
