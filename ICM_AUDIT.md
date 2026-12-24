# PrivLLM ICM Audit

**Date:** 2026-12-23  
**Mode:** Audit only — no files moved, renamed, or deleted.  
**Scope:** Entire `C:\Dev\privllm\` repository tree.
> **Status note (2026-12-24):** Point-in-time audit (2026-12-23). Current state is tracked in `STATUS.md`. Task 2/3 executed: `AGENTS.md` + `supervisor/CONTEXT.md` + `frontend/CONTEXT.md` created; superseded audits and `frontend/README.md` archived to `_archive/`; driver scripts moved to `_tools/`. The "Next step: Await approval" line at the bottom is superseded.

---

## 1. File-by-File Classification

Classification key:
- **Catalog** — identity/routing; feeds or becomes `AGENTS.md` or an index file.
- **Contract** — describes how a step works; becomes a `CONTEXT.md`.
- **Factory** — stable reference material (rules, schemas, templates, security invariants, build commands, API contracts).
- **Product** — run-specific artifact (logs, audits, build outputs, temp state).
- **Dead** — stale, duplicated, or superseded; propose `_archive/`, never delete.

### Root level

| Path | Role | Notes |
|------|------|-------|
| `README.md` | **Factory** | Primary stable reference: architecture, API, security model, gotchas, benchmarks, release history. Must be preserved verbatim. |
| `.gitignore` | **Factory** | Stable build/ignore rules. |
| `.supervisor_key` | **Product** | Runtime-generated API key. Already gitignored. |
| `privllm-code.cmd` | **Factory** | Stable CLI entry point. Hardcoded path `C:\Dev\privllm\supervisor` — see Ambiguous section. |
| `send_task01.py` | **Dead** | One-off test script with hardcoded session ID and paths. Not referenced by any other file. |
| `task01.txt` | **Dead** | Prompt file for `send_task01.py`. Not referenced by any other file. |
| `ICM_AUDIT_v1.md` | **Dead** | Prior audit artifact. Superseded by this file. |
| `ICM_AUDIT_v2.md` | **Dead** | Prior audit artifact. Superseded by this file. |

### `supervisor/` — Python backend

| Path | Role | Notes |
|------|------|-------|
| `supervisor/privllm_sup/__init__.py` | **Factory** | Package marker. |
| `supervisor/privllm_sup/app.py` | **Factory** | FastAPI endpoints (~1100 lines). Defines the API contract. |
| `supervisor/privllm_sup/manager.py` | **Factory** | Process supervisor + lifecycle (~500 lines). Core architecture. |
| `supervisor/privllm_sup/manager.py.bak` | **Dead** | Backup file. Already gitignored (`*.bak`). |
| `supervisor/privllm_sup/auditor.py` | **Factory** | GGUFStaticAuditor (SSTI scanner). Security layer. |
| `supervisor/privllm_sup/audit_store.py` | **Factory** | SHA-256 keyed report store. |
| `supervisor/privllm_sup/gguf_reader.py` | **Factory** | Minimal GGUF metadata parser. |
| `supervisor/privllm_sup/containment.py` | **Factory** | WindowsFirewallContainment. Security layer. |
| `supervisor/privllm_sup/job_object.py` | **Factory** | Windows Job Object wrapper (ctypes). Security layer. |
| `supervisor/privllm_sup/downloader.py` | **Factory** | HF URL downloader (magic-validated). |
| `supervisor/privllm_sup/orphan_cleanup.py` | **Factory** | Startup orphan detection. |
| `supervisor/privllm_sup/conversations.py` | **Factory** | SQLite conversation + harness_sessions store. |
| `supervisor/privllm_sup/bench_store.py` | **Factory** | SQLite benchmark store (perf + quality). |
| `supervisor/privllm_sup/bench_perf.py` | **Factory** | Performance test harness. |
| `supervisor/privllm_sup/bench_quality.py` | **Factory** | HumanEval + GSM8K runner. |
| `supervisor/privllm_sup/bench_sandbox.py` | **Factory** | Sandboxed Python execution. |
| `supervisor/privllm_sup/benchmarks.py` | **Factory** | Background orchestrator. |
| `supervisor/privllm_sup/data_humaneval.py` | **Factory** | HumanEval subset (5 problems). Stable test data. |
| `supervisor/privllm_sup/data_gsm8k.py` | **Factory** | GSM8K subset (10 problems). Stable test data. |
| `supervisor/privllm_sup/harness_tools.py` | **Factory** | Agent tools + allowlists. Security invariants. |
| `supervisor/privllm_sup/harness_agent.py` | **Factory** | HarnessSession, run_turn, compact. Core harness logic. |
| `supervisor/privllm_sup/harness_permissions.py` | **Factory** | Tool call audit log. Security invariants. |
| `supervisor/privllm_sup/cli.py` | **Factory** | Interactive REPL. |
| `supervisor/tests/__init__.py` | **Factory** | Test package marker. |
| `supervisor/tests/test_regression.py` | **Factory** | pytest regression suite. |
| `supervisor/requirements.txt` | **Factory** | Stable dependency list. |
| `supervisor/run_supervisor.py` | **Factory** | PyInstaller entry point. |
| `supervisor/privllm-supervisor.spec` | **Factory** | PyInstaller build spec. |
| `supervisor/make_bad_model.py` | **Factory** | Test fixture generator for bad models. |
| `supervisor/.pytest_cache/` | **Product** | pytest cache. Already gitignored. |

### `frontend/` — Tauri + React frontend

| Path | Role | Notes |
|------|------|-------|
| `frontend/package.json` | **Factory** | Stable dependency list + scripts. |
| `frontend/package-lock.json` | **Factory** | Lockfile. |
| `frontend/tsconfig.json` | **Factory** | TypeScript config. |
| `frontend/tsconfig.node.json` | **Factory** | TypeScript config. |
| `frontend/vite.config.ts` | **Factory** | Vite build config. |
| `frontend/index.html` | **Factory** | Entry HTML. |
| `frontend/README.md` | **Catalog** | Frontend-specific readme. Feeds into root AGENTS.md routing. |
| `frontend/.gitignore` | **Factory** | Frontend ignore rules. |
| `frontend/src/main.tsx` | **Factory** | React entry point. |
| `frontend/src/App.tsx` | **Factory** | Main UI (~950 lines, 4 tabs). |
| `frontend/src/HarnessChat.tsx` | **Factory** | Code tab component (~400 lines). |
| `frontend/src/api.ts` | **Factory** | SupervisorApi client. |
| `frontend/src/types.ts` | **Factory** | Shared interfaces. |
| `frontend/src/Modal.tsx` | **Factory** | Modal component. |
| `frontend/src/MarkdownMessage.tsx` | **Factory** | Markdown renderer component. |
| `frontend/src/App.css` | **Factory** | Styles. |
| `frontend/src/styles.css` | **Factory** | Styles. |
| `frontend/src/vite-env.d.ts` | **Factory** | Vite type declarations. |
| `frontend/src/assets/react.svg` | **Factory** | Asset. |
| `frontend/public/tauri.svg` | **Factory** | Asset. |
| `frontend/public/vite.svg` | **Factory** | Asset. |
| `frontend/src-tauri/tauri.conf.json` | **Factory** | Tauri config. |
| `frontend/src-tauri/Cargo.toml` | **Factory** | Rust dependency list. |
| `frontend/src-tauri/Cargo.lock` | **Factory** | Lockfile. |
| `frontend/src-tauri/build.rs` | **Factory** | Rust build script. |
| `frontend/src-tauri/app.manifest` | **Factory** | Windows app manifest. |
| `frontend/src-tauri/src/main.rs` | **Factory** | Rust entry point. |
| `frontend/src-tauri/src/lib.rs` | **Factory** | Rust library. |
| `frontend/src-tauri/capabilities/default.json` | **Factory** | Tauri capabilities. |
| `frontend/src-tauri/icons/` | **Factory** | App icons. |
| `frontend/src-tauri/resources/bin/` | **Product** | Bundled binaries (regenerated by build). |
| `frontend/src-tauri/resources/sandbox-python/` | **Product** | Bundled Python (regenerated by build). |
| `frontend/src-tauri/binaries/` | **Product** | Compiled sidecar exe. Already gitignored. |
| `frontend/src-tauri/gen/` | **Product** | Generated Tauri schemas. Already gitignored. |
| `frontend/.vscode/extensions.json` | **Factory** | Editor config. |

### `bin/` — llama.cpp binaries

| Path | Role | Notes |
|------|------|-------|
| `bin/` (all files) | **Product** | Dev copy of llama-server.exe + DLLs. Already gitignored. Regenerated by build. |

### `models/` — GGUF model files

| Path | Role | Notes |
|------|------|-------|
| `models/` (all files) | **Product** | Downloaded model files. Already gitignored. |

### `logs/` — Runtime logs

| Path | Role | Notes |
|------|------|-------|
| `logs/` (all files) | **Product** | Runtime logs. Already gitignored. |

### `audit/` — Audit reports

| Path | Role | Notes |
|------|------|-------|
| `audit/audits.json` | **Product** | Runtime audit state. Already gitignored. |

### `data/` — SQLite databases

| Path | Role | Notes |
|------|------|-------|
| `data/conversations.db` | **Product** | Dev-mode SQLite database. Already gitignored. |
| `data/benchmarks.db` | **Product** | Dev-mode SQLite database. Already gitignored. |

### `.agents/` — Agent skill definitions

| Path | Role | Notes |
|------|------|-------|
| `.agents/skills/icm-architect/SKILL.md` | **Factory** | ICM methodology reference. |

---

## 2. Proposed Migration Map

Grouped by ICM stage. No files are moved in this audit.

### Stage 0: Root catalog

| Current Path | Proposed ICM Path | Role |
|--------------|-------------------|------|
| `README.md` | `AGENTS.md` (root) | Catalog — becomes the entry file. Content split: routing table extracted, stable references preserved. |
| `.gitignore` | `.gitignore` (unchanged) | Factory — stays at root. |

### Stage 1: Shared factory references (`_shared/`)

| Current Path | Proposed ICM Path | Role |
|--------------|-------------------|------|
| `README.md` (security sections) | `_shared/security-invariants.md` | Factory — extracted stable security rules. |
| `README.md` (API sections) | `_shared/api-contract.md` | Factory — extracted API reference. |
| `README.md` (build sections) | `_shared/build-commands.md` | Factory — extracted build commands. |
| `README.md` (gotchas section) | `_shared/gotchas.md` | Factory — extracted gotchas. |
| `README.md` (benchmark results) | `_shared/benchmarks.md` | Factory — extracted benchmark data. |
| `README.md` (release history) | `_shared/release-history.md` | Factory — extracted release history. |
| `supervisor/requirements.txt` | `_shared/supervisor-requirements.txt` | Factory — dependency list. |
| `frontend/package.json` | `_shared/frontend-package.json` | Factory — dependency list. |

### Stage 2: Supervisor pipeline (`supervisor/`)

| Current Path | Proposed ICM Path | Role |
|--------------|-------------------|------|
| `supervisor/privllm_sup/` | `supervisor/privllm_sup/` (unchanged) | Factory — source code stays in place. |
| `supervisor/tests/` | `supervisor/tests/` (unchanged) | Factory — tests stay in place. |
| `supervisor/run_supervisor.py` | `supervisor/run_supervisor.py` (unchanged) | Factory — entry point. |
| `supervisor/privllm-supervisor.spec` | `supervisor/privllm-supervisor.spec` (unchanged) | Factory — build spec. |
| `supervisor/CONTEXT.md` | `supervisor/CONTEXT.md` (new) | Contract — describes supervisor stage. |

### Stage 3: Frontend pipeline (`frontend/`)

| Current Path | Proposed ICM Path | Role |
|--------------|-------------------|------|
| `frontend/src/` | `frontend/src/` (unchanged) | Factory — source code stays in place. |
| `frontend/src-tauri/` | `frontend/src-tauri/` (unchanged) | Factory — Rust/Tauri code stays in place. |
| `frontend/CONTEXT.md` | `frontend/CONTEXT.md` (new) | Contract — describes frontend stage. |

### Stage 4: Output / product artifacts

| Current Path | Proposed ICM Path | Role |
|--------------|-------------------|------|
| `bin/` | `bin/` (unchanged, gitignored) | Product — stays gitignored. |
| `models/` | `models/` (unchanged, gitignored) | Product — stays gitignored. |
| `logs/` | `logs/` (unchanged, gitignored) | Product — stays gitignored. |
| `audit/` | `audit/` (unchanged, gitignored) | Product — stays gitignored. |
| `data/` | `data/` (unchanged, gitignored) | Product — stays gitignored. |
| `.supervisor_key` | `.supervisor_key` (unchanged, gitignored) | Product — stays gitignored. |

### Stage 5: Archive dead files

| Current Path | Proposed ICM Path | Role |
|--------------|-------------------|------|
| `send_task01.py` | `_archive/send_task01.py` | Dead — one-off test script. |
| `task01.txt` | `_archive/task01.txt` | Dead — prompt for above. |
| `ICM_AUDIT_v1.md` | `_archive/ICM_AUDIT_v1.md` | Dead — superseded audit. |
| `ICM_AUDIT_v2.md` | `_archive/ICM_AUDIT_v2.md` | Dead — superseded audit. |
| `supervisor/privllm_sup/manager.py.bak` | `_archive/manager.py.bak` | Dead — backup file. |

---

## 3. Stable References (must be preserved verbatim)

These are the constraints, security invariants, build commands, API contracts, and architecture rules that must not be altered during migration:

### Architecture rules
- Three-process model: Tauri/React frontend (PrivLLM.exe), Python FastAPI supervisor sidecar (privllm-supervisor.exe), llama-server.exe from llama.cpp.
- Seven-layer security: audit gate, firewall rule, Job Object sandbox, loopback binding (127.0.0.1), kill switch, plus remaining layers.
- Runtime layout: `%LOCALAPPDATA%\PrivLLM\` (PRIVLLM_HOME env var).
- API binds `127.0.0.1:8079/v1/...`.

### Build commands
- PyInstaller: `--clean --noconfirm --onefile --console` for supervisor.
- Frontend: `npm run tauri build -- --bundles nsis`.

### API contracts
- OpenAI-compatible: `GET /v1/models`, `POST /v1/chat/completions`.
- Model management: `/admin/models`, `/admin/start/{id}`, `/admin/stop/{server_id}`, `/admin/stop-all`, `/admin/running`.
- Audit: `/admin/audit/{id}`, `/admin/audit/{id}?force=true`.
- Conversations: full CRUD at `/admin/conversations`.
- Benchmarks: `/admin/benchmarks/run`, `/admin/benchmarks/status/{task_id}`, `/admin/benchmarks/recent`, `/admin/benchmarks/results/{model_id}`, `/admin/benchmarks/leaderboard`, quality endpoints.
- Harness: `POST /harness/sessions`, `POST /harness/sessions/{id}/turn`, `POST /harness/sessions/{id}/resume`, `GET /harness/sessions`, `GET /harness/sessions/all`, `GET /harness/sessions/{id}/status`, `DELETE /harness/sessions/{id}`.
- Isolation: `/admin/isolation/status`, `/admin/isolation/setup`, `/admin/isolation/teardown`, `/admin/isolation/verify/{server_id}`.

### Security invariants (harness)
- bash metachar rejection: `;`, `|`, `&`, `` ` ``, `$`, `>`, `<`, `%`, `^`, `\n`, `\r` rejected outright.
- bash first-token allowlist: `git`, `pytest`, `python`, `npm`, `cargo`, `pip`, `ls`, `dir`, `head`, `tail`, `wc`, `file`, `find`, `grep`, `rg`, `pwd`, `make`, `cmake`.
- bash git subcommand split: read-only auto-allowed; mutating refused.
- bash python: `-c` refused; `-m` limited to `pytest`, `unittest`, `py_compile`, `compileall`, `pip`; `pip install` refused.
- bash npm: `test`, `list`, `view` safe; `install`, `init`, `publish` refused.
- bash 30s timeout (60s cap), ~500-token output cap.
- Tool set (7): read_file, search, list_dir, edit_file, write_file, append_file, bash.
- MAX_TURNS = 64; HARNESS_CTX = 32768; MAX_RESULT_CHARS = 4000.
- list_dir: path safety + _EXCLUDE_DIRS exclusions.
- append_file: never overwrites; read-tracking required; atomic write.
- edit_file: unique-match requirement, rejects if file unread this session, atomic write, `.bak` on first edit.
- write_file: refuses existing paths, atomic write.
- Deny lists (edit/write): `.git/`, `.env*`, `*secret*`, `*key*`, `id_rsa`, `id_ed25519`, `id_dsa`, `*.pem`, `credentials`, `password`, `token`.
- Audit log: every tool call logged to `%LOCALAPPDATA%\PrivLLM\logs\harness_logs\{session_id}\tool_calls.jsonl` as content-free summary.

### Security invariants (core) — seven layers (match README §Security)
1. Audit gate — GGUF static audit for SSTI/RCE markers in chat templates.
2. Firewall rule — Windows Firewall containment blocking `llama-server.exe` from external network.
3. Job Object sandbox — prevents child-process spawning.
4. Loopback binding — 127.0.0.1 only.
5. Orphan cleanup — startup scan eliminates stale processes.
6. Kill switch — terminates any non-loopback connection (polled every 1s).
7. Audit trail — `audit/audits.json` content-free execution log.

### Gotchas (from README)
- PRIVLLM_HOME, stale audit, split-GGUF, search exclusion, `-np 1` cache determinism, harness flags, bash refusal, resume syntax, edit_file refuses unread, write_file exists, pytest not in base Python, context full, Stop All before harness.

### Benchmarks (stable reference)
- Qwen4-35B-A3B: 100% quality, 99.7% cache hit, 692-token prefix, hard overflow error.

### Release history
- v0.1.0 through v0.5.0-harness-v4 (git tags exist).

---

## 4. Per-Run Working Artifacts

These should live in `output/` or be gitignored:

| Path | Current Status | Proposed Action |
|------|----------------|-----------------|
| `bin/` | Gitignored | Keep gitignored. |
| `models/` | Gitignored | Keep gitignored. |
| `logs/` | Gitignored | Keep gitignored. |
| `audit/` | Gitignored | Keep gitignored. |
| `data/` | Gitignored | Keep gitignored. |
| `.supervisor_key` | Gitignored | Keep gitignored. |
| `supervisor/.pytest_cache/` | Gitignored | Keep gitignored. |
| `supervisor/privllm_sup/__pycache__/` | Gitignored | Keep gitignored. |
| `frontend/node_modules/` | Gitignored | Keep gitignored. |
| `frontend/dist/` | Gitignored | Keep gitignored. |
| `frontend/src-tauri/target/` | Gitignored | Keep gitignored. |
| `frontend/src-tauri/gen/` | Gitignored | Keep gitignored. |
| `frontend/src-tauri/binaries/*.exe` | Gitignored | Keep gitignored. |
| `*.bak` | Gitignored | Keep gitignored. |

---

## 5. Ambiguous Files — Flagged, Not Guessed

| Path | Issue |
|------|-------|
| `privllm-code.cmd` | Contains hardcoded path `C:\Dev\privllm\supervisor`. This is a stable CLI entry point, but the hardcoded path makes it non-portable. Is this intended to be a dev-only script, or should it be parameterized? |
| `frontend/README.md` | Frontend-specific readme. Does it contain unique content not in root README, or is it redundant? Needs owner confirmation. |
| `supervisor/make_bad_model.py` | Test fixture generator. Is this used in CI or only manual testing? If only manual, could be moved to `_archive/` or a `_tools/` folder. |
| `.agents/skills/icm-architect/SKILL.md` | Agent skill definition. Is this part of the repo's stable reference material, or is it external tooling that should be gitignored? |
| `ICM_AUDIT_v1.md`, `ICM_AUDIT_v2.md` | Prior audit artifacts. Confirm these are truly superseded and can be archived. |
| `send_task01.py`, `task01.txt` | One-off test files. Confirm these are not needed for any workflow. |

---

## Summary

- **Total files classified:** ~90 files/directories.
- **Factory (stable reference):** ~60 files — source code, configs, tests, requirements.
- **Product (run artifacts):** ~15 files/directories — all already gitignored.
- **Dead:** ~6 files — one-off scripts, prior audits, backup files.
- **Ambiguous:** ~6 files — flagged for owner confirmation.

**Next step:** Await approval before any migration. No files have been moved, renamed, or deleted.