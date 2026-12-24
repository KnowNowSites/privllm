# Supervisor Stage Contract

## Purpose

The supervisor is the Python FastAPI backend that manages the full PrivLLM lifecycle: model downloading, GGUF static auditing, llama-server process supervision, Windows Firewall containment, Job Object sandboxing, conversation storage, benchmark orchestration, and the agent harness tool system. It binds to `127.0.0.1:8079` and exposes an OpenAI-compatible API alongside admin endpoints.

## Entry Points

| File | Role |
|------|------|
| `supervisor/privllm_sup/app.py` | FastAPI application — all HTTP endpoints (~1100 lines) |
| `supervisor/run_supervisor.py` | Standalone launcher for development |
| `supervisor/privllm_sup/cli.py` | CLI entry point used by the PyInstaller build |

## Build

```bash
# From supervisor/ directory, using PyInstaller spec:
pyinstaller --clean --noconfirm --onefile --console privllm-supervisor.spec
```

Output: `dist/privllm-supervisor.exe`

## Test

```bash
# From supervisor/ directory, activate venv first:
.venv\Scripts\activate
pytest tests/
```

## Invariants

These must never be modified without owner approval:

- **Bearer auth** — every `/admin/*` and `/harness/*` request requires a valid Bearer token from `.supervisor_key`.
- **Containment** — `containment.py` (Windows Firewall rules) and `job_object.py` (Job Object sandbox) must remain active for all spawned `llama-server.exe` processes.
- **Harness security** — `harness_tools.py` enforces bash metachar rejection, first-token allowlists, git subcommand splitting, python/npm restrictions, 30s timeout, ~500-token output cap, edit_file unique-match, write_file refuses existing paths, and deny-listed file patterns.
- **Loopback binding** — API binds `127.0.0.1` only; never `0.0.0.0`.
- **Kill switch** — must terminate any violating process immediately.
Full invariant list also in `AGENTS.md` line 47 and `README.md` lines 274-307.

## Check

Run from `supervisor/` in the venv: `.venv\Scripts\Activate.ps1; pytest tests/` — expect `12 passed`.