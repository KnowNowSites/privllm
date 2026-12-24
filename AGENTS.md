# PrivLLM — Local LLM Supervisor with Seven-Layer Security

PrivLLM is a three-process local LLM system: a Tauri/React frontend, a Python FastAPI supervisor sidecar, and llama-server.exe from llama.cpp, all bound to loopback with firewall containment, Job Object sandboxing, and GGUF static audit.

## Navigation

| Document | Purpose |
|----------|---------|
| `README.md` | Architecture, API contract, security model, gotchas, benchmarks, release history |
| `supervisor/CONTEXT.md` | Stage contract for the Python backend (entry points, build, tests, invariants) |
| `frontend/CONTEXT.md` | Stage contract for the Tauri+React frontend (entry points, build, invariants) |
| `.agents/skills/icm-architect/SKILL.md` | ICM methodology reference for agent-driven file classification |
| `ICM_AUDIT.md` | Full file-by-file audit with classification, migration map, and stable references |

## Build

### Supervisor (Python backend)

```
pyinstaller --clean --noconfirm --onefile --console privllm-supervisor.spec
```

### Frontend (Tauri + React)

```
npm run tauri build -- --bundles nsis
```

### Tests

```
pytest
```

Run from the supervisor virtual environment. pytest is not available in base Python.

## Stable References

The following must **never** be modified without owner approval:

- **API contract** — OpenAI-compatible endpoints (`/v1/models`, `/v1/chat/completions`) and all `/admin/*` routes as documented in `README.md`.
- **Harness security invariants** — bash metachar rejection, first-token allowlist, git subcommand split, python/npm restrictions, edit_file/write_file deny lists, audit logging — all defined in `supervisor/privllm_sup/harness_tools.py`.
- **Containment layer** — Windows Firewall rules blocking `llama-server.exe` from external network access (`supervisor/privllm_sup/containment.py`).
- **Job Object layer** — Windows Job Object sandbox preventing child-process spawning (`supervisor/privllm_sup/job_object.py`).
- **Loopback binding** — API binds `127.0.0.1:8079` only; no external exposure.