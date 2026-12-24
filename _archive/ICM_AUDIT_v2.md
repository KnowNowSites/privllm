# ICM Audit — PrivLLM Repository

**Mode:** Restructure (audit only — no files moved, renamed, or deleted)
**Date:** 2025-07-27
**Repo:** privllm (v0.5.0-harness-v4)

---

## 1. File-by-File Classification

### Legend
| Role | Meaning |
|------|---------|
| **Catalog** | Identity/routing — feeds `AGENTS.md` or index files |
| **Contract** | How a step works — becomes a `CONTEXT.md` |
| **Factory** | Stable reference material (rules, schemas, templates, security invariants) |
| **Product** | Run-specific artifacts (logs, audits, build outputs, temp state) |
| **Dead** | Stale, duplicated, or superseded — propose `_archive/` |

---

### Root Level

| Path | Role | Notes |
|------|------|-------|
| `README.md` | **Factory** | Architecture, API reference, gotchas, release history, build commands — stable reference |
| `.gitignore` | **Factory** | Build/artifact exclusion rules — stable |
| `privllm-code.cmd` | **Factory** | CLI entry point wrapper — stable |
| `.supervisor_key` | **Product** | Runtime-generated API key (gitignored) |
| `send_task01.py` | **Dead** | Ad-hoc test script — no referrers found |
| `task01.txt` | **Dead** | Ad-hoc test input — no referrers found |
| `ICM_AUDIT_v1.md` | **Dead** | Previous audit draft — superseded by this file |

### `supervisor/` — Python Backend

| Path | Role | Notes |
|------|------|-------|
| `supervisor/privllm_sup/__init__.py` | **Factory** | Package marker |
| `supervisor/privllm_sup/app.py` | **Factory** | FastAPI endpoints (~1087 lines) — stable API contract |
| `supervisor/privllm_sup/manager.py` | **Factory** | Process supervisor + lifecycle (~479 lines) — stable |
| `supervisor/privllm_sup/manager.py.bak` | **Dead** | Backup file (gitignored via `*.bak`) — superseded by manager.py |
| `supervisor/privllm_sup/auditor.py` | **Factory** | GGUFStaticAuditor (SSTI scanner) — stable |
| `supervisor/privllm_sup/audit_store.py` | **Factory** | SHA-256 keyed report store — stable |
| `supervisor/privllm_sup/gguf_reader.py` | **Factory** | Minimal GGUF metadata parser — stable |
| `supervisor/privllm_sup/containment.py` | **Factory** | WindowsFirewallContainment — stable security layer |
| `supervisor/privllm_sup/job_object.py` | **Factory** | Windows Job Object wrapper (ctypes) — stable security layer |
| `supervisor/privllm_sup/downloader.py` | **Factory** | HF URL downloader (magic-validated) — stable |
| `supervisor/privllm_sup/orphan_cleanup.py` | **Factory** | Startup orphan detection — stable |
| `supervisor/privllm_sup/conversations.py` | **Factory** | SQLite conversation + harness_sessions store — stable |
| `supervisor/privllm_sup/bench_store.py` | **Factory** | SQLite benchmark store — stable |
| `supervisor/privllm_sup/bench_perf.py` | **Factory** | Performance test harness — stable |
| `supervisor/privllm_sup/bench_quality.py` | **Factory** | HumanEval + GSM8K runner — stable |
| `supervisor/privllm_sup/bench_sandbox.py` | **Factory** | Sandboxed Python execution — stable |
| `supervisor/privllm_sup/benchmarks.py` | **Factory** | Background orchestrator — stable |
| `supervisor/privllm_sup/data_humaneval.py` | **Factory** | HumanEval subset (5 problems) — stable reference data |
| `supervisor/privllm_sup/data_gsm8k.py` | **Factory** | GSM8K subset (10 problems) — stable reference data |
| `supervisor/privllm_sup/harness_tools.py` | **Factory** | Agent tools + allowlists + security constraints — stable |
| `supervisor/privllm_sup/harness_agent.py` | **Factory** | HarnessSession, run_turn, compact — stable |
| `supervisor/privllm_sup/harness_permissions.py` | **Factory** | Tool call audit log — stable |
| `supervisor/privllm_sup/cli.py` | **Factory** | Interactive REPL — stable |
| `supervisor/tests/__init__.py` | **Factory** | Test package marker |
| `supervisor/tests/test_regression.py` | **Factory** | pytest regression suite — stable |
| `supervisor/requirements.txt` | **Factory** | Python dependency pins — stable |
| `supervisor/run_supervisor.py` | **Factory** | PyInstaller entry point — stable |
| `supervisor/privllm-supervisor.spec` | **Factory** | PyInstaller spec — stable build config |
| `supervisor/make_bad_model.py` | **Factory** | Test fixture generator (malformed GGUF for audit gate testing) — stable |
| `supervisor/.pytest_cache/` | **Product** | pytest cache — gitignored |
| `supervisor/privllm_sup/__pycache__/` | **Product** | Python bytecode — gitignored |

### `frontend/` — Tauri + React Frontend

| Path | Role | Notes |
|------|------|-------|
| `frontend/src/App.tsx` | **Factory** | Main UI (~950 lines, 4 tabs) — stable |
| `frontend/src/HarnessChat.tsx` | **Factory** | Code tab component (~400 lines) — stable |
| `frontend/src/api.ts` | **Factory** | SupervisorApi client — stable |
| `frontend/src/types.ts` | **Factory** | Shared interfaces — stable |
| `frontend/src/Modal.tsx` | **Factory** | Modal component — stable |
| `frontend/src/MarkdownMessage.tsx` | **Factory** | Markdown renderer — stable |
| `frontend/src/main.tsx` | **Factory** | React entry point — stable |
| `frontend/src/App.css` | **Factory** | App styles — stable |
| `frontend/src/styles.css` | **Factory** | Global styles — stable |
| `frontend/src/vite-env.d.ts` | **Factory** | Vite type declarations — stable |
| `frontend/src/assets/react.svg` | **Factory** | Asset — stable |
| `frontend/index.html` | **Factory** | HTML entry point — stable |
| `frontend/package.json` | **Factory** | npm config + scripts — stable |
| `frontend/package-lock.json` | **Factory** | Dependency lock — stable |
| `frontend/tsconfig.json` | **Factory** | TypeScript config — stable |
| `frontend/tsconfig.node.json` | **Factory** | TypeScript node config — stable |
| `frontend/vite.config.ts` | **Factory** | Vite config — stable |
| `frontend/README.md` | **Catalog** | Frontend-specific readme — feeds AGENTS.md |
| `frontend/.gitignore` | **Factory** | Frontend gitignore rules — stable |
| `frontend/.vscode/extensions.json` | **Factory** | VS Code extension recommendations — stable |
| `frontend/public/tauri.svg` | **Factory** | Asset — stable |
| `frontend/public/vite.svg` | **Factory** | Asset — stable |
| `frontend/src-tauri/src/lib.rs` | **Factory** | Tauri library — stable |
| `frontend/src-tauri/src/main.rs` | **Factory** | Tauri entry point — stable |
| `frontend/src-tauri/Cargo.toml` | **Factory** | Rust config — stable |
| `frontend/src-tauri/Cargo.lock` | **Factory** | Rust dependency lock — stable |
| `frontend/src-tauri/build.rs` | **Factory** | Rust build script — stable |
| `frontend/src-tauri/tauri.conf.json` | **Factory** | Tauri config — stable |
| `frontend/src-tauri/app.manifest` | **Factory** | Windows app manifest — stable |
| `frontend/src-tauri/.gitignore` | **Factory** | Tauri gitignore rules — stable |
| `frontend/src-tauri/capabilities/default.json` | **Factory** | Tauri capabilities — stable |
| `frontend/src-tauri/icons/` | **Factory** | App icons — stable |
| `frontend/src-tauri/resources/bin/` | **Product** | Bundled binaries — gitignored |
| `frontend/src-tauri/resources/sandbox-python/` | **Product** | Bundled Python — gitignored |
| `frontend/src-tauri/binaries/` | **Product** | Compiled sidecar exe — gitignored |
| `frontend/src-tauri/gen/` | **Product** | Tauri generated schemas — gitignored |
| `frontend/src-tauri/target/` | **Product** | Rust build output — gitignored |
| `frontend/node_modules/` | **Product** | npm dependencies — gitignored |
| `frontend/dist/` | **Product** | Build output — gitignored |

### `bin/` — llama.cpp binaries

| Path | Role | Notes |
|------|------|-------|
| `bin/llama-server.exe` | **Product** | Compiled binary — gitignored |
| `bin/*.dll` | **Product** | Compiled DLLs — gitignored |
| `bin/*.exe` (all) | **Product** | Compiled binaries — gitignored |
| `bin/LICENSE-LLVM-OpenMP` | **Factory** | License file — stable |

### `models/` — GGUF model files

| Path | Role | Notes |
|------|------|-------|
| `models/*.gguf` | **Product** | Model files — gitignored |

### `logs/` — Runtime logs

| Path | Role | Notes |
|------|------|-------|
| `logs/` (all) | **Product** | Runtime logs — gitignored |

### `audit/` — Audit reports

| Path | Role | Notes |
|------|------|-------|
| `audit/audits.json` | **Product** | Audit report store — gitignored |

### `data/` — Dev-mode SQLite databases

| Path | Role | Notes |
|------|------|-------|
| `data/conversations.db` | **Product** | Dev-mode conversation DB — gitignored |
| `data/benchmarks.db` | **Product** | Dev-mode benchmark DB — gitignored |

---

## 2. Proposed Migration Map

### Stage 1: Root catalog + shared factory

| Current Path | Proposed ICM Path | Role | Referrers |
|-------------|-------------------|------|-----------|
| `README.md` | `AGENTS.md` (split) + `_shared/architecture.md` | Catalog + Factory | All agents, all docs |
| `.gitignore` | `.gitignore` (unchanged) | Factory | git |
| `privllm-code.cmd` | `_tools/privllm-code.cmd` | Factory | CLI users |

### Stage 2: Supervisor backend → `_shared/supervisor/`

| Current Path | Proposed ICM Path | Role | Referrers |
|-------------|-------------------|------|-----------|
| `supervisor/privllm_sup/` | `_shared/supervisor/privllm_sup/` | Factory | PyInstaller, tests, CLI |
| `supervisor/tests/` | `_shared/supervisor/tests/` | Factory | pytest |
| `supervisor/requirements.txt` | `_shared/supervisor/requirements.txt` | Factory | pip install |
| `supervisor/run_supervisor.py` | `_shared/supervisor/run_supervisor.py` | Factory | PyInstaller spec |
| `supervisor/privllm-supervisor.spec` | `_shared/supervisor/privllm-supervisor.spec` | Factory | PyInstaller build |
| `supervisor/make_bad_model.py` | `_shared/supervisor/make_bad_model.py` | Factory | Test fixture |

### Stage 3: Frontend → `_shared/frontend/`

| Current Path | Proposed ICM Path | Role | Referrers |
|-------------|-------------------|------|-----------|
| `frontend/src/` | `_shared/frontend/src/` | Factory | Vite, Tauri |
| `frontend/src-tauri/` | `_shared/frontend/src-tauri/` | Factory | Tauri build |
| `frontend/package.json` | `_shared/frontend/package.json` | Factory | npm |
| `frontend/package-lock.json` | `_shared/frontend/package-lock.json` | Factory | npm |
| `frontend/tsconfig.json` | `_shared/frontend/tsconfig.json` | Factory | TypeScript |
| `frontend/tsconfig.node.json` | `_shared/frontend/tsconfig.node.json` | Factory | TypeScript |
| `frontend/vite.config.ts` | `_shared/frontend/vite.config.ts` | Factory | Vite |
| `frontend/index.html` | `_shared/frontend/index.html` | Factory | Vite |
| `frontend/README.md` | `_shared/frontend/README.md` | Catalog | Frontend docs |
| `frontend/.gitignore` | `_shared/frontend/.gitignore` | Factory | git |
| `frontend/.vscode/` | `_shared/frontend/.vscode/` | Factory | VS Code |
| `frontend/public/` | `_shared/frontend/public/` | Factory | Vite |

### Stage 4: Runtime artifacts → `output/` or gitignored

| Current Path | Proposed ICM Path | Role | Referrers |
|-------------|-------------------|------|-----------|
| `bin/` | `output/bin/` (gitignored) | Product | Runtime |
| `models/` | `output/models/` (gitignored) | Product | Runtime |
| `logs/` | `output/logs/` (gitignored) | Product | Runtime |
| `audit/` | `output/audit/` (gitignored) | Product | Runtime |
| `data/` | `output/data/` (gitignored) | Product | Dev-mode |
| `.supervisor_key` | `output/.supervisor_key` (gitignored) | Product | Runtime |

### Stage 5: Dead files → `_archive/`

| Current Path | Proposed ICM Path | Role | Referrers |
|-------------|-------------------|------|-----------|
| `send_task01.py` | `_archive/send_task01.py` | Dead | None found |
| `task01.txt` | `_archive/task01.txt` | Dead | None found |
| `supervisor/privllm_sup/manager.py.bak` | `_archive/manager.py.bak` | Dead | None (gitignored) |
| `ICM_AUDIT_v1.md` | `_archive/ICM_AUDIT_v1.md` | Dead | None found |

---

## 3. Stable References (must be preserved verbatim)

These are the constraints, security invariants, build commands, API contracts, and architecture rules that must not be altered during migration:

### Architecture
- Three-process model: Tauri/React frontend (PrivLLM.exe), Python FastAPI supervisor sidecar (privllm-supervisor.exe), llama-server.exe from llama.cpp.
- Seven-layer security: audit gate, firewall rule, Job Object sandbox, loopback binding (127.0.0.1), kill switch, plus the remaining layers.
- Runtime layout: `%LOCALAPPDATA%\PrivLLM\` (PRIVLLM_HOME env var).
- API binds `127.0.0.1:8079/v1/...`.

### Build Commands
- Supervisor: `PyInstaller --clean --noconfirm --onefile --console`
- Frontend: `npm run tauri build -- --bundles nsis`

### API Contracts
- OpenAI-compatible: `GET /v1/models`, `POST /v1/chat/completions`
- Model management: `GET /admin/models`, `DELETE /admin/models/{id}`, `POST /admin/start/{id}`, `POST /admin/stop/{server_id}`, `POST /admin/stop-all`, `GET /admin/running`
- Audit: `GET /admin/audit/{id}`, `POST /admin/audit/{id}?force=true`
- Conversations: `GET /admin/conversations`, `POST /admin/conversations`, `GET /admin/conversations/{conv_id}`, `PATCH /admin/conversations/{conv_id}`, `DELETE /admin/conversations/{conv_id}`, `POST /admin/conversations/{conv_id}/messages`, `DELETE /admin/conversations/{conv_id}/messages`
- Benchmarks: `POST /admin/benchmarks/run`, `GET /admin/benchmarks/status/{task_id}`, `GET /admin/benchmarks/recent`, `GET /admin/benchmarks/results/{model_id}`, `GET /admin/benchmarks/leaderboard`, `DELETE /admin/benchmarks/results/{model_id}`, `POST /admin/benchmarks/run-quality`, `GET /admin/benchmarks/quality/{model_id}`, `GET /admin/benchmarks/quality-leaderboard`
- Harness: `POST /harness/sessions`, `GET /harness/sessions/all`, `GET /harness/sessions/{id}/status`, `GET /harness/sessions/{id}/messages`, `POST /harness/sessions/{id}/turn`, `POST /harness/sessions/{id}/compact`, `POST /harness/sessions/{id}/resume`, `DELETE /harness/sessions/{id}`
- Isolation: `GET /admin/isolation/status`, `POST /admin/isolation/setup`, `POST /admin/isolation/teardown`, `POST /admin/isolation/verify/{server_id}`, `GET /admin/isolation/job/{server_id}`

### Harness Security Invariants
- 5-tool model: `read_file`, `search`, `edit_file`, `write_file`, `bash`.
- `read_file`: 200-line default, 1 MB size cap, path traversal blocked, directory rejection, symlink escape blocked via realpath.
- `search`: pure Python (no `rg` dependency). Excludes `.venv`, `.git`, `node_modules`, `__pycache__`, `target`, `build`, `dist`. Caps at 50 matches + 5000 files scanned.
- `edit_file`: requires `old_str` to match **exactly once**; 0 or >1 matches → error. Read-tracking — file must have been read in this session. Atomic write via temp+rename. First edit creates `.bak` backup.
- `write_file`: refuses if path exists. Atomic write.
- `bash`: metachar rejection (`;`, `|`, `&`, `` ` ``, `$`, `>`, `<`, `%`, `^`, `\n`, `\r`). First-token allowlist (`git`, `pytest`, `python`, `npm`, `cargo`, `pip`, `ls`, `dir`, `head`, `tail`, `wc`, `file`, `find`, `grep`, `rg`, `pwd`, `make`, `cmake`). Git subcommand split (read-only auto-allowed, mutating refused). Python: `-c` refused, `-m` limited to `pytest`, `unittest`, `py_compile`, `compileall`, `pip`. `pip install` refused. npm: `test`, `list`, `view` safe; `install`, `init`, `publish` refused. 30s timeout (60s cap), ~500-token output cap.
- Deny lists (edit/write): `.git/`, `.env*`, `*secret*`, `*key*`, `id_rsa`, `id_ed25519`, `id_dsa`, `*.pem`, `credentials`, `password`, `token` — never written.
- Audit log: every tool call logged to `%LOCALAPPDATA%\PrivLLM\logs\harness_logs\{session_id}\tool_calls.jsonl` as content-free summary.

### Spawn Flags
- llama-server with `-c 16384 -t 24 -np 1 --no-reasoning-preserve --jinja`.

### Gotchas (from README)
- PRIVLLM_HOME, stale audit, split-GGUF, search exclusion, `-np 1` cache determinism, harness flags, bash refusal, resume syntax, edit_file refuses unread, write_file exists, pytest not in base Python, context full, Stop All before harness.

### Benchmarks
- Qwen4-35B-A3B: 100% quality, 99.7% cache hit, 692-token prefix, hard overflow error.

### Release History
- v0.1.0 through v0.5.0-harness-v4 (git tags exist).

---

## 4. Per-Run Working Artifacts (should live in `output/` or be gitignored)

These are runtime-generated, not stable reference material:

| Path | Description | Current Status |
|------|-------------|----------------|
| `bin/` | llama.cpp binaries (dev copy) | Gitignored |
| `models/` | GGUF model files (dev copy) | Gitignored |
| `logs/` | Runtime logs | Gitignored |
| `audit/` | Audit reports | Gitignored |
| `data/` | Dev-mode SQLite databases | Gitignored |
| `.supervisor_key` | API key (persists across restarts) | Gitignored |
| `supervisor/.pytest_cache/` | pytest cache | Gitignored |
| `supervisor/privllm_sup/__pycache__/` | Python bytecode | Gitignored |
| `supervisor/privllm_sup/manager.py.bak` | Backup file | Gitignored via `*.bak` |
| `frontend/node_modules/` | npm dependencies | Gitignored |
| `frontend/dist/` | Build output | Gitignored |
| `frontend/src-tauri/target/` | Rust build output | Gitignored |
| `frontend/src-tauri/gen/` | Tauri generated schemas | Gitignored |
| `frontend/src-tauri/binaries/` | Compiled sidecar exe | Gitignored |
| `frontend/src-tauri/resources/bin/` | Bundled binaries | Gitignored |
| `frontend/src-tauri/resources/sandbox-python/` | Bundled Python | Gitignored |

---

## 5. Ambiguous Files (flagged, not guessed)

| Path | Issue |
|------|-------|
| `frontend/README.md` | Could be Catalog (feeds AGENTS.md) or Factory (frontend-specific docs). Needs owner decision. |
| `supervisor/make_bad_model.py` | Test fixture generator. Could be Factory (stable test tool) or Product (generates test artifacts). Leaning Factory, but flagging. |
| `ICM_AUDIT_v1.md` | Previous audit draft. Classified as Dead, but if it contains unique analysis not in this audit, it may need preservation. Needs owner review. |

---

## Next Steps

1. **Owner approval required** before any migration.
2. Confirm ambiguous file classifications.
3. Confirm referrers for each file (especially `privllm-code.cmd` hardcoded path, PyInstaller spec paths, Tauri config paths).
4. Once approved, execute migration in stages: catalog → shared factory → output artifacts → archive dead files.

**No files have been moved, renamed, or deleted.**