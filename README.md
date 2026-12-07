# PrivLLM

A privacy-first, local-first LLM desktop platform for Windows. Runs models
entirely on your hardware with byte-level telemetry, a firewall-enforced
network boundary, and a process-level kill switch. No cloud, no telemetry,
no hidden egress.

Built as an alternative to LM Studio and Ollama with a stronger security
model and full source visibility.

---

## What This Is

- **Self-contained Windows installer** (`PrivLLM_0.1.0_x64-setup.exe`, ~36 MB)
- **CPU-first inference** via `llama.cpp` (tested on i7-14700K, 16 tok/s on Qwen2.5-7B Q4_K_M)
- **Static model auditor** that scans GGUF chat templates for SSTI / RCE markers
- **Windows Firewall containment** that blocks `llama-server.exe` from external network
- **Windows Job Object sandbox** that prevents child-process spawning
- **Real-time telemetry** with a kill switch that terminates any violating process
- **Hugging Face model browser** built into the UI
- **OpenAI-compatible API** at `127.0.0.1:8079/v1/...`

## Architecture

```
Tauri + React (PrivLLM.exe, runs as admin)
        │
        │ HTTP on 127.0.0.1:8079 (Bearer auth)
        ▼
PyInstaller sidecar (privllm-supervisor.exe, FastAPI)
        │
        │ Spawns and manages
        ▼
llama-server.exe (llama.cpp) — firewalled, job-sandboxed, telemetry-monitored
```

Three processes, one installer. The supervisor is a child of Tauri; the
model server is a child of the supervisor. Closing the app kills all three.

## Prerequisites

| Tool | Minimum Version | Check |
|---|---|---|
| Windows | 10 (1809+) / 11 | — |
| Node.js | 18.0.0 | `node --version` |
| npm | 9.0.0 | `npm --version` |
| Rust | 1.100.1 | `rustc --version` |
| Python | 3.12 | `python --version` |
| MSVC build tools | (VS 2022 or Build Tools) | `where.exe link` returns a path |

## Repository Layout

```
C:\Dev\privllm\
├── bin/                     llama-server.exe + DLLs (dev copy)
├── models/                  .gguf files (dev copy)
├── logs/, audit/            Runtime state
├── .supervisor_key          API key (persists across restarts)
├── supervisor/              Python backend
│   ├── privllm_sup/         The package
│   ├── tests/               pytest regression suite
│   ├── requirements.txt
│   ├── run_supervisor.py    PyInstaller entry point
│   └── dist/                Compiled privllm-supervisor.exe
└── frontend/                Tauri + React frontend
    ├── src/                 React components
    ├── src-tauri/           Rust shell
    │   ├── src/lib.rs       Sidecar spawn + runtime setup
    │   ├── binaries/        privllm-supervisor-x86_64-pc-windows-msvc.exe
    │   ├── resources/bin/   llama-server.exe + DLLs (bundled)
    │   ├── app.manifest     requireAdministrator
    │   └── build.rs         Embeds manifest
    └── target/release/bundle/nsis/PrivLLM_0.1.0_x64-setup.exe
```

## Building From Scratch

### One-time setup

```powershell
# Backend
cd C:\Dev\privllm\supervisor
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install pyinstaller==6.11.1 pytest==8.3.4

# Frontend
cd C:\Dev\privllm\frontend
npm install
```

### Two-stage build

**Stage 1 — Python sidecar (only if you edited Python code)**

```powershell
cd C:\Dev\privllm\supervisor
Remove-Item -Recurse -Force .\build, .\dist, .\privllm-supervisor.spec -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force .\privllm_sup\__pycache__ -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force "$env:LOCALAPPDATA\pyinstaller" -ErrorAction SilentlyContinue
.\.venv\Scripts\Activate.ps1
python -m py_compile privllm_sup\manager.py
python -m py_compile privllm_sup\app.py
pyinstaller --clean --noconfirm --onefile --console --name privllm-supervisor --paths . --collect-all fastapi --collect-all uvicorn --collect-all httpx --collect-all psutil run_supervisor.py
```

**Stage 2 — Tauri installer (always run after Stage 1, or after any frontend/Rust change)**

```powershell
Copy-Item "C:\Dev\privllm\supervisor\dist\privllm-supervisor.exe" -Destination "C:\Dev\privllm\frontend\src-tauri\binaries\privllm-supervisor-x86_64-pc-windows-msvc.exe" -Force
cd C:\Dev\privllm\frontend
npm run tauri build -- --bundles nsis
```

Installer output: `frontend\src-tauri\target\release\bundle\nsis\PrivLLM_0.1.0_x64-setup.exe`

### Development mode

```powershell
cd C:\Dev\privllm\frontend
npm run tauri dev
```

Runs the app with hot-reload. The sidecar still spawns normally; the supervisor
must be running separately in a terminal if you want to change Python code
without rebuilding:

```powershell
cd C:\Dev\privllm\supervisor
.\.venv\Scripts\Activate.ps1
python -m privllm_sup.app
```

## Installing & Running

1. Uninstall any previous version via Settings → Apps.
2. Run `PrivLLM_0.1.0_x64-setup.exe`.
3. Launch from Start Menu. It requests Administrator (required for firewall rule creation).
4. On first launch, the supervisor:
   - Creates `%LOCALAPPDATA%\PrivLLM\{bin,models,logs,audit}`
   - Copies `llama-server.exe` + DLLs from the bundled resources
   - Migrates any `.gguf` files from `C:\Dev\privllm\models`
   - Creates the firewall rule for the new binary path
   - Generates `.supervisor_key` (ACL-restricted to your user)

## Runtime Layout

```
%LOCALAPPDATA%\PrivLLM\
├── bin\                   llama-server.exe + DLLs
├── models\                .gguf files
├── logs\
│   ├── sidecar_boot.log   Full Python stdout/stderr
│   └── server-*.log
├── audit\audits.json      SHA-256-keyed audit reports
└── .supervisor_key        API key
```

## Security Model — Seven Layers

| Layer | Implementation | Bypass Difficulty |
|---|---|---|
| 1. Audit gate | `GGUFStaticAuditor` scans chat templates for SSTI markers | Requires malicious GGUF that evades AST analysis |
| 2. Firewall rule | `New-NetFirewallRule -Program <exe> -Action Block` | Requires kernel-level bypass |
| 3. Job Object | `JOB_OBJECT_LIMIT_ACTIVE_PROCESS=1` + `KILL_ON_JOB_CLOSE` | Blocks all `CreateProcess()` from child |
| 4. Loopback binding | `--host 127.0.0.1` flag | Enforced by OS socket API |
| 5. Orphan cleanup | `psutil.process_iter()` scan at startup | Eliminates stale processes |
| 6. Kill switch | `proc.net_connections()` polled every 1s; any non-loopback `raddr` → `proc.kill()` | Detects escapes within 1 second |
| 7. Audit trail | `audit/audits.json` — content-free execution log | Cryptographic evidence of what ran |

**The hard guarantee:** Even if a model file is malicious and tries to phone home,
the firewall blocks it at the OS level. If the firewall is somehow bypassed, the
kill switch terminates the process within 1 second. Combined with loopback-only
binding, the model has no way to reach the internet.

## API

All endpoints at `http://127.0.0.1:8079`. All except `/health` require
`Authorization: Bearer <key>` where `<key>` is in `.supervisor_key`.

### OpenAI-compatible
- `GET /v1/models`
- `POST /v1/chat/completions` — supports `stream: true` (SSE)

### Model management
- `GET /admin/models`
- `DELETE /admin/models/{id}` — stops any running server first
- `POST /admin/start/{id}?threads=N&ctx=N&reuse_if_running=true`
- `POST /admin/stop-all`
- `GET /admin/running`

### Audit
- `GET /admin/audit/{id}` — retrieve cached report
- `POST /admin/audit/{id}?force=true` — run fresh audit

### Isolation / containment
- `GET /admin/isolation/status`
- `POST /admin/isolation/setup` — requires elevation
- `POST /admin/isolation/teardown`
- `POST /admin/isolation/verify/{server_id}` — end-to-end test
- `GET /admin/isolation/job/{server_id}` — enumerate job members

### Telemetry & diagnostics
- `GET /admin/telemetry` — real-time sensors + kill switch status
- `GET /admin/orphans/scan` — what psutil sees at startup
- `GET /health` — overall status

### Downloads
- `GET /admin/downloads`
- `POST /admin/download?url=<hf-url>&filename=<name>.gguf`
- `GET /admin/hf/search?q=<query>` — proxy to Hugging Face API
- `GET /admin/hf/files?repo_id=<id>` — list .gguf files in a repo

## Common Gotchas (Read This When Something Breaks)

### "ModuleNotFoundError: No module named 'privllm_sup.manager'"
The Python file didn't parse. PyInstaller silently skips unparseable modules.
**Fix:** `python -m py_compile privllm_sup\manager.py` — fix the indentation error,
then rebuild with `--clean`.

### "WARNING: collect_data_files - skipping data collection for module 'privllm_sup' as it is not a package"
`privllm_sup\__init__.py` is missing or empty. PyInstaller treats an empty
`__init__.py` as a namespace package and won't bundle submodules.
**Fix:** `Set-Content privllm_sup\__init__.py -Value '"""PrivLLM Supervisor."""'`

### "failed to bundle project: timeout: global"
WiX download timed out. WiX is only needed for `.msi`. Skip it:
**Fix:** Always build with `--bundles nsis` (produces `.exe` installer).

### "error[E0133]: call to unsafe function `set_var`"
Rust 2024 edition made `std::env::set_var` unsafe. Don't use it.
**Fix:** Use `.env("VAR", value)` on the sidecar Command in `lib.rs`.

### "UAC prompt doesn't appear"
The `app.manifest` wasn't embedded. Check that:
- `src-tauri\app.manifest` exists and is a real `.manifest` (not `.txt`)
- `src-tauri\build.rs` calls `tauri_build::WindowsAttributes::new().app_manifest(...)`

### Sidecar crashes with "charmap codec can't encode character"
Non-ASCII in `print()` on Windows's default codepage.
**Fix:** Ensure `run_supervisor.py` calls `sys.stdout.reconfigure(encoding="utf-8")`.
Never put emoji in `print()` calls in `app.py`.

### "TypeError: Failed to fetch" in the UI
Sidecar isn't running or CORS is misconfigured.
**Fix:** Check `%LOCALAPPDATA%\PrivLLM\logs\sidecar_boot.log` for the real error.

### "Containment: INACTIVE"
The firewall rule wasn't created. Two causes:
- App running without admin (shouldn't happen with manifest)
- Firewall policy blocks rule creation
**Fix:** Check `%LOCALAPPDATA%\PrivLLM\logs\sidecar_boot.log` for `[startup]` messages.

## Running Tests

```powershell
cd C:\Dev\privllm\supervisor
.\.venv\Scripts\Activate.ps1
pytest tests/ -v
```

Covers: GGUF parser, auditor (SSTI detection, cache), audit store, containment
rule naming, job object creation and process cap.

## Uninstalling

1. Settings → Apps → PrivLLM → Uninstall
2. Optional cleanup:
   ```powershell
   Remove-Item -Recurse -Force "$env:LOCALAPPDATA\PrivLLM"
   Remove-NetFirewallRule -DisplayName "PrivLLM-Block-llama-server-*"
   ```

## License

Personal project. No license attached. Add one before distributing.
The bundled `llama.cpp` is MIT-licensed — its `LICENSE` file is in `bin/`.
Models downloaded via Hugging Face retain their own licenses (check each
model card before commercial use).

## Credits

- [llama.cpp](https://github.com/ggml-org/llama.cpp) — inference engine
- [Tauri](https://tauri.app/) — desktop shell
- [FastAPI](https://fastapi.tiangolo.com/) — supervisor API
- [psutil](https://github.com/giampaolo/psutil) — process telemetry
