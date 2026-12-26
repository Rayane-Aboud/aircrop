#!/usr/bin/env bash
# Build the Aircrop desktop installer on Linux or macOS.
#   desktop/scripts/build.sh                 -> desktop/src-tauri/target/release/bundle/
#   AIRCROP_HUB_URL=https://app.example.com desktop/scripts/build.sh
#       pre-fills the cloud address on the first-run screen.
# Needs: Python 3.12, Node 20+, Rust, and on Linux the WebKitGTK dev packages
# (see desktop/README.md). Windows: scripts/build.ps1.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="${PYTHON:-python3.12}"

echo "== 1/3 frontend"
cd "$ROOT/frontend"
npm ci --no-audit --no-fund
VITE_DEFAULT_HUB_URL="${AIRCROP_HUB_URL:-}" npm run build

echo "== 2/3 backend (PyInstaller)"
cd "$ROOT/backend"
"$PY" -m venv .venv-desktop
.venv-desktop/bin/pip install -q --upgrade pip
.venv-desktop/bin/pip install -q -r requirements-desktop.txt
.venv-desktop/bin/pyinstaller --noconfirm --log-level WARN desktop/aircrop-backend.spec
rm -rf "$ROOT/desktop/src-tauri/backend"
cp -R dist/backend "$ROOT/desktop/src-tauri/backend"

echo "== 3/3 desktop app (Tauri)"
# AppImage tooling needs FUSE; this makes it work in containers and CI too.
export APPIMAGE_EXTRACT_AND_RUN=1
cd "$ROOT/desktop"
npm ci --no-audit --no-fund
npx tauri build "$@"
echo "Installers: $ROOT/desktop/src-tauri/target/release/bundle/"
