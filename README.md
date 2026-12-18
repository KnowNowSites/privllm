# PrivLLM

A privacy-first, local-first LLM desktop platform for Windows. Runs models
entirely on your hardware with byte-level telemetry, a firewall-enforced
network boundary, and a process-level kill switch. No cloud, no telemetry,
no hidden egress.

Built as an alternative to LM Studio and Ollama with a stronger security
model and full source visibility. Includes **LIQE** — an automated hardware-
aware model qualification engine — and an experimental **local coding agent
harness** built on Qwen4-35B-A3B.

---

## What This Is

- **Self-contained Windows installer** (`PrivLLM_0.1.0_x64-setup.exe`, ~45.8 MB)
- **CPU-first inference** via `llama.cpp` (tested on i7-14700K: 17 tok/s on
  Qwen2.5-7B, 34.7 tok/s on Qwen4-35B-A3B MoE)
- **Static model auditor** that scans GGUF chat templates for SSTI / RCE markers
- **Windows Firewall containment** that blocks `llama-server.exe` from external network
- **Windows Job Object sandbox** that prevents child-process spawning
- **Real-time telemetry** with a kill switch that terminates any violating process
- **Hugging Face model browser** (split-GGUF aware, mmproj-filtered) built into the UI
- **Multi-conversation history** persisted in SQLite with auto-titles
- **LIQE v0.4** — automated performance + quality qualification (HumanEval,
  GSM8K) with SHA-256 reproducibility and per-problem breakdown
- **Per-model lifecycle** — start/stop individual models, run several in parallel
- **Harness v0 (preview)** — local coding agent loop (read_file + search) on
  Qwen4-35B-A3B with a frozen 692-token prefix and 99.7% cache hit on warm turns
- **OpenAI-compatible API** at `127.0.0.1:8079/v1/...`

---

## Release History

| Tag | What shipped |
|---|---|
| **v0.1.0** | Initial platform — 7-layer security, chat, model management |
| **v0.2.0** | Multi-conversation history (SQLite, auto-titles, full CRUD) |
| **v0.3.0** | LIQE backend — perf benchmarks (load/TTFT/tok/s/RAM/verdict) |
| **v0.3.1** | LIQE frontend — Qualify button, live progress, leaderboard |
| **v0.4.0** | Quality benchmarks — HumanEval (5) + GSM8K (10) |
| **v0.4.1** | Quality frontend crash fix (stale audit display) |
| **v0.4.2** | Bundled `sandbox-python.exe` (Python 3.12.4 embed) |
| **v0.4.3** | HF browser v2 — split-GGUF grouping, mmproj filter, recursive tree |
| **v0.4.4** | Split-GGUF end-to-end + download magic validation |
| **v0.4.5** | Stale audit freshness check + Force Re-audit button |
| **v0.4.6** | Prevent double-start, make `un_audited` clickable |
| **v0.4.7** | Per-model Stop button, mmproj filter, audit id fix, stall detector |
| **v0.5.0-harness-v0** | Harness preview — agent loop + read_file + search |

---

## Architecture

```
Tauri + React (PrivLLM.exe, runs as admin)
        │
        │ HTTP on 127.0.0.1:8079 (Bearer auth)
        ▼
PyInstaller sidecar (privllm-supervisor.exe, FastAPI)
        │
        │ Spawns and manages (one per model)
        ▼
llama-server.exe (llama.cpp) — firewalled, job-sandboxed, telemetry-monitored
```

Three processes, one installer. The supervisor is a child of Tauri; the model
server is a child of the supervisor. Closing the app kills all three.
Multiple models can run simultaneously on separate ports (8100+).

---

## Prerequisites

| Tool | Minimum Version | Check |
|---|---|---|
| Windows | 10 (1809+) / 11 | — |
| Node.js | 18.0.0 | `node --version` |
| npm | 9.0.0 | `npm --version` |
| Rust | 1.100.1 | `rustc --version` |
| Python | 3.12 | `python --version` |
| MSVC build tools | (VS 2022 or Build Tools) | `where.exe link` returns a path |

---

## Repository Layout

```
C:\Dev\privllm\
├── bin/                      llama-server.exe + DLLs (dev copy)
├── models/                   .gguf files (dev copy)
├── logs/, audit/             Runtime state
├── .supervisor_key           API key (persists across restarts)
├── supervisor/               Python backend
│   ├── privllm_sup/
│   │   ├── app.py            FastAPI endpoints (~1000 lines)
│   │   ├── manager.py        Process supervisor + lifecycle (~500 lines)
│   │   ├── auditor.py        GGUFStaticAuditor (SSTI scanner)
│   │   ├── audit_store.py    SHA-256 keyed report store
│   │   ├── gguf_reader.py    Minimal GGUF metadata parser
│   │   ├── containment.py    WindowsFirewallContainment
│   │   ├── job_object.py     Windows Job Object wrapper (ctypes)
│   │   ├── downloader.py     HF URL downloader (magic-validated)
│   │   ├── orphan_cleanup.py Startup orphan detection
│   │   ├── conversations.py  SQLite conversation store
│   │   ├── bench_store.py    SQLite benchmark store (perf + quality)
│   │   ├── bench_perf.py     Performance test harness
│   │   ├── bench_quality.py  HumanEval + GSM8K runner
│   │   ├── bench_sandbox.py  Sandboxed Python execution
│   │   ├── benchmarks.py     Background orchestrator
│   │   ├── data_humaneval.py HumanEval subset (5 problems)
│   │   ├── data_gsm8k.py     GSM8K subset (10 problems)
│   │   ├── harness_tools.py  Agent tools (read_file, search)
│   │   └── harness_agent.py  Agent loop (HarnessSession, run_turn)
│   ├── tests/                pytest regression suite
│   ├── requirements.txt
│   ├── run_supervisor.py     PyInstaller entry point
│   └── dist/                 Compiled privllm-supervisor.exe
└── frontend/                 Tauri + React frontend
    ├── src/
    │   ├── App.tsx           Main UI (~900 lines, 3 tabs)
    │   ├── api.ts            SupervisorApi client
    │   ├── types.ts          Shared interfaces
    │   ├── Modal.tsx
    │   └── MarkdownMessage.tsx
    ├── src-tauri/
    │   ├── src/lib.rs        Sidecar spawn + runtime setup
    │   ├── binaries/         privllm-supervisor-x86_64-pc-windows-msvc.exe
    │   ├── resources/bin/    llama-server.exe + DLLs (bundled)
    │   ├── resources/sandbox-python/  Python 3.12.4 embed (~21 MB)
    │   ├── app.manifest      requireAdministrator
    │   └── build.rs          Embeds manifest
    └── target/release/bundle/nsis/PrivLLM_0.1.0_x64-setup.exe
```

---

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
pyinstaller --clean --noconfirm --onefile --console --name privllm-supervisor --paths . --collect-all privllm_sup --hidden-import privllm_sup.bench_store --hidden-import privllm_sup.bench_perf --hidden-import privllm_sup.bench_quality --hidden-import privllm_sup.bench_sandbox --hidden-import privllm_sup.benchmarks --hidden-import privllm_sup.data_humaneval --hidden-import privllm_sup.data_gsm8k --collect-all fastapi --collect-all uvicorn --collect-all httpx --collect-all psutil run_supervisor.py
```

**Stage 2 — Tauri installer (always run after Stage 1, or after any frontend/Rust change)**

```powershell
Copy-Item "C:\Dev\privllm\supervisor\dist\privllm-supervisor.exe" -Destination "C:\Dev\privllm\frontend\src-tauri\binaries\privllm-supervisor-x86_64-pc-windows-msvc.exe" -Force
cd C:\Dev\privllm\frontend
npm run tauri build -- --bundles nsis
```

Installer output: `frontend\src-tauri\target\release\bundle\nsis\PrivLLM_0.1.0_x64-setup.exe`
(~45.8 MiB — includes bundled sandbox-python)

### Development mode

```powershell
cd C:\Dev\privllm\frontend
npm run tauri dev
```

Runs the app with hot-reload. The sidecar still spawns normally; the supervisor
must be running separately in a terminal if you want to change Python code
without rebuilding:

```powershell
$env:PRIVLLM_HOME = "$env:LOCALAPPDATA\PrivLLM"   # REQUIRED for standalone sidecar
cd C:\Dev\privllm\supervisor
.\.venv\Scripts\Activate.ps1
python -m privllm_sup.app
```

---

## Installing & Running

1. Uninstall any previous version via Settings → Apps.
2. Run `PrivLLM_0.1.0_x64-setup.exe`.
3. Launch from Start Menu. It requests Administrator (required for firewall rule creation).
4. On first launch, the supervisor:
   - Creates `%LOCALAPPDATA%\PrivLLM\{bin,models,logs,audit,data,sandbox-python}`
   - Copies `llama-server.exe` + DLLs from the bundled resources
   - Copies `sandbox-python\` (Python 3.12.4 embed) for coding benchmarks
   - Migrates any `.gguf` files from `C:\Dev\privllm\models`
   - Creates the firewall rule for the new binary path
   - Generates `.supervisor_key` (ACL-restricted to your user)

---

## Runtime Layout

```
%LOCALAPPDATA%\PrivLLM\
├── bin\                   llama-server.exe + DLLs + llama-bench.exe
├── models\                .gguf files (single or split)
├── sandbox-python\        Python 3.12.4 embed (35 files, ~21 MB)
├── data\
│   ├── conversations.db   SQLite conversation history (WAL)
│   └── benchmarks.db      SQLite perf + quality benchmark results
├── logs\
│   ├── sidecar_boot.log   Full Python stdout/stderr
│   └── server-*.log
├── audit\audits.json      SHA-256-keyed audit reports
└── .supervisor_key        API key
```

---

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

### Sandbox (for coding benchmarks)

Coding benchmarks execute model-generated Python. `bench_sandbox.py` provides:

- **Import blocking** via a patched `builtins.__import__` — blocks `os`, `subprocess`, `socket`, `ctypes`, `multiprocessing`, `sys`, and ~60 other modules
- **Windows Job Object** — memory cap (default 512 MB), single-process tree, kill on close
- **Hard timeout** (default 15s) — infinite loops killed
- **GGUF magic validation** on downloads — HTML error pages rejected before rename

---

## LIQE — Automated Qualification

**L**ocal **L**LM **I**ntelligence & **Q**ualification **E**ngine: discover, profile,
benchmark, evaluate and qualify any locally installed model using real-time
hardware telemetry and reproducible performance + quality tests.

### Performance (v0.3)

Measures: load time, TTFT, generation speed (tok/s), peak RAM, stability.
Verdicts: **PASS** > 8 tok/s · **WARN** 3–8 · **FAIL** < 3.

### Quality (v0.4)

- **HumanEval** — 5 coding problems, sandboxed execution, per-problem pass/fail
- **GSM8K** — 10 grade-school math problems, exact-match on final number
- Combined: `overall_score = mean(coding, reasoning)`
- Every result records **SHA-256** for reproducibility

### Measured results (i7-14700K, CPU-only, 24 threads)

| Model | Load | TTFT | Gen | RAM | Perf | Coding | Reason | Quality |
|---|---|---|---|---|---|---|---|---|
| **Qwen4-35B-A3B** (MoE, 3B active) | 27.3s | 1.14s | **34.75 tok/s** | 24.7 GB | PASS | 5/5 | 10/10 | **100%** |
| Qwen2.5-7B (dense) | 13.7s | 0.72s | 17.41 tok/s | 7.4 GB | PASS | 5/5 | 8/10 | 90% |
| Qwen2.5-Coder-7B | — | — | — | — | — | — | — | 80% |
| Qwen3.8-27B (dense 27B) | 20.4s | 1.25s | **5.68 tok/s** | 17.0 GB | **WARN** | 4/5 | 8/10 | 75% |
| Qwen2.5-0.5B | 8.0s | 0.31s | 148 tok/s | 0.5 GB | PASS | 1/5 | 3/10 | 20% |

**Why LIQE matters:** the 35B MoE is 2× faster than a dense 7B at 100% vs 90%
quality and 6× faster than the dense 27B at 100% vs 75%. A user who only looks
at parameter count would download the wrong model.

### Tokenizer / context findings (Qwen4-35B-A3B)

- `pp8192` at 24 threads: **100.89 tok/s** · `tg128`: **20.15 tok/s**
- Prefix cache hit: **1529/1533 tokens (99.7%)** on warm turn → 36× prefill speedup
- System prompt + 5 tools + user message = **692 prompt tokens**
- Overflow → **hard 400 error** (`exceed_context_size_error`) — no silent degradation
- Harness config: `-c 16384 -t 24 -ngl 0 -np 1 --jinja --no-reasoning-preserve`

---

## Multi-Conversation History

Each conversation is a row in `%LOCALAPPDATA%\PrivLLM\data\conversations.db`:
- UUID primary key, auto-titled from the first user message
- Messages stored with role + content + timestamp
- Survives app restart (loaded back into the UI on launch)
- Delete removes the conversation + messages via CASCADE

---

## Harness v0 (preview) — Local Coding Agent

An agent loop on top of Qwen4-35B-A3B that lets the model call tools and
iterate. **Currently supports `read_file` and `search` (safe tools only).**

**Endpoints:**
- `POST /harness/sessions?model_id=X&working_dir=Y` — spawns llama-server with
  harness flags, returns `session_id` + `port`
- `POST /harness/sessions/{id}/turn?message=Z` — run agent loop on one user message
- `GET /harness/sessions` — list active
- `DELETE /harness/sessions/{id}` — stop llama-server

**Tools:**
- `read_file(path, offset?, limit?)` — max 200 lines, 1 MB cap, path safety, dir rejection
- `search(pattern, path?, glob?)` — pure Python (no `rg` dependency), excludes
  `.venv`, `.git`, `node_modules`, `__pycache__`, `target`, `build`, `dist`

**Verified run (6 turns, 61.66s, 3048 prompt tokens):**

```
Turn 1: search("class ModelManager")     → 1 match at manager.py:48
Turn 2-4: read_file(manager.py, 3 chunks) → full class body
Turn 5: search("^\s+def ", path=manager.py) → verified 14 methods
Turn 6: Final answer — correct file, line 48, 14 methods
```

**Design constraints committed:**
- Frozen prefix: 692 tokens (system prompt + 5 tools) → 6.6s cold, 0 warm
- Conversation space: ~15,700 tokens at `-c 16384`
- Compaction trigger: turn ~12–14 or `token_count > 14,500`
- `bash` metachar rejection: `;`, `&&`, `||`, `|`, `` ` ``, `$(`, `>`, `<`, `&`
- One thinking mode per session (`--no-reasoning-preserve` + `enable_thinking: false`)

**Roadmap:** Task 34 (edit_file + write_file + permissions), Task 35 (bash),
Task 36 (compaction + streaming + CLI), Task 37 (frontend harness UI).

---

## API

All endpoints at `http://127.0.0.1:8079`. All except `/health` require
`Authorization: Bearer <key>` where `<key>` is in `.supervisor_key`.

### OpenAI-compatible
- `GET /v1/models`
- `POST /v1/chat/completions` — supports `stream: true` (SSE)

### Model management
- `GET /admin/models` — includes `is_split`, `parts_count`, `audit_status`
- `DELETE /admin/models/{id}` — stops any running server first; removes all split parts
- `POST /admin/start/{id}?threads=N&ctx=N&reuse_if_running=true`
- `POST /admin/stop/{server_id}` — stop one model
- `POST /admin/stop-all`
- `GET /admin/running`

### Audit
- `GET /admin/audit/{id}` — cached report (404 if stale — file changed)
- `POST /admin/audit/{id}?force=true` — run fresh audit

### Conversations
- `GET /admin/conversations`
- `POST /admin/conversations?title=&model_id=`
- `GET /admin/conversations/{conv_id}`
- `PATCH /admin/conversations/{conv_id}?title=&model_id=`
- `DELETE /admin/conversations/{conv_id}`
- `POST /admin/conversations/{conv_id}/messages?role=&content=`
- `DELETE /admin/conversations/{conv_id}/messages`

### Benchmarks (LIQE)
- `POST /admin/benchmarks/run?model_id=` — start perf benchmark
- `GET /admin/benchmarks/status/{task_id}` — poll progress
- `GET /admin/benchmarks/recent`
- `GET /admin/benchmarks/results/{model_id}`
- `GET /admin/benchmarks/leaderboard`
- `DELETE /admin/benchmarks/results/{model_id}`
- `POST /admin/benchmarks/run-quality?model_id=&include_coding=&include_reasoning=`
- `GET /admin/benchmarks/quality/{model_id}`
- `GET /admin/benchmarks/quality-leaderboard`

### Harness (preview)
- `POST /harness/sessions?model_id=&working_dir=`
- `POST /harness/sessions/{id}/turn?message=`
- `GET /harness/sessions`
- `DELETE /harness/sessions/{id}`

### Isolation / containment
- `GET /admin/isolation/status`
- `POST /admin/isolation/setup` — requires elevation
- `POST /admin/isolation/teardown`
- `POST /admin/isolation/verify/{server_id}` — end-to-end test
- `GET /admin/isolation/job/{server_id}` — enumerate job members

### Telemetry & diagnostics
- `GET /admin/telemetry` — real-time sensors + kill switch status
- `GET /admin/orphans/scan` — what psutil sees at startup
- `GET /health` — overall status (includes `containment`, `startup_orphans`)

### Downloads
- `GET /admin/downloads`
- `POST /admin/download?url=&filename=.gguf` — magic-validated
- `GET /admin/hf/search?q=` — proxy to Hugging Face API
- `GET /admin/hf/files?repo_id=&include_mmproj=false` — grouped by quantization,
  split-aware, mmproj hidden by default

---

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

### Standalone sidecar finds no models / writes to wrong path
`PRIVLLM_HOME` not set. The packaged app sets it via Tauri; standalone runs fall
back to `C:\Dev\privllm`.
**Fix:** `$env:PRIVLLM_HOME = "$env:LOCALAPPDATA\PrivLLM"` before starting the exe.

### "Model not found" after re-downloading a previously-failed file
Cached audit report is stale (different file size). The display shows
`un_audited` and Start is enabled.
**Fix:** Click the audit status link → **Force Re-audit**, or just click Start
(fresh audit runs automatically).

### Split-GGUF model shows as two entries / won't load
Old builds had no split grouping. Since v0.4.4, `list_models()` groups
`foo-00001-of-00002.gguf` + `foo-00002-of-00002.gguf` into one entry with
`parts_count: 2`. Start uses part 1; llama.cpp auto-discovers siblings.

### Search finds 0 matches in a repo (or takes 5000 files)
`.venv` / `node_modules` not excluded from `tool_search`. Ensure
`_EXCLUDE_DIRS` contains `{.venv, .git, node_modules, __pycache__, target, build, dist}`.

### Harness warm turn takes 80s instead of 6s
`-np 1` not set, or `--no-reasoning-preserve` missing. Check the spawn command
in the sidecar log: it should contain `-np 1 --no-reasoning-preserve --jinja`.

### Cache hits depend on slot LRU (inconsistent timing)
Default `-np 4` creates 4 slots each with own KV cache. Prefix could land cold.
**Fix:** Always launch harness servers with `-np 1`.

---

## Running Tests

```powershell
cd C:\Dev\privllm\supervisor
.\.venv\Scripts\Activate.ps1
pytest tests/ -v
```

Covers: GGUF parser, auditor (SSTI detection, cache), audit store, containment
rule naming, job object creation and process cap.

---

## Environment Variables

| Variable | Purpose |
|---|---|
| `PRIVLLM_HOME` | Runtime root (default `C:\Dev\privllm`; installed app sets `%LOCALAPPDATA%\PrivLLM`) |
| `PRIVLLM_KEY` | Override `.supervisor_key` |
| `PRIVLLM_THREADS` | Default thread count (20) |
| `PRIVLLM_CTX` | Default context size (4096) |
| `PRIVLLM_ALLOW_WARN` | Permit models with audit warnings (1) |
| `PRIVLLM_KEEP_ORPHANS` | Leave stale llama-server processes at startup (0) |

---

## Uninstalling

1. Settings → Apps → PrivLLM → Uninstall
2. Optional cleanup:
   ```powershell
   Remove-Item -Recurse -Force "$env:LOCALAPPDATA\PrivLLM"
   Remove-NetFirewallRule -DisplayName "PrivLLM-Block-llama-server-*"
   ```

---

## License

Personal project. No license attached. Add one before distributing.
The bundled `llama.cpp` is MIT-licensed — its `LICENSE` file is in `bin/`.
The bundled Python 3.12.4 embed is PSF-licensed.
Models downloaded via Hugging Face retain their own licenses (check each
model card before commercial use).

---

## Credits

- [llama.cpp](https://github.com/ggml-org/llama.cpp) — inference engine
- [Tauri](https://tauri.app/) — desktop shell
- [FastAPI](https://fastapi.tiangolo.com/) — supervisor API
- [psutil](https://github.com/giampaolo/psutil) — process telemetry
- [HumanEval](https://github.com/openai/human-eval) — coding benchmark (MIT)
- [GSM8K](https://github.com/openai/grade-school-math) — reasoning benchmark (MIT)
- Python 3.12.4 embeddable package — sandbox interpreter