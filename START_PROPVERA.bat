@echo off
setlocal EnableExtensions EnableDelayedExpansion
rem ============================================================
rem  START_PROPVERA.bat - installs what is missing, starts Propvera,
rem  and opens it in Google Chrome. Run it from the project folder
rem  (double-click works; no need to cd anywhere).
rem ============================================================
cd /d "%~dp0"
set "ROOT=%CD%"
set "PORT=8000"
set "URL=http://127.0.0.1:%PORT%"
set "CHECK=scripts\launcher_check.py"
title Propvera launcher

echo.
echo  ==============================
echo    Propvera v2.5 - local startup
echo  ==============================
echo.

rem ---------- 1. Python ----------
set "PYEXE="
python -c "import sys; sys.exit(0 if sys.version_info>=(3,11) else 1)" >nul 2>&1 && set "PYEXE=python"
if not defined PYEXE (
  py -3 -c "import sys; sys.exit(0 if sys.version_info>=(3,11) else 1)" >nul 2>&1 && set "PYEXE=py -3"
)
if not defined PYEXE (
  echo [ERROR] Python 3.11 or newer was not found.
  echo         Install it from https://www.python.org/downloads/
  echo         and tick "Add python.exe to PATH" in the installer, then run this file again.
  echo         ^(The "python" shortcut that opens the Microsoft Store does not count.^)
  goto :fail
)
for /f "delims=" %%v in ('%PYEXE% --version 2^>^&1') do echo [OK] %%v

rem ---------- 2. Node.js ----------
where node >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Node.js was not found.
  echo         Install the LTS version from https://nodejs.org/ and run this file again.
  goto :fail
)
for /f "delims=" %%v in ('node --version 2^>^&1') do echo [OK] Node.js %%v

rem ---------- already running? (checked by asking the port what it answers, not by guessing) ----------
%PYEXE% "%CHECK%" port %PORT%
set "PRC=%errorlevel%"
if "%PRC%"=="10" (
  echo [OK] Propvera is already running at %URL%
  goto :open
)
if "%PRC%"=="11" (
  echo [ERROR] Port %PORT% is used by another program that is not a healthy Propvera ^(its answer is shown above^).
  echo         Programs listening on port %PORT%:
  netstat -ano -p tcp | findstr /r /c:":%PORT% .*LISTENING"
  powershell -NoProfile -Command "netstat -ano -p tcp | Select-String ':%PORT%\s+\S+\s+LISTENING\s+(\d+)' | ForEach-Object { Get-CimInstance Win32_Process -Filter ('ProcessId=' + $_.Matches[0].Groups[1].Value) -ErrorAction SilentlyContinue | ForEach-Object { '        PID ' + $_.ProcessId + '  ' + $_.Name + '  ' + $_.CommandLine } }"
  echo         The program name and command line are listed above. Nothing is closed automatically. Run STOP_PROPVERA.bat if it is an old Propvera,
  echo         or close that program ^(Task Manager, Details tab, PID column^), then run this file again.
  goto :fail
)
if not "%PRC%"=="0" (
  echo [ERROR] Could not check port %PORT% ^(%CHECK% returned %PRC%^). Is the scripts folder present?
  goto :fail
)

rem ---------- 3. Settings file (.env) ----------
if not exist ".env" (
  copy /y ".env.example" ".env" >nul
  echo [INFO] Created .env from .env.example. Add your ANTHROPIC_API_KEY there to turn on AI.
  echo        ^(.env stays on this computer; Propvera never shows or sends the key to the browser.^)
)
if not exist "logs" mkdir "logs"
if not exist "data" mkdir "data"

rem ---------- 4. Python virtual environment + backend dependencies ----------
if not exist ".venv\Scripts\python.exe" (
  echo [....] Creating Python virtual environment ^(first run only^)...
  %PYEXE% -m venv .venv
  if errorlevel 1 ( echo [ERROR] Could not create the virtual environment. & goto :fail )
)
rem The "wanted" set is requirements.txt plus constraints.txt; dependencies are reinstalled whenever either file changes.
copy /b "backend\requirements.txt"+"backend\constraints.txt" ".venv\requirements.wanted" >nul
fc /b ".venv\requirements.wanted" ".venv\requirements.installed" >nul 2>&1
if errorlevel 1 (
  echo [....] Installing backend dependencies ^(first run takes a minute or two^)...
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r "backend\requirements.txt" -c "backend\constraints.txt" > "logs\pip-install.log" 2>&1
  if errorlevel 1 (
    echo [ERROR] Backend dependency install failed. See logs\pip-install.log
    echo         ^(The packages need Python 3.11 or newer; check with: python --version^)
    goto :fail
  )
  copy /y ".venv\requirements.wanted" ".venv\requirements.installed" >nul
  echo [OK] Backend dependencies installed
) else (
  echo [OK] Backend dependencies already installed
)
rem Fail early, with the real error, if the installed packages cannot even import the app.
set "PYTHONPATH=%ROOT%\backend"
".venv\Scripts\python.exe" -c "import app.main" > "logs\import-check.log" 2>&1
if errorlevel 1 (
  echo [ERROR] The backend cannot start with the installed packages. See logs\import-check.log, then try:
  echo         .venv\Scripts\python.exe -m pip install -r backend\requirements.txt -c backend\constraints.txt
  type "logs\import-check.log"
  goto :fail
)

rem ---------- 5. Frontend dependencies + build ----------
set "NEEDBUILD="
if not exist "frontend\dist\index.html" set "NEEDBUILD=1"
if defined NEEDBUILD (
  if not exist "frontend\node_modules" (
    echo [....] Installing frontend dependencies ^(first run only^)...
    pushd frontend
    call npm install --no-audit --no-fund > "..\logs\npm-install.log" 2>&1
    set "RC=!errorlevel!"
    popd
    if not "!RC!"=="0" ( echo [ERROR] npm install failed. See logs\npm-install.log & goto :fail )
  )
  echo [....] Building the web app...
  pushd frontend
  call npm run build > "..\logs\npm-build.log" 2>&1
  set "RC=!errorlevel!"
  popd
  if not "!RC!"=="0" ( echo [ERROR] Web app build failed. See logs\npm-build.log & goto :fail )
  echo [OK] Web app built
) else (
  echo [OK] Web app already built
)

rem ---------- 6. Demo data on first run ----------
set "PYTHONPATH=%ROOT%\backend"
if not exist "data\propvera.db" (
  echo [....] Loading fictional demo data ^(first run only^)...
  ".venv\Scripts\python.exe" -m app.seed > "logs\seed.log" 2>&1
  if errorlevel 1 ( echo [ERROR] Could not create the database. See logs\seed.log & goto :fail )
  echo [OK] Demo data loaded ^(logins saved to data\demo_credentials.txt^)
)

rem ---------- 7. Start the backend ^(it also serves the React app^) ----------
echo [....] Starting Propvera server...
if exist "logs\server.log" move /y "logs\server.log" "logs\server.previous.log" >nul 2>&1
start "Propvera Server" /min cmd /c ""%ROOT%\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port %PORT% --app-dir "%ROOT%\backend" >> "%ROOT%\logs\server.log" 2>&1"

set /a TRIES=0
set /a MAXTRIES=90
:wait
set /a TRIES+=1
%PYEXE% "%CHECK%" health %PORT% --log "logs\server.log"
set "HRC=%errorlevel%"
if "%HRC%"=="0" goto :up
if "%HRC%"=="4" goto :failstart
if %TRIES% GEQ %MAXTRIES% goto :failstart
set /a MOD=TRIES %% 10
if "%MOD%"=="0" echo [....] Still starting... %TRIES% of %MAXTRIES% seconds
timeout /t 1 /nobreak >nul
goto :wait

:failstart
echo [ERROR] Propvera did not become healthy ^(waited %TRIES% seconds^). What the checks found:
%PYEXE% "%CHECK%" health %PORT% --log "logs\server.log" --verbose
echo.
echo         Programs listening on port %PORT%:
netstat -ano -p tcp | findstr /r /c:":%PORT% .*LISTENING"
powershell -NoProfile -Command "netstat -ano -p tcp | Select-String ':%PORT%\s+\S+\s+LISTENING\s+(\d+)' | ForEach-Object { Get-CimInstance Win32_Process -Filter ('ProcessId=' + $_.Matches[0].Groups[1].Value) -ErrorAction SilentlyContinue | ForEach-Object { '        PID ' + $_.ProcessId + '  ' + $_.Name + '  ' + $_.CommandLine } }"
echo.
echo         Last lines of logs\server.log:
echo ----------------------------------------------------------------
powershell -NoProfile -Command "if (Test-Path 'logs\server.log') { Get-Content 'logs\server.log' -Tail 25 } else { 'logs\server.log does not exist' }"
echo ----------------------------------------------------------------
echo         Send the text above, plus logs\server.log, to get help. Nothing was deleted or reset.
goto :fail

:up
echo [OK] Propvera is healthy at %URL% ^(health, database and web app checks passed^)

:open
rem ---------- 8. Open in Google Chrome ----------
set "CHROME="
for %%P in ("%ProgramFiles%\Google\Chrome\Application\chrome.exe" "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" "%LocalAppData%\Google\Chrome\Application\chrome.exe") do (
  if exist %%P if not defined CHROME set "CHROME=%%~P"
)
if defined CHROME (
  start "" "%CHROME%" "%URL%"
  echo [OK] Opened in Google Chrome
) else (
  echo [WARN] Google Chrome was not found, opening your default browser instead.
  start "" "%URL%"
)

echo.
echo  Propvera is ready:  %URL%
if exist "data\demo_credentials.txt" (
  echo  Demo logins ^(fictional data^): open  data\demo_credentials.txt  in this folder.
) else (
  echo  No demo data was loaded. Create your organization with "Create an organization" on the sign-in page.
)
echo  AI classification:  add ANTHROPIC_API_KEY to .env, then run STOP_PROPVERA.bat and START_PROPVERA.bat.
echo  To stop:            run STOP_PROPVERA.bat
echo.
echo  This window can be closed; Propvera keeps running in the background.
timeout /t 15 >nul
exit /b 0

:fail
echo.
echo  Propvera did not start. Fix the problem above and run START_PROPVERA.bat again.
echo  Details are in the logs folder next to this file.
echo.
pause
exit /b 1
