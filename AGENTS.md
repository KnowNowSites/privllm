# PrivLLM — Local LLM Supervisor with Seven-Layer Security

PrivLLM is a three-process local LLM system: a Tauri/React frontend, a Python FastAPI supervisor sidecar, and llama-server.exe from llama.cpp, all bound to loopback with firewall containment, Job Object sandboxing, and GGUF static audit.

**Current state / next action:** see `STATUS.md` (authoritative, updated per task). `ICM_AUDIT.md` is a point-in-time audit.

## First-time setup (per clone)
git config core.hooksPath .githooks

The pre-commit hook blocks commits when `05_handoff/output/MANIFEST.json` is stale.
Fix: `cd supervisor; .\.venv\Scripts\python.exe ..\05_handoff\build_manifest.py`
then `git add 05_handoff/output/MANIFEST.json && git commit`.

After a fresh window answers `05_handoff/output/CONFORMANCE_TESTS.json`, run
`._handoffootstrap-check.ps1` — exit 0 = pass, 1 = fail, 2 = answers missing.

## Navigation

| Document | Purpose |
|----------|---------|
| `STATUS.md` | Current state, current stage, next action — read first for "where are we" |
| `README.md` | Architecture, API contract, seven security layers, harness tools, gotchas, benchmarks, release history |
| `supervisor/CONTEXT.md` | Stage contract for the Python backend (entry points, build, test, harness invariants) |
| `frontend/CONTEXT.md` | Stage contract for the Tauri+React frontend (entry points, build, check, invariants) |
| `.agents/skills/icm-architect/SKILL.md` | ICM methodology reference for agent-driven file classification |
| `05_handoff/CONTEXT.md` | Handoff stage: manifest, conformance tests, bootstrap protocol |
| `ICM_AUDIT.md` | Point-in-time file-by-file audit (2026-12-23) — classification, migration map, stable references |
| `_archive/` | Superseded files (old audits, frontend README) — not authoritative |
| `_tools/` | Driver scripts and task prompts — not product code |

## Build

### Supervisor (Python backend) — run from `supervisor/`
pyinstaller --clean --noconfirm --onefile --console privllm-supervisor.spec


### Frontend (Tauri + React) — run from `frontend/`
npm run tauri build -- --bundles nsis


### Tests — run from `supervisor/` in its venv
.venv\Scripts\Activate.ps1
pytest tests/

Expect: `12 passed`. pytest is not available in base Python.

## Runtime data

- Env var: `PRIVLLM_HOME`
- Default: `%LOCALAPPDATA%\PrivLLM\` (see `README.md` section "Runtime Layout": bin/, models/, sandbox-python/, data/, logs/, audit/, .supervisor_key)

## Stable References

The following must **never** be modified without owner approval:

- **Seven core security layers** — audit gate, firewall rule, Job Object sandbox, loopback binding, orphan cleanup, kill switch, audit trail — enumerated in `README.md` section "Security Model — Seven Layers".
- **API contract** — OpenAI-compatible endpoints (`/v1/models`, `/v1/chat/completions`) and all `/admin/*` routes as documented in `README.md`.
- **Harness security invariants** — full list in `supervisor/CONTEXT.md` §Invariants and `supervisor/privllm_sup/harness_tools.py`: bash metachar rejection + first-token allowlist + git subcommand split + python/npm restrictions; edit_file read-tracking + unique-match + `.bak`; write_file refuses existing; deny lists; audit logging; 30s timeout / ~500-token output cap. Constants: `MAX_TURNS = 64`, `HARNESS_CTX = 32768`, `MAX_RESULT_CHARS = 4000`. Tools (7): read_file, search, list_dir, edit_file, write_file, append_file, bash.
- **Containment layer** — Windows Firewall rules blocking `llama-server.exe` from external network access (`supervisor/privllm_sup/containment.py`).
- **Job Object layer** — Windows Job Object sandbox preventing child-process spawning (`supervisor/privllm_sup/job_object.py`).
- **Loopback binding** — API binds `127.0.0.1:8079` only; no external exposure.