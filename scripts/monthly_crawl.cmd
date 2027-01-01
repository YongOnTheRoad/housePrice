@echo off
rem Monthly crawl launcher for Windows Task Scheduler.
rem Switch to the project root (parent of this scripts folder) and run with the project venv.
cd /d "%~dp0.."
".venv\Scripts\python.exe" "scripts\run_monthly_crawl.py"
exit /b %ERRORLEVEL%
