//! Aircrop desktop shell.
//!
//! Starts the bundled backend (a Django server packaged with PyInstaller,
//! see backend/desktop/launcher.py), waits for it to print
//! `AIRCROP_READY <port>`, then shows http://127.0.0.1:<port>/ in the window.
//! The backend's stdin is a pipe from this process: when the app exits for
//! any reason the pipe closes and the backend stops too.

use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;

use tauri::{AppHandle, Manager, RunEvent};

struct Backend(Mutex<Option<Child>>);

fn backend_path(app: &AppHandle) -> PathBuf {
    // `AIRCROP_BACKEND=/path/to/aircrop-backend cargo run` for development.
    if let Ok(path) = std::env::var("AIRCROP_BACKEND") {
        return PathBuf::from(path);
    }
    let exe = if cfg!(windows) { "aircrop-backend.exe" } else { "aircrop-backend" };
    app.path()
        .resource_dir()
        .expect("resource dir")
        .join("backend")
        .join(exe)
}

fn show_error(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.eval("window.showError && window.showError()");
    }
}

fn start_backend(app: &AppHandle) -> std::io::Result<()> {
    let data_dir = app
        .path()
        .app_local_data_dir()
        .map_err(|e| std::io::Error::other(e.to_string()))?;
    std::fs::create_dir_all(&data_dir)?;

    let mut command = Command::new(backend_path(app));
    command
        .env("AIRCROP_DATA_DIR", &data_dir)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    let mut child = command.spawn()?;
    let stdout = child.stdout.take().expect("piped stdout");
    app.manage(Backend(Mutex::new(Some(child))));

    let handle = app.clone();
    std::thread::spawn(move || {
        let mut ready = false;
        for line in BufReader::new(stdout).lines().map_while(Result::ok) {
            if let Some(port) = line.trim().strip_prefix("AIRCROP_READY ") {
                if let (Some(window), Ok(url)) = (
                    handle.get_webview_window("main"),
                    format!("http://127.0.0.1:{port}/").parse(),
                ) {
                    ready = window.navigate(url).is_ok();
                }
            }
        }
        // Output closed: the backend has exited.
        if !ready {
            show_error(&handle);
        }
    });
    Ok(())
}

pub fn run() {
    tauri::Builder::default()
        // A second launch focuses the running window instead of starting a
        // second backend on the same data.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .setup(|app| {
            if let Err(err) = start_backend(app.handle()) {
                eprintln!("could not start the Aircrop backend: {err}");
                show_error(app.handle());
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building the Aircrop app")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                if let Some(state) = app.try_state::<Backend>() {
                    if let Some(mut child) = state.0.lock().unwrap().take() {
                        let _ = child.kill();
                        let _ = child.wait();
                    }
                }
            }
        });
}
