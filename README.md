# PrivLLM

A privacy-first, local-first LLM desktop platform for Windows. Runs models
entirely on your hardware with byte-level telemetry, a firewall-enforced
network boundary, and a process-level kill switch. No cloud, no telemetry,
no hidden egress.

Built as an alternative to LM Studio and Ollama with a stronger security
model and full source visibility. Includes **LIQE** — an automated hardware-
aware model qualification engine — and a **local coding agent** (harness)
built on Qwen4-35B-A3B with native desktop UI, CLI, and session persistence.

---

## What This Is

- **Self-contained Windows installer** (`PrivLLM_0.1.0_x64-setup.exe`, ~45.9 MB)
- **CPU-first inference** via `llama.cpp` (i7-14700K: 17 tok/s on Qwen2.5-7B,
  34.7 tok/s on Qwen4-35B-A3B MoE; 100.89 tok/s pp8192)
- **Static model auditor** that scans GGUF chat templates for SSTI / RCE markers
- **Windows Firewall containment** blocking `llama-server.exe` from external network
- **Windows Job Object sandbox** preventing child-process spawning
- **Real-time telemetry** with a kill switch that terminates any violating process
- **Hugging Face model browser** (split-GGUF aware, mmproj-filtered)
- **Multi-conversation history** persisted in SQLite with auto-titles
- **LIQE v0.4** — performance + quality qualification (HumanEval, GSM8K) with
  SHA-256 reproducibility and per-problem breakdown
- **Per-model lifecycle** — start/stop individual models, run several in parallel
- **Harness (local coding agent)** — 7 tools (read_file, search, list_dir, edit_file,
  write_file, append_file, bash) with read-tracking, unique-match edits, atomic writes,
  bash metachar rejection, elastic context, auto-continue, session persistence,
  compaction, CLI, and a native **Code** tab in the desktop app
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
| **v0.5.0-harness-v1** | edit_file + write_file + read-tracking + audit log |
| **v0.5.0-harness-v2** | bash tool with metachar rejection + allowlist |
| **v0.5.0-harness-v3** | Session persistence + compaction + CLI |
| **v0.5.0-harness-v4** | Native desktop UI (Code tab) |
| **v0.5.0-harness-v5** | Reliability: probe_server_ctx, elastic context (8K→32K), auto-continue, write deadline, list_dir+append_file, MAX_TURNS=64, MAX_RESULT_CHARS=4000 |
| **v0.5.0-harness-v6** | ICM contracts: AGENTS.md, supervisor/CONTEXT.md, frontend/CONTEXT.md; superseded audits archived |
| **v0.5.0-harness-v7** | Driver scripts → `_tools/`; argv-driven |

Post-v7 (untagged): ICM handoff infrastructure — `STATUS.md`, `ICM_AUDIT.md`,
`05_handoff/` (manifest, conformance tests, gate, bootstrap-check.ps1),
`.githooks/` pre-commit guard, `.agents/skills/icm-architect/`.

---

## Architecture

```
Tauri + React (PrivLLM.exe, runs as admin)
        │
        │ HTTP on 127.0.0.1:8079 (Bearer auth)
        ▼
PyInstaller sidecar (privllm-supervisor.exe, FastAPI)
        │
        │ Spawns and manages (one per model or harness session)
        ▼
llama-server.exe (llama.cpp) — firewalled, job-sandboxed, telemetry-monitored
```

Three processes, one installer. The supervisor is a child of Tauri; the model
server is a child of the supervisor. Closing the app kills all three. Multiple
models can run simultaneously on separate ports (8100+).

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
├── AGENTS.md                 Routing map for a memoryless agent
├── STATUS.md                 Canonical current state (edit after each task)
├── ICM_AUDIT.md              Point-in-time file audit (2026-12-23)
├── .githooks/                Pre-commit guard: blocks stale manifest
├── .agents/skills/           Agent skill definitions (icm-architect)
├── 05_handoff/               Handoff stage (manifest, conformance tests, gate)
├── _archive/                 Superseded files (old audits, frontend README)
├── _tools/                   Driver scripts and task prompts
├── bin/                      llama-server.exe + DLLs (dev copy)
├── models/                   .gguf files (dev copy)
├── logs/, audit/             Runtime state
├── .supervisor_key           API key (persists across restarts)
├── privllm-code.cmd          CLI wrapper (calls venv python -m privllm_sup.cli)
├── supervisor/               Python backend
│   ├── CONTEXT.md            Stage contract (entry points, build, check, invariants)
│   ├── privllm_sup/
│   │   ├── app.py            FastAPI endpoints (~1100 lines)
│   │   ├── manager.py        Process supervisor + lifecycle (~500 lines)
│   │   ├── auditor.py        GGUFStaticAuditor (SSTI scanner)
│   │   ├── audit_store.py    SHA-256 keyed report store
│   │   ├── gguf_reader.py    Minimal GGUF metadata parser
│   │   ├── containment.py    WindowsFirewallContainment
│   │   ├── job_object.py     Windows Job Object wrapper (ctypes)
│   │   ├── downloader.py     HF URL downloader (magic-validated)
│   │   ├── orphan_cleanup.py Startup orphan detection
│   │   ├── conversations.py  SQLite conversation + harness_sessions store
│   │   ├── bench_store.py    SQLite benchmark store (perf + quality)
│   │   ├── bench_perf.py     Performance test harness
│   │   ├── bench_quality.py  HumanEval + GSM8K runner
│   │   ├── bench_sandbox.py  Sandboxed Python execution
│   │   ├── benchmarks.py     Background orchestrator
│   │   ├── data_humaneval.py HumanEval subset (5 problems)
│   │   ├── data_gsm8k.py     GSM8K subset (10 problems)
│   │   ├── harness_tools.py  Agent tools + allowlists
│   │   ├── harness_agent.py  HarnessSession, run_turn, compact
│   │   ├── harness_permissions.py  Tool call audit log
│   │   └── cli.py            Interactive REPL (python -m privllm_sup.cli)
│   ├── tests/                pytest regression suite (12 tests)
│   ├── make_bad_model.py     Test fixture generator for bad models
│   ├── requirements.txt
│   ├── run_supervisor.py     PyInstaller entry point
│   ├── privllm-supervisor.spec  PyInstaller build spec (tracked)
│   └── dist/                 Compiled privllm-supervisor.exe
└── frontend/                 Tauri + React frontend
    ├── CONTEXT.md            Stage contract (entry points, build, check, invariants)
    ├── src/
    │   ├── App.tsx           Main UI (~950 lines, 4 tabs)
    │   ├── HarnessChat.tsx   Code tab component (~400 lines)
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

# Git hooks (per clone — config lives in .git/config, not versioned)
cd C:\Dev\privllm
git config core.hooksPath .githooks
```

### Two-stage build

**Stage 1 — Python sidecar (only if you edited Python code)**

```powershell
cd C:\Dev\privllm\supervisor
Remove-Item -Recurse -Force .\build, .\dist -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force .\privllm_sup\__pycache__ -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force "$env:LOCALAPPDATA\pyinstaller" -ErrorAction SilentlyContinue
.\.venv\Scripts\Activate.ps1
python -m py_compile privllm_sup\manager.py
python -m py_compile privllm_sup\app.py

# Primary build (uses the tracked privllm-supervisor.spec)
pyinstaller --clean --noconfirm --onefile --console privllm-supervisor.spec

# Only if the spec is missing or you added a hidden import, regenerate it first:
# pyinstaller --clean --noconfirm --onefile --console --name privllm-supervisor --paths . --collect-all privllm_sup --hidden-import privllm_sup.bench_store --hidden-import privllm_sup.bench_perf --hidden-import privllm_sup.bench_quality --hidden-import privllm_sup.bench_sandbox --hidden-import privllm_sup.benchmarks --hidden-import privllm_sup.data_humaneval --hidden-import privllm_sup.data_gsm8k --collect-all fastapi --collect-all uvicorn --collect-all httpx --collect-all psutil run_supervisor.py
```

**Stage 2 — Tauri installer (always run after Stage 1, or after any frontend/Rust change)**

```powershell
Copy-Item "C:\Dev\privllm\supervisor\dist\privllm-supervisor.exe" -Destination "C:\Dev\privllm\frontend\src-tauri\binaries\privllm-supervisor-x86_64-pc-windows-msvc.exe" -Force
cd C:\Dev\privllm\frontend
npm run tauri build -- --bundles nsis
```

Installer output: `frontend\src-tauri\target\release\bundle\nsis\PrivLLM_0.1.0_x64-setup.exe`
(~45.9 MiB — includes bundled sandbox-python)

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
│   ├── conversations.db   SQLite conversation + harness_sessions history
│   └── benchmarks.db      SQLite perf + quality benchmark results
├── logs\
│   ├── sidecar_boot.log   Full Python stdout/stderr
│   ├── server-*.log
│   └── harness_logs\{session_id}\tool_calls.jsonl  (content-free audit)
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

### Harness tool safety (for the coding agent)

The agent runs 7 tools against a working directory. Each tool has hard constraints
enforced in `harness_tools.py` — not in the prompt. The model is told the rules,
but the code enforces them regardless.

**`read_file(path, offset?, limit?)`** — 200-line default, 1 MB size cap, path
traversal blocked (must be inside working_dir), directory rejection, symlink
escape blocked via realpath.

**`search(pattern, path?, glob?)`** — pure Python (no `rg` dependency). Excludes
`.venv`, `.git`, `node_modules`, `__pycache__`, `target`, `build`, `dist` — without
these, a broad search would scan 5000+ dependency files before finding real code.
Caps at 50 matches + 5000 files scanned.

**`edit_file(path, old_str, new_str)`** — requires `old_str` to match **exactly
once**; 0 or >1 matches → error, model must re-read. **Read-tracking** — the file
must have been read in this session (`HarnessSession.read_paths` set). Atomic
write via temp+rename. First edit creates `.bak` backup.

**`write_file(path, content)`** — refuses if path exists (model must use
`edit_file` for existing files). Atomic write.

**`bash(command, timeout_ms?)`** — the highest-risk tool. Constraints:

- **Metachar rejection** — `;`, `|`, `&`, `` ` ``, `$`, `>`, `<`, `%`, `^`,
  `\n`, `\r` rejected outright. One command per call, no chaining/pipes/redirects.
- **First-token allowlist** — `git`, `pytest`, `python`, `npm`, `cargo`, `pip`,
  `ls`, `dir`, `head`, `tail`, `wc`, `file`, `find`, `grep`, `rg`, `pwd`, `make`,
  `cmake`. Anything else → refused.
- **Git subcommand split** — read-only auto-allowed (`status`, `diff`, `log`,
  `show`, `branch`, `rev-parse`, `blame`, etc.); mutating refused (`commit`,
  `push`, `reset`, `checkout`, `clean`, `rebase`, etc.)
- **Python**: `-c` refused (arbitrary code execution). `-m` limited to
  `pytest`, `unittest`, `py_compile`, `compileall`, `pip`. `pip install` refused.
- **npm**: `test`, `list`, `view` safe; `install`, `init`, `publish` refused.
- **30s timeout** (60s cap), **~500-token output cap**.

**`list_dir(path?, depth?)`** — directory listing under `working_dir`. Path safety
and exclusion rules same as `search` (`_EXCLUDE_DIRS`: `.venv .git node_modules
__pycache__ target build dist`). Max 250 entries, depth 3.

**`append_file(path, content)`** — appends to the end of an existing file; never
overwrites. Same read-tracking rule as `edit_file` (must have read the file this
session). Atomic write.

**Deny lists (edit/write):** `.git/`, `.env*`, `*secret*`, `*key*`, `id_rsa`,
`id_ed25519`, `id_dsa`, `*.pem`, `credentials`, `password`, `token` — never written.

**Audit log:** every tool call is logged to
`%LOCALAPPDATA%\PrivLLM\logs\harness_logs\{session_id}\tool_calls.jsonl` as a
**content-free summary** (path, offset/limit, arg lengths — never file content or
prompt text). Enables debugging without creating a new leak surface.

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
- System prompt + tool schemas + user message was **692 prompt tokens at 5 tools**
  (grows with each added tool; now 7 tools — see STATUS.md for the latest measured
  value)
- Overflow → **hard 400 error** (`exceed_context_size_error`) — no silent degradation
- Harness config: `-c 32768 -t 24 -ngl 0 -np 1 --jinja --no-reasoning-preserve`

---

## Multi-Conversation History

Each conversation is a row in `%LOCALAPPDATA%\PrivLLM\data\conversations.db`:
- UUID primary key, auto-titled from the first user message
- Messages stored with role + content + timestamp
- Survives app restart (loaded back into the UI on launch)
- Delete removes the conversation + messages via CASCADE

---

## Harness — Local Coding Agent (v0.5.0-harness-v7)

A Claude Code-style agent loop on top of Qwen4-35B-A3B with native desktop
UI, CLI, session persistence, elastic context, and compaction. All 7 tools are
operational with full allowlist safety.

### UI (Code tab in the desktop app)

Fourth sidebar tab next to Chats / Models / Benchmarks:

- **Session list** — active + historical (auto-refreshed every 5s)
- **New Session** modal — model picker + working directory input
- **Chat panel** — user messages, tool call rows (`⚙ name(args)` → `✓`/`✗`
  collapsible result preview), assistant responses
- **Session header** — model, turns used, context usage (`X.XK / server_ctx ctx`,
  elastic), Compact / Close / back buttons
- **Loading state** — "⏳ Running... (Xs elapsed)" during multi-turn loops
- **Resume** — click a historical session → spawns llama-server (~30s) → full
  message history restored from DB

### CLI (headless or scripting)

```powershell
# From supervisor/ with venv active, or via privllm-code.cmd from C:\Dev\privllm
python -m privllm_sup.cli                          # new session in cwd
python -m privllm_sup.cli --model Qwen4-35B-A3B-UD-Q4_K_M --dir C:/Dev/privllm
python -m privllm_sup.cli resume <session_id>      # resume from DB
python -m privllm_sup.cli <session_id>             # bare-id form also works
```

Slash commands:

```
/help       list commands
/status     session stats (id, model, turns, context, read_paths)
/compact    summarize oldest turns → reduce context
/tools      list available tools (read_file search list_dir edit_file write_file append_file bash)
/model      show current model
/quit       exit (also /exit, /q)
```

### Session state

- `messages` — conversation history (system + user + assistant + tool results)
- `read_paths` — files read this session; required before `edit_file` on any file
- `turns_used` — total LLM round-trips across session lifetime
- `last_prompt_tokens` — cache_n + prompt_n from the most recent turn
- `total_prompt_tokens` — cumulative prompt tokens processed
- `server_ctx` — the running llama-server's `-c` value (probed from `/props` at
  create/resume)
- `context_limit` — elastic; starts at 8192, doubles on demand up to `server_ctx`

### Elastic context and compaction

`context_limit` starts at 8192 tokens and grows 2× on demand (8192 → 16384 →
32768) up to `server_ctx` — the running llama-server's `-c` (default 32768).
When a turn would exceed the current `context_limit`, the session compacts
first, so context never silently truncates.

`POST /harness/sessions/{id}/compact` sends the oldest messages to the model
with a summarization prompt, replaces them with a compact summary, keeps the
last 4 messages verbatim, resets `last_prompt_tokens` to 0. Persists the
compacted state to the DB.

### Persistence

`conversations.db` has a `harness_sessions` table:

```sql
CREATE TABLE harness_sessions (
    session_id TEXT PRIMARY KEY,
    model_id TEXT NOT NULL,
    working_dir TEXT NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    messages_json TEXT NOT NULL,
    read_paths_json TEXT NOT NULL,
    turns_used INTEGER NOT NULL,
    last_prompt_tokens INTEGER NOT NULL DEFAULT 0
);
```

Every turn calls `save_fn` — the session is persisted after each response.
Sessions survive sidecar restarts; `GET /harness/sessions/all` lists both
in-memory active sessions and DB historical ones.

### Design constraints (measured, not guessed)

- **Frozen prefix**: system prompt + 7 tool schemas — the prefix token count is
  measured per session and logged with each response (`prompt_tokens`). Prior
  measurement at 5 tools was 692 tokens; the count grows with each added tool.
- **Conversation space**: ~31,500–32,000 tokens at `-c 32768`
- **Warm turn**: 600 prefill @ 92.46 tok/s (6.5s) + 300 gen @ 18.55 tok/s (16.2s) ≈ 23s
- **Tool-call turn**: ~10s (40–80 token generation)
- **Compaction trigger**: at the elastic `context_limit` ceiling (starts 8192,
  ×2 → up to `server_ctx`)
- **Auto-continue**: `finish_reason=length` triggers up to `MAX_AUTO_CONTINUATIONS=3`
  continuations; truncated tool-call arguments are handled without execution
- **Write deadline**: `WRITE_DEADLINE=20` — after 20 read-class calls with 0
  writes, read tools are refused for the remainder of the turn
- **max_tokens per call**: `min(server_ctx - 2048, MAX_RESPONSE_TOKENS)`
- **Max turns per request**: 64 (`MAX_TURNS` guard)
- **`-np 1`** required for deterministic cache hit (single slot)
- **`--no-reasoning-preserve`** required (prevents thinking-token accumulation)
- **`enable_thinking: false`** per request for interactive turns

### Verified end-to-end (Task 37 tests)

```
Create session (Qwen4) → 30s llama load →
User: "Use the bash tool to run git status" →
  ⚙ bash(command="git status") ✓
  [2 turns, 22.7s, ctx+1408]
  Assistant reports 4 modified + 2 untracked files →
  /compact → 29 → 7 messages (~250 summary tokens) →
  /quit → sidecar restart → resume <id> →
  full history restored from DB →
  Model remembers previous git status without re-running
```

### Roadmap (post-v7)

- **Streaming** — SSE endpoint on `/turn` so tokens appear as generated (~2s TTFT
  perceived instead of ~20s block). Task 38.
- **Permission prompts** — modal for `bash` (mutating) and `write_file`.
  Currently allowlist auto-allows safe commands and refuses dangerous ones. Task 39.
- **Diff view** — visual old→new diff for `edit_file` tool calls. Task 40.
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

### Harness
- `POST /harness/sessions?model_id=&working_dir=` — spawn harness server, return `session_id` + `port`
- `GET /harness/sessions/all` — active + historical lists
- `GET /harness/sessions/{id}/status` — stats (turns, messages, context, read_paths)
- `GET /harness/sessions/{id}/messages` — display-formatted history (drops system/tool, folds results into tool_calls)
- `POST /harness/sessions/{id}/turn?message=` — run agent loop on one user message
- `POST /harness/sessions/{id}/compact` — LLM summarization of oldest turns
- `POST /harness/sessions/{id}/resume` — reload from DB, respawn llama-server (~30s)
- `DELETE /harness/sessions/{id}` — stop llama-server (DB row kept for historical)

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

### bash tool refuses a legitimate command
Metachar rejection (`; | & \` \$ > < % ^`) blocks anything with pipes or
chaining. Use command flags instead — e.g. `git log -20` not `git log | head -20`,
`pytest -q` not `pytest && echo done`. Allowed executables: git (read-only),
pytest, python (-m pytest), npm test/build/lint, cargo test/build, ls/dir/head/
tail/wc/file, pip list/show/freeze. `git commit` and other mutating git
subcommands are refused. `python -c` is refused (arbitrary code).

### resume syntax error in CLI
`python -m privllm_sup.cli resume <id>` failed pre-v3 with "unrecognized
arguments". Fixed in v3: the CLI accepts both bare `<id>` and `resume <id>`
forms. If you see the error, your CLI script is stale — re-pull the repo.

### edit_file refuses to edit a file
Two possibilities:
- "refusing to edit unread file" — must `read_file` the path first this session
- "old_str not found" or "old_str matches N times" — read the file again to get
  exact current content, or provide more surrounding context for uniqueness

### write_file refuses "file exists"
By design. `write_file` is for creating new files. Use `edit_file` for existing
files.

### pytest not found in bash tool
The bash subprocess uses the base Python (`C:\Program Files\Python312\python.exe`),
not the venv. `pytest` is installed in `.venv` only. Install pytest into the
base Python (`pip install pytest` once) or accept that pytest isn't runnable
from the harness on this machine.

### Context nearly full
With elastic context, `context_limit` grows 2× on demand (8192 → 16384 → 32768,
up to `server_ctx`). If a turn would still exceed the ceiling, compaction runs
before the turn proceeds — you'll see a compact summary in the transcript.
Manually compact via the **Compact** button in the UI header, or `/compact` in
the CLI. After compaction, `last_prompt_tokens` resets to 0 and the session
continues.

### Stop All before creating a harness session
One model instance per model_id at a time. If a chat model is running on the
Models tab, stop it before starting a harness session for the same model,
otherwise llama-server will fail to bind.

---

## Running Tests

```powershell
cd C:\Dev\privllm\supervisor
.\.venv\Scripts\Activate.ps1
pytest tests/ -v
```

Covers: GGUF parser, auditor (SSTI detection, cache), audit store, containment
rule naming, job object creation and process cap. 12 tests.

For handoff verification, see "Agent Workflow" below.

---

## Agent Workflow (ICM handoff)

The repo uses an ICM-style structure so a memoryless agent can orient, work,
and verify state from files alone.

| File | Purpose |
|---|---|
| `AGENTS.md` | Routing map for a fresh agent |
| `STATUS.md` | Canonical current state — edit after each task |
| `ICM_AUDIT.md` | Point-in-time file classification (audit) |
| `supervisor/CONTEXT.md` | Stage contract — Python backend |
| `frontend/CONTEXT.md` | Stage contract — Tauri frontend |
| `05_handoff/CONTEXT.md` | Handoff stage + bootstrap protocol |
| `05_handoff/output/MANIFEST.json` | SHA-256 manifest of all tracked files |
| `05_handoff/output/CONFORMANCE_TESTS.json` | 12 invariant tests |
| `.agents/skills/icm-architect/SKILL.md` | ICM methodology |
| `.githooks/` | Pre-commit guard: blocks stale manifest |

### Per-clone setup (one-time)

```powershell
cd C:\Dev\privllm
git config core.hooksPath .githooks
```

The pre-commit hook runs `verify_manifest.py` before every commit. If
`05_handoff/output/MANIFEST.json` is stale, the commit is blocked with the exact
fix command:

```powershell
cd supervisor
.\.venv\Scripts\python.exe ..\05_handoff\build_manifest.py
cd ..
git add 05_handoff/output/MANIFEST.json
git commit
```

### Fresh-window bootstrap

1. Paste the bootstrap prompt from `05_handoff/CONTEXT.md` (with the current
   HEAD SHA).
2. Agent reads `AGENTS.md` → `05_handoff/output/HANDOFF.md`, runs
   `verify_manifest.py`, writes `05_handoff/output/BOOTSTRAP_ANSWERS.json`
   (12 answers).
3. Owner runs `.\05_handoff\bootstrap-check.ps1` — exit `0` = pass,
   `1` = fail, `2` = answers pending.

If the gate fails, `missing:` lines name the gap → patch → rebuild manifest →
new window.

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