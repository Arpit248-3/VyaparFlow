@echo off
cd /d "%~dp0"
uv run --locked --no-dev python -m qumi
if errorlevel 1 pause
