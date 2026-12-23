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
| `supervisor/make_bad_model.py` | **Dead** | Test fixture generator — no live referrers |
| `supervisor/privllm-supervisor.spec` | **Factory** | PyInstaller spec — stable build config |
| `supervisor/requirements.txt` | **Factory** | Python dependencies — stable |
| `supervisor/run_supervisor.py` | **Factory** | PyInstaller entry point — stable |
| `supervisor/.pytest_cache/` | **Product** | pytest cache (gitignored) |

### `frontend/` — Tauri + React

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
| `frontend/index.html` | **Factory** | HTML entry — stable |
| `frontend/package.json` | **Factory** | npm config — stable |
| `frontend/package-lock.json` | **Factory** | Lock file — stable |
| `frontend/tsconfig.json` | **Factory** | TS config — stable |
| `frontend/tsconfig.node.json` | **Factory** | TS config — stable |
| `frontend/vite.config.ts` | **Factory** | Vite config — stable |
| `frontend/README.md` | **Catalog** | Frontend-specific readme — feeds routing |
| `frontend/.gitignore` | **Factory** | Frontend gitignore — stable |
| `frontend/.vscode/extensions.json` | **Dead** | Editor config (gitignored at root) |
| `frontend/public/tauri.svg` | **Factory** | Asset — stable |
| `frontend/public/vite.svg` | **Factory** | Asset — stable |
| `frontend/src-tauri/src/lib.rs` | **Factory** | Tauri backend — stable |
| `frontend/src-tauri/src/main.rs` | **Factory** | Tauri entry — stable |
| `frontend/src-tauri/Cargo.toml` | **Factory** | Rust config — stable |
| `frontend/src-tauri/Cargo.lock` | **Factory** | Lock file — stable |
| `frontend/src-tauri/tauri.conf.json` | **Factory** | Tauri config — stable |
| `frontend/src-tauri/build.rs` | **Factory** | Build script — stable |
| `frontend/src-tauri/app.manifest` | **Factory** | Windows manifest — stable |
| `frontend/src-tauri/.gitignore` | **Factory** | Tauri gitignore — stable |
| `frontend/src-tauri/capabilities/default.json` | **Factory** | Tauri capabilities — stable |
| `frontend/src-tauri/icons/` | **Factory** | App icons — stable |
| `frontend/src-tauri/binaries/privllm-supervisor-x86_64-pc-windows-msvc.exe` | **Product** | Compiled sidecar (gitignored, regenerated by PyInstaller) |
| `frontend/src-tauri/gen/` | **Product** | Tauri generated schemas (gitignored) |
| `frontend/src-tauri/resources/bin/` | **Product** | Bundled runtime binaries (gitignored) |
| `frontend/src-tauri/resources/sandbox-python/` | **Product** | Bundled Python embed (gitignored) |

### `bin/` — llama.cpp binaries

| Path | Role | Notes |
|------|------|-------|
| `bin/` (all files) | **Product** | Dev copy of llama-server.exe + DLLs (gitignored) |

### `models/` — GGUF files

| Path | Role | Notes |
|------|------|-------|
| `models/` (all files) | **Product** | Downloaded model files (gitignored) |

### `logs/` — Runtime logs

| Path | Role | Notes |
|------|------|-------|
| `logs/` (all files) | **Product** | Runtime logs (gitignored) |

### `audit/` — Audit reports

| Path | Role | Notes |
|------|------|-------|
| `audit/audits.json` | **Product** | Runtime audit state (gitignored) |

### `data/` — Dev SQLite databases

| Path | Role | Notes |
|------|------|-------|
| `data/conversations.db` | **Product** | Dev-mode SQLite (gitignored) |
| `data/benchmarks.db` | **Product** | Dev-mode SQLite (gitignored) |

### `.agents/` — Skill definitions

| Path | Role | Notes |
|------|------|-------|
| `.agents/skills/icm-architect/SKILL.md` | **Factory** | ICM methodology reference — stable |

---

## 2. Proposed Migration Map

### Stage 0: Root Entry & Catalog

| Current Path | Proposed ICM Path | Role |
|---|---|---|
| `README.md` | `AGENTS.md` (root entry, <60 lines, routing only) | Catalog |
| `README.md` (content) | `_shared/README_FULL.md` | Factory |
| `.gitignore` | `.gitignore` (stays) | Factory |
| `privllm-code.cmd` | `privllm-code.cmd` (stays) | Factory |

### Stage 1: Shared Factory References (`_shared/`)

| Current Path | Proposed ICM Path | Role |
|---|---|---|
| `supervisor/privllm_sup/harness_tools.py` | `supervisor/privllm_sup/harness_tools.py` (stays) | Factory |
| `supervisor/privllm_sup/harness_agent.py` | `supervisor/privllm_sup/harness_agent.py` (stays) | Factory |
| `supervisor/privllm_sup/harness_permissions.py` | `supervisor/privllm_sup/harness_permissions.py` (stays) | Factory |
| `supervisor/privllm_sup/containment.py` | `supervisor/privllm_sup/containment.py` (stays) | Factory |
| `supervisor/privllm_sup/job_object.py` | `supervisor/privllm_sup/job_object.py` (stays) | Factory |
| `supervisor/privllm_sup/auditor.py` | `supervisor/privllm_sup/auditor.py` (stays) | Factory |
| `supervisor/privllm_sup/audit_store.py` | `supervisor/privllm_sup/audit_store.py` (stays) | Factory |
| `supervisor/privllm_sup/manager.py` | `supervisor/privllm_sup/manager.py` (stays) | Factory |
| `supervisor/privllm_sup/app.py` | `supervisor/privllm_sup/app.py` (stays) | Factory |
| `supervisor/privllm_sup/conversations.py` | `supervisor/privllm_sup/conversations.py` (stays) | Factory |
| `supervisor/privllm_sup/bench_*.py` | `supervisor/privllm_sup/bench_*.py` (stays) | Factory |
| `supervisor/privllm_sup/data_*.py` | `supervisor/privllm_sup/data_*.py` (stays) | Factory |
| `supervisor/privllm_sup/gguf_reader.py` | `supervisor/privllm_sup/gguf_reader.py` (stays) | Factory |
| `supervisor/privllm_sup/downloader.py` | `supervisor/privllm_sup/downloader.py` (stays) | Factory |
| `supervisor/privllm_sup/orphan_cleanup.py` | `supervisor/privllm_sup/orphan_cleanup.py` (stays) | Factory |
| `supervisor/privllm_sup/cli.py` | `supervisor/privllm_sup/cli.py` (stays) | Factory |
| `supervisor/tests/` | `supervisor/tests/` (stays) | Factory |
| `supervisor/requirements.txt` | `supervisor/requirements.txt` (stays) | Factory |
| `supervisor/privllm-supervisor.spec` | `supervisor/privllm-supervisor.spec` (stays) | Factory |
| `supervisor/run_supervisor.py` | `supervisor/run_supervisor.py` (stays) | Factory |
| `frontend/src/` (all source) | `frontend/src/` (stays) | Factory |
| `frontend/src-tauri/` (config + source) | `frontend/src-tauri/` (stays) | Factory |
| `frontend/package.json` | `frontend/package.json` (stays) | Factory |
| `frontend/vite.config.ts` | `frontend/vite.config.ts` (stays) | Factory |
| `frontend/tsconfig*.json` | `frontend/tsconfig*.json` (stays) | Factory |
| `frontend/index.html` | `frontend/index.html` (stays) | Factory |

### Stage 2: Contracts (`CONTEXT.md` per working folder)

| Proposed Path | Content |
|---|---|
| `supervisor/CONTEXT.md` | Supervisor stage contract: inputs (models/, bin/), process (FastAPI sidecar), outputs (API on 127.0.0.1:8079), check (pytest regression suite) |
| `frontend/CONTEXT.md` | Frontend stage contract: inputs (supervisor API), process (Tauri build), outputs (PrivLLM.exe installer), check (npm run tauri build) |
| `_shared/CONTEXT.md` | Factory reference index: security invariants, API contracts, build commands, architecture rules |

### Stage 3: Product / Output (gitignored or in `output/`)

| Current Path | Proposed ICM Path | Role |
|---|---|---|
| `bin/` | `bin/` (stays, gitignored) | Product |
| `models/` | `models/` (stays, gitignored) | Product |
| `logs/` | `logs/` (stays, gitignored) | Product |
| `audit/` | `audit/` (stays, gitignored) | Product |
| `data/` | `data/` (stays, gitignored) | Product |
| `.supervisor_key` | `.supervisor_key` (stays, gitignored) | Product |
| `frontend/src-tauri/binaries/*.exe` | stays (gitignored) | Product |
| `frontend/src-tauri/gen/` | stays (gitignored) | Product |
| `frontend/src-tauri/resources/` | stays (gitignored) | Product |
| `supervisor/.pytest_cache/` | stays (gitignored) | Product |

### Stage 4: Dead → `_archive/`

| Current Path | Proposed ICM Path | Reason |
|---|---|---|
| `send_task01.py` | `_archive/send_task01.py` | Ad-hoc test script, no referrers |
| `task01.txt` | `_archive/task01.txt` | Ad-hoc test input, no referrers |
| `supervisor/privllm_sup/manager.py.bak` | `_archive/manager.py.bak` | Backup, superseded |
| `supervisor/make_bad_model.py` | `_archive/make_bad_model.py` | Test fixture generator, no live referrers |
| `frontend/.vscode/extensions.json` | `_archive/extensions.json` | Editor config, gitignored |

---

## 3. Stable References (must be preserved verbatim)

These are the constraints, invariants, and contracts that define the system and must not be altered during migration:

### Security Invariants (7-Layer Model)
1. **Audit gate** — models must pass GGUFStaticAuditor before spawn
2. **Firewall rule** — Windows Firewall blocks llama-server.exe from external network
3. **Job Object sandbox** — prevents child-process spawning
4. **Loopback binding** — API binds 127.0.0.1 only (port 8079)
5. **Kill switch** — terminates any violating process
6. **Bearer auth** — all endpoints except /health require Authorization header
7. **Telemetry monitoring** — real-time network I/O monitoring per process

### Harness Security Invariants
8. **bash metachar rejection** — `;`, `|`, `&`, `` ` ``, `$`, `>`, `<`, `%`, `^`, `\n`, `\r` rejected outright
9. **bash first-token allowlist** — only approved executables may run
10. **bash subcommand checks** — git read-only auto-allowed; mutating refused
11. **edit_file read-tracking** — file must have been read in session before edit
12. **edit_file unique-match** — old_str must match exactly once
13. **write_file refuses existing** — model must use edit_file for existing files
14. **Deny lists** — `.git/`, `.env*`, `*secret*`, `*key*`, `id_rsa`, `id_ed25519`, `id_dsa`, `*.pem`, `credentials`, `password`, `token` — never written
15. **Atomic writes** — temp+rename for edit_file and write_file
16. **Audit log** — content-free summary only (no file content or prompt text logged)
17. **Path safety** — traversal blocked, must be inside working_dir, symlink escape blocked
18. **Size caps** — read_file 1 MB, search 50 matches + 5000 files, bash ~500 tokens

### Architecture Rules
19. **Three-process model** — Tauri/React frontend → Python FastAPI supervisor → llama-server.exe
20. **PRIVLLM_HOME** — runtime layout at `%LOCALAPPDATA%\PrivLLM\` (env var override)
21. **API binds 127.0.0.1:8079/v1/...** — OpenAI-compatible
22. **Spawn flags** — llama-server with `-c 16384 -t 24 -np 1 --no-reasoning-preserve --jinja`
23. **MAX_TURNS=12** — harness agent loop limit
24. **Compaction** — supported for context management

### Build Commands
25. **Supervisor build** — `PyInstaller --clean --noconfirm --onefile --console`
26. **Frontend build** — `npm run tauri build -- --bundles nsis`
27. **Tests** — `pytest` (not in base Python; requires venv)

### API Contracts
28. **OpenAI-compatible** — `GET /v1/models`, `POST /v1/chat/completions` (stream: true)
29. **Model management** — `/admin/models`, `/admin/start/{id}`, `/admin/stop/{server_id}`, `/admin/stop-all`, `/admin/running`
30. **Audit** — `GET /admin/audit/{id}`, `POST /admin/audit/{id}?force=true`
31. **Conversations** — full CRUD at `/admin/conversations`
32. **Benchmarks** — `/admin/benchmarks/run`, `/admin/benchmarks/status/{task_id}`, `/admin/benchmarks/recent`, `/admin/benchmarks/results/{model_id}`, `/admin/benchmarks/leaderboard`, quality endpoints
33. **Harness** — `POST /harness/sessions`, `POST /harness/sessions/{id}/turn`, `POST /harness/sessions/{id}/resume`, `GET /harness/sessions`, `GET /harness/sessions/all`, `GET /harness/sessions/{id}/status`, `DELETE /harness/sessions/{id}`
34. **Isolation** — `/admin/isolation/status`, `/admin/isolation/setup`, `/admin/isolation/teardown`, `/admin/isolation/verify/{server_id}`

### Gotchas (from README — stable reference)
35. PRIVLLM_HOME env var controls base dir
36. Stale audit — freshness check via SHA-256
37. Split-GGUF — `-00001-of-00003.gguf` pattern, all parts required
38. Search exclusion — `_EXCLUDE_DIRS` prevents scanning 5000+ dep files
39. `-np 1` — cache determinism (no parallel slots)
40. Harness flags — `--no-reasoning-preserve --jinja` required
41. Bash refusal — metachar rejection is the whole safety guarantee
42. Resume syntax — `resume <session_id>` in CLI
43. edit_file refuses unread — read-tracking enforced in code
44. write_file exists — refuses if path already exists
45. pytest not in base Python — requires venv activation
46. Context full — hard overflow error when context exceeded
47. Stop All before harness — prevents port conflicts

### Benchmarks (stable reference)
48. Qwen4-35B-A3B: 100% quality, 99.7% cache hit, 692-token prefix, hard overflow error

### Release History
49. v0.1.0 through v0.5.0-harness-v4 (git tags exist)

---

## 4. Per-Run Working Artifacts (output/ or gitignored)

These are generated at runtime and should live in `output/` or remain gitignored:

| Path | Type | Current Status |
|------|------|----------------|
| `bin/` | llama.cpp binaries (dev copy) | Gitignored |
| `models/` | Downloaded .gguf files | Gitignored |
| `logs/` | Runtime logs | Gitignored |
| `audit/audits.json` | Audit report state | Gitignored |
| `data/conversations.db` | Dev SQLite | Gitignored |
| `data/benchmarks.db` | Dev SQLite | Gitignored |
| `.supervisor_key` | Generated API key | Gitignored |
| `supervisor/.pytest_cache/` | pytest cache | Gitignored |
| `supervisor/build/` | PyInstaller build dir | Gitignored |
| `supervisor/dist/` | PyInstaller output | Gitignored |
| `supervisor/.venv/` | Python venv | Gitignored |
| `supervisor/privllm_sup/__pycache__/` | Python bytecode | Gitignored |
| `frontend/node_modules/` | npm dependencies | Gitignored |
| `frontend/dist/` | Frontend build output | Gitignored |
| `frontend/src-tauri/target/` | Rust build output | Gitignored |
| `frontend/src-tauri/gen/` | Tauri generated | Gitignored |
| `frontend/src-tauri/binaries/*.exe` | Compiled sidecar | Gitignored |
| `frontend/src-tauri/resources/bin/` | Bundled binaries | Gitignored |
| `frontend/src-tauri/resources/sandbox-python/` | Bundled Python | Gitignored |
| `*.bak` | Harness edit backups | Gitignored |
| `__pycache__/` | Python bytecode | Gitignored |
| `*.pyc` | Python bytecode | Gitignored |

**Note:** All of these are already correctly gitignored. No migration needed — they stay in place.

---

## 5. Ambiguous Files (flagged, not guessed)

| Path | Ambiguity | Question for Owner |
|------|-----------|-------------------|
| `send_task01.py` | Appears to be an ad-hoc test script. Could be a one-off or a reusable test harness. | Is this still needed? Is it referenced by any external process or scheduled job? |
| `task01.txt` | Appears to be test input for send_task01.py. | Same question — is this paired with send_task01.py and still in use? |
| `supervisor/make_bad_model.py` | Test fixture generator. Could be used by test_regression.py or by manual testing. | Is this imported or called by any test? Or is it purely manual? |
| `frontend/README.md` | Frontend-specific readme. Could be catalog (routing) or factory (reference). | Does this contain unique information not in the root README, or is it redundant? |
| `.agents/skills/icm-architect/SKILL.md` | This is the ICM methodology skill file. It's a factory reference for the migration itself, but lives inside the repo. | Should this stay in the repo as a development tool, or is it external tooling that happens to be checked in? |
| `supervisor/privllm_sup/manager.py.bak` | Gitignored via `*.bak`. Could be a safety backup or a stale artifact. | Is this needed for any rollback scenario, or is it safe to archive? |

---

## Summary

- **Total files classified:** ~89 (including directories)
- **Factory (stable reference):** ~65 files — the bulk of the repo is stable source code
- **Product (run artifacts):** ~15 paths — all correctly gitignored
- **Catalog:** 2 files (README.md → becomes AGENTS.md, frontend/README.md)
- **Contract:** 3 new CONTEXT.md files to create
- **Dead:** 5 files proposed for `_archive/`
- **Ambiguous:** 6 files flagged for owner decision

**Key observation:** This repo is already well-structured for ICM. The source code is stable factory material. The main ICM work is:
1. Extract a routing-only `AGENTS.md` from README.md
2. Add `CONTEXT.md` contracts to `supervisor/` and `frontend/`
3. Archive 5 dead files
4. No moves of source code needed — the existing structure already separates factory from product via gitignore

---

**Status:** AUDIT COMPLETE — awaiting approval before any migration.