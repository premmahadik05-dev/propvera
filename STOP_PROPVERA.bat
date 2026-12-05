@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Stop Propvera
set "PORT=8000"
echo.
echo  Stopping Propvera...

rem Stop only the process listening on Propvera's port, and only if it is a Python process running uvicorn app.main:app.
rem The listening PID comes from netstat (works on every Windows); Get-NetTCPConnection is not relied on.
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$stopped = 0; $pids = @(netstat -ano -p tcp | Select-String -Pattern ':%PORT%\s+\S+\s+LISTENING\s+(\d+)' | ForEach-Object { [int]$_.Matches[0].Groups[1].Value } | Sort-Object -Unique);" ^
  "if ($pids.Count -eq 0) { Write-Host '  Nothing is listening on port %PORT%.' };" ^
  "foreach ($id in $pids) { $p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $id) -ErrorAction SilentlyContinue;" ^
  "  if ($p -and $p.CommandLine -like '*uvicorn*app.main:app*') { Stop-Process -Id $id -Force; $stopped++; Write-Host ('  Stopped Propvera server (PID ' + $id + ').') }" ^
  "  else { Write-Host ('  Port %PORT% is used by another program (PID ' + $id + '); leaving it alone.') } };" ^
  "if ($stopped -eq 0) { Write-Host '  Propvera was not running.' }"

rem Close the minimized launcher window if it is still open.
taskkill /fi "WINDOWTITLE eq Propvera Server" /t /f >nul 2>&1

echo  Your data is kept in the data folder and is safe.
echo.
timeout /t 5 >nul
exit /b 0
