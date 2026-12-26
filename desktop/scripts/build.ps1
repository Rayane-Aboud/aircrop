# Build the Aircrop desktop installer on Windows (PowerShell).
#   powershell -ExecutionPolicy Bypass -File desktop\scripts\build.ps1
#   $env:AIRCROP_HUB_URL = "https://app.example.com"   # pre-fills the cloud address
# Needs: Python 3.12 (py launcher), Node 20+, Rust (MSVC), WebView2 (built into Windows 10/11).
# Output: desktop\src-tauri\target\release\bundle\nsis\Aircrop_<version>_x64-setup.exe
$ErrorActionPreference = "Stop"
$Root = Resolve-Path "$PSScriptRoot\..\.."

Write-Host "== 1/3 frontend"
Set-Location "$Root\frontend"
npm ci --no-audit --no-fund
$env:VITE_DEFAULT_HUB_URL = $env:AIRCROP_HUB_URL
npm run build
if ($LASTEXITCODE -ne 0) { throw "frontend build failed" }

Write-Host "== 2/3 backend (PyInstaller)"
Set-Location "$Root\backend"
# Python 3.12 from PATH (CI, python.org installer) or the py launcher.
$version = (& python --version 2>&1) | Out-String
if ($version -match "3\.12") { python -m venv .venv-desktop } else { py -3.12 -m venv .venv-desktop }
if ($LASTEXITCODE -ne 0) { throw "Python 3.12 is required" }
.\.venv-desktop\Scripts\python -m pip install -q --upgrade pip
.\.venv-desktop\Scripts\pip install -q -r requirements-desktop.txt
.\.venv-desktop\Scripts\pyinstaller --noconfirm --log-level WARN desktop\aircrop-backend.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
if (Test-Path "$Root\desktop\src-tauri\backend") { Remove-Item -Recurse -Force "$Root\desktop\src-tauri\backend" }
Copy-Item -Recurse dist\backend "$Root\desktop\src-tauri\backend"

Write-Host "== 3/3 desktop app (Tauri)"
Set-Location "$Root\desktop"
npm ci --no-audit --no-fund
npx tauri build @args
if ($LASTEXITCODE -ne 0) { throw "Tauri build failed" }
Write-Host "Installer: $Root\desktop\src-tauri\target\release\bundle\nsis\"
