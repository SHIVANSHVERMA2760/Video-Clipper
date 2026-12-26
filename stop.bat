@echo off
title Stop AutoShorts Background Processes
echo Stopping all AutoShorts backend and FFmpeg workers from this folder...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$root = (Resolve-Path '%~dp0').Path.TrimEnd('\'); " ^
  "Get-CimInstance Win32_Process | Where-Object { " ^
  "  ($_.Name -match '^(ffmpeg|ffprobe)\.exe$' -and $_.CommandLine -like ('*' + $root + '*')) -or " ^
  "  ($_.Name -match '^pythonw?\.exe$' -and ($_.CommandLine -like '*desktop_app.py*' -or $_.CommandLine -like '*uvicorn*main:app*')) " ^
  "} | ForEach-Object { " ^
  "  Write-Host ('Stopping PID ' + $_.ProcessId + ' (' + $_.Name + ')'); " ^
  "  Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue " ^
  "}"
echo Done. Zero AutoShorts background processes should remain.
pause
