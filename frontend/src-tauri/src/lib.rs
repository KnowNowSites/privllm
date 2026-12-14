use std::path::PathBuf;
use std::sync::Mutex;
use tauri::Manager;
use tauri_plugin_shell::process::CommandChild;
use tauri_plugin_shell::ShellExt;

struct SidecarState(Mutex<Option<CommandChild>>);

/// Returns the runtime directory: %LOCALAPPDATA%\PrivLLM
fn runtime_dir() -> PathBuf {
    dirs::data_local_dir()
        .expect("Cannot determine LOCALAPPDATA")
        .join("PrivLLM")
}

/// Ensures bin/, models/, logs/, audit/ exist and copies llama-server binaries
/// from the app's bundled resources on first launch.
fn ensure_runtime_layout(app: &tauri::App) -> Result<(), String> {
    let rt = runtime_dir();
    let bin = rt.join("bin");
    std::fs::create_dir_all(&bin).map_err(|e| e.to_string())?;
    std::fs::create_dir_all(rt.join("models")).map_err(|e| e.to_string())?;
    std::fs::create_dir_all(rt.join("logs")).map_err(|e| e.to_string())?;
    std::fs::create_dir_all(rt.join("audit")).map_err(|e| e.to_string())?;
    std::fs::create_dir_all(rt.join("data")).map_err(|e| e.to_string())?;

    // Skip copying llama-server binaries if already present.
    // NOTE: We do NOT return early here — sandbox-python may still be
    // missing even if llama-server exists (e.g. after an upgrade that
    // added sandbox-python support to an existing installation).
    let need_llama_copy = !bin.join("llama-server.exe").exists();
    let need_sandbox_copy = !rt.join("sandbox-python").join("python.exe").exists();

    // Locate bundled resources
    let resource_dir = app.path().resource_dir().map_err(|e| e.to_string())?;
    let src_bin = resource_dir.join("resources").join("bin");
    if need_llama_copy {
        if !src_bin.exists() {
            return Err(format!(
                "Bundled llama-server resources not found at {}. Build may be incomplete.",
                src_bin.display()
            ));
        }

        let entries = std::fs::read_dir(&src_bin).map_err(|e| e.to_string())?;
        for entry in entries.flatten() {
            let path = entry.path();
            if path.is_file() {
                let dest = bin.join(path.file_name().unwrap());
                std::fs::copy(&path, &dest)
                    .map_err(|e| format!("Copy {} -> {}: {}", path.display(), dest.display(), e))?;
            }
        }
    }

    // Copy sandbox-python from bundled resources if missing.
    // Independent of the llama-server check — this may be missing even if
    // llama-server is already present (e.g. upgrade path).
    if need_sandbox_copy {
        let sandbox_dir = rt.join("sandbox-python");
        let src_sandbox = resource_dir.join("resources").join("sandbox-python");
        if src_sandbox.exists() {
            println!("[setup] Copying sandbox-python to {:?}", sandbox_dir);
            std::fs::create_dir_all(&sandbox_dir).map_err(|e| e.to_string())?;
            if let Ok(entries) = std::fs::read_dir(&src_sandbox) {
                for entry in entries.flatten() {
                    let path = entry.path();
                    if path.is_file() {
                        let dest = sandbox_dir.join(path.file_name().unwrap());
                        if let Err(e) = std::fs::copy(&path, &dest) {
                            eprintln!("[setup] Failed to copy {:?}: {}", path, e);
                        }
                    }
                }
            }
            println!("[setup] sandbox-python ready ({} files)",
                     std::fs::read_dir(&sandbox_dir).map(|d| d.count()).unwrap_or(0));
        } else {
            println!("[setup] No bundled sandbox-python found at {:?}", src_sandbox);
        }
    }

    // Migrate models from old dev location if the new models dir is empty
    let new_models = rt.join("models");
    let old_models = PathBuf::from("C:\\Dev\\privllm\\models");
    let new_models_empty = std::fs::read_dir(&new_models)
        .map(|r| r.count() == 0)
        .unwrap_or(true);
    if new_models_empty && old_models.exists() {
        println!("[setup] Migrating models from {:?} to {:?}", old_models, new_models);
        if let Ok(entries) = std::fs::read_dir(&old_models) {
            for entry in entries.flatten() {
                let path = entry.path();
                if path.extension().and_then(|s| s.to_str()) == Some("gguf") {
                    let dest = new_models.join(path.file_name().unwrap());
                    if let Err(e) = std::fs::copy(&path, &dest) {
                        eprintln!("[setup] Failed to migrate {:?}: {}", path, e);
                    }
                }
            }
        }
    }

    // Migrate existing supervisor key if present
    let rt_key = rt.join(".supervisor_key");
    let old_key = PathBuf::from("C:\\Dev\\privllm\\.supervisor_key");
    if !rt_key.exists() && old_key.exists() {
        let _ = std::fs::copy(&old_key, &rt_key);
    }

    Ok(())
}

#[tauri::command]
fn read_supervisor_key() -> Result<String, String> {
    if let Ok(k) = std::env::var("PRIVLLM_KEY") {
        if !k.is_empty() { return Ok(k); }
    }
    let key_path = runtime_dir().join(".supervisor_key");
    if key_path.exists() {
        if let Ok(s) = std::fs::read_to_string(&key_path) {
            let trimmed = s.trim().to_string();
            if !trimmed.is_empty() { return Ok(trimmed); }
        }
    }
    Err(format!(
        "Supervisor key not found at {}. The supervisor must complete startup first.",
        key_path.display()
    ))
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .manage(SidecarState(Mutex::new(None)))
        .invoke_handler(tauri::generate_handler![read_supervisor_key])
        .setup(|app| {
            // First-launch layout setup
            if let Err(e) = ensure_runtime_layout(app) {
                eprintln!("[setup] FATAL: {}", e);
                return Err(e.into());
            }

            // Determine runtime dir; pass it to the sidecar via env, not global env
            let rt = runtime_dir();
            println!("[setup] PRIVLLM_HOME = {}", rt.display());

            // Spawn the sidecar with PRIVLLM_HOME scoped to just this child process
            let sidecar_command = app
                .shell()
                .sidecar("privllm-supervisor")
                .expect("sidecar binary not found")
                .env("PRIVLLM_HOME", rt.to_string_lossy().to_string());
            let (mut rx, child) = sidecar_command.spawn().expect("Failed to spawn sidecar");

            let state = app.state::<SidecarState>();
            *state.0.lock().unwrap() = Some(child);

            let log_path = rt.join("logs").join("sidecar_boot.log");
            let mut file = std::fs::File::create(&log_path).expect("Failed to create sidecar log");
            use std::io::Write;

            tauri::async_runtime::spawn(async move {
                while let Some(event) = rx.recv().await {
                    match event {
                        tauri_plugin_shell::process::CommandEvent::Stdout(line) => {
                            let text = String::from_utf8_lossy(&line);
                            let _ = file.write_all(text.as_bytes());
                            let _ = file.flush();
                        }
                        tauri_plugin_shell::process::CommandEvent::Stderr(line) => {
                            let text = String::from_utf8_lossy(&line);
                            let _ = file.write_all(text.as_bytes());
                            let _ = file.flush();
                        }
                        _ => {}
                    }
                }
            });

            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::Destroyed = event {
                let state = window.state::<SidecarState>();
                if let Some(child) = state.0.lock().unwrap().take() {
                    let _ = child.kill();
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}