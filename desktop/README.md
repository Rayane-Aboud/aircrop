# Aircrop desktop app

The same Aircrop as the website, installed on a laptop. It works with no
internet and syncs with the cloud whenever a connection is available.

```
Aircrop.exe (Tauri window, ~10 MB)
  └─ starts backend/aircrop-backend(.exe)   Django + SQLite + YOLO (ONNX), PyInstaller folder
        serves the React app and the API on 127.0.0.1:<random port>
        syncs with the cloud in the background (backend/sync)
```

* **Data:** the user's app-data folder
  (Windows `%LOCALAPPDATA%\dz.aircrop.desktop`, macOS
  `~/Library/Application Support/dz.aircrop.desktop`, Linux
  `~/.local/share/dz.aircrop.desktop`): `aircrop.sqlite3`, `media/`,
  `aircrop.log`.
* **First start:** cloud address, username and password (needs internet
  once). The computer is then linked to that account, its data downloaded,
  and the password kept locally so sign-in works offline.
* **Afterwards:** a sync round every 30 s while online; the status bar shows
  "Synced 2 min ago", what is waiting, and a "Sync now" button.
* **Closing the window** stops the backend (its stdin is a pipe from the app).
* **A second launch** focuses the open window instead of starting another
  backend on the same data.

## What works offline

Fields, maps and boundaries, photo analyses (YOLO on the laptop), reports and
their PDFs, everything already synced. Not offline: AI-written reports
(Gemini; the built-in template is used), orthomosaics (made in the cloud,
synced down when done), live drones (need the fleet service).

## Building installers

Usually through GitHub Actions: **Actions → Desktop → Run workflow**, or push a
tag `desktop-v0.1.0` for a draft release with every installer attached. Set
the repository variable `AIRCROP_HUB_URL` to pre-fill the cloud address.

| Platform | Output | Notes |
|---|---|---|
| Windows 10/11 | `Aircrop_0.1.0_x64-setup.exe` (NSIS), `.msi` | installs per user, no admin rights; WebView2 is built into Windows |
| macOS | `.dmg` | unsigned until an Apple Developer account is set up |
| Linux | `.deb`, `.rpm`, `.AppImage` | built on Ubuntu 22.04 for broad compatibility |

By hand:

```bash
desktop/scripts/build.sh                                  # Linux / macOS
powershell -ExecutionPolicy Bypass -File desktop\scripts\build.ps1   # Windows
```

Needs Python 3.12, Node 20+, Rust, and on Linux:
`libwebkit2gtk-4.1-dev libxdo-dev libssl-dev libayatana-appindicator3-dev librsvg2-dev patchelf`.

## Developing

```bash
# Backend as the desktop runs it, against the frontend dev build:
cd frontend && npm run build
cd ../backend && AIRCROP_FRONTEND_DIR=../frontend/dist python -m desktop.launcher
# -> AIRCROP_READY <port>; open http://127.0.0.1:<port>/

# The Tauri window around an already-built backend:
cd desktop && AIRCROP_BACKEND=../backend/dist/backend/aircrop-backend npx tauri dev
```

## Not done yet

* **Code signing.** Unsigned Windows installers show "Windows protected your
  PC" (More info → Run anyway). A code-signing certificate removes it; macOS
  needs an Apple Developer account ($99/year) for signing and notarisation.
* **Auto-update** (Tauri updater): needs a signing key pair and a public URL
  for the update manifest (GitHub Releases works).
* **AI reports for laptop analyses:** analyses made offline keep the template
  report; the cloud could add the Gemini version once their files arrive.
