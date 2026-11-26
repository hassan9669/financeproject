@echo off
rem Nightly bars + expected-move run (Windows Task Scheduler "FinanceProject daily update"); appends to daily_update.log
cd /d "%~dp0.."
".venv\Scripts\python.exe" -m data_tools.daily_update >> daily_update.log 2>&1
