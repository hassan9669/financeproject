@echo off
rem Weekly news archive run (Windows Task Scheduler "FinanceProject news archive"); appends to news_archive.log
cd /d "%~dp0.."
".venv\Scripts\python.exe" -m data_tools.download_news >> news_archive.log 2>&1
