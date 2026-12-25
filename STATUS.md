# STATUS — PrivLLM

Last verified: 2026-12-24. Read this first for "where are we / what next".
`ICM_AUDIT.md` is a point-in-time audit (2026-12-23) — not a status file.

## Snapshot
- Branch: main; latest tag: `v0.5.0-harness-v7-tools`
- Latest commits: docs alignment (README + ICM_AUDIT) for harness v5 constants
- Harness: 7 tools (read_file, search, list_dir, edit_file, write_file, append_file, bash)
- Constants: `MAX_TURNS = 64`; `HARNESS_CTX = 32768`; `MAX_RESULT_CHARS = 4000`
- Security: 7 core layers (README §Security) + harness invariants (`supervisor/CONTEXT.md` §Invariants)
- Runtime data: `PRIVLLM_HOME`; default `%LOCALAPPDATA%\PrivLLM\`
- Tests: from `supervisor/` in venv: `.venv\Scripts\Activate.ps1; pytest tests/` — expect `12 passed`

## ICM migration state
- Done: Task 0.1 audit (`ICM_AUDIT.md`); Task 2 review; Task 3 (`AGENTS.md`, `supervisor/CONTEXT.md`, `frontend/CONTEXT.md`, `_archive/`, `_tools/`)
- Gate B (README vs code): PASSED after docs commit
- Gate C (walk test): round 1 FAILED (stale answer f); round 2 PASSED — (a)-(e) correct, (f) cites STATUS.md; 6 cosmetic gaps only
- Task 4 DONE: 05_handoff/ built (CONTEXT.md, build_manifest.py, verify_manifest.py, gate.py, output/HANDOFF.md, output/CONFORMANCE_TESTS.json, output/MANIFEST.json); manifest 247 files; verify OK
- Gate C round 3 PASSED: fresh window answered all 12 conformance tests; BOOTSTRAP_ANSWERS.json verified externally — gate.py PASS (12/12).
- System operational: bootstrap protocol = read AGENTS.md + HANDOFF.md -> verify_manifest -> answer CONFORMANCE_TESTS -> owner runs gate.py.
- Protocol tightened: new agent must not create files other than BOOTSTRAP_ANSWERS.json; do not run pytest; if bash refuses gate.py, stop and report.
- Automation: .githooks/pre-commit guard active (blocks stale manifest); 05_handoff/bootstrap-check.ps1 one-command verification.
- README refreshed for v0.5.0-harness-v7 + Agent Workflow (ICM handoff) section added.

## Next action (Task 4 — handoff stage)
Build `05_handoff/`: `CONTEXT.md`, `build_manifest.py`, `verify_manifest.py`, `gate.py`, `output/{HANDOFF.md, MANIFEST.json, CONFORMANCE_TESTS.json}`.
Rule: the handoff bundle is a regenerable view; workspace files are the source of truth.

## Do not
- Do not move source; `README.md`, `requirements.txt`, `package.json` stay in place
- Do not edit stable references without owner approval (see `AGENTS.md`)
