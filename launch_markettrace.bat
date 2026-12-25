@echo off
setlocal EnableExtensions
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 goto :missing_python
where cargo >nul 2>&1
if errorlevel 1 goto :missing_rust
where npm.cmd >nul 2>&1
if errorlevel 1 goto :missing_node

echo [1/4] Preparing isolated Python environment...
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto :failed
)
set "PY=%CD%\.venv\Scripts\python.exe"
"%PY%" -m pip install -e .
if errorlevel 1 goto :failed

echo [2/4] Building and running the Rust engine...
cargo build --release --locked --manifest-path rust-engine\Cargo.toml
if errorlevel 1 goto :failed
"%PY%" scripts\replay_all.py --engine rust --binary rust-engine\target\release\markettrace-rs.exe
if errorlevel 1 goto :failed

echo [3/4] Building the React interface...
if not exist "app-react\node_modules" (
    call npm --prefix app-react ci
    if errorlevel 1 goto :failed
)
call npm --prefix app-react run build
if errorlevel 1 goto :failed

echo [4/4] Launching the local MarketTrace dashboard...
echo Stop the server with Ctrl+C in this window.
set "MARKETTRACE_ENGINE=rust"
start "" /b powershell.exe -NoProfile -Command "$deadline=(Get-Date).AddSeconds(20); while ((Get-Date) -lt $deadline) { try { $r=Invoke-RestMethod -TimeoutSec 2 -Uri 'http://127.0.0.1:8080/api/status'; if ($r.system -eq 'MarketTrace') { Start-Process 'http://127.0.0.1:8080/react/'; exit 0 } } catch {}; Start-Sleep -Milliseconds 500 }; Write-Host 'Open http://127.0.0.1:8080/react/ after the server starts.'"
"%PY%" -m app.server
if errorlevel 1 goto :failed
exit /b 0

:missing_python
echo Python 3.10 or later is required on PATH.
goto :failed
:missing_rust
echo Install Rust using the official rustup installer and reopen this window.
goto :failed
:missing_node
echo Node.js 22 or later with npm is required on PATH.
goto :failed
:failed
echo MarketTrace did not finish launching. Review the error above.
pause
exit /b 1
