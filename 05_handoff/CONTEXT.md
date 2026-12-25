# 05_handoff — Handoff Stage

## Purpose
Verifiable handoff bundle so a fresh agent (no memory) continues work with
100% consistency on the invariant set. The workspace is the source of truth;
this bundle is a regenerable view.

## Reads
- `STATUS.md` (authoritative current state)
- `AGENTS.md` (routing)
- All tracked files (hashed by `build_manifest.py`)

## Does
- `build_manifest.py` — SHA-256 every tracked file; write `output/MANIFEST.json`
- `verify_manifest.py` — check current files match `output/MANIFEST.json`
- `gate.py` — check `output/BOOTSTRAP_ANSWERS.json` against `output/CONFORMANCE_TESTS.json`


## Writes
- `output/MANIFEST.json` — file hashes + commit (committed at handoff time)
- `output/BOOTSTRAP_ANSWERS.json` — written by the **new** window (transient, gitignored)

## Check
From repo root:
1. `python 05_handoff/verify_manifest.py` → must print `OK`
2. `python 05_handoff/gate.py` → must print `PASS: 12/12 conformance tests`

If either fails: patch the workspace, rebuild manifest, re-run in a NEW window.

## Owner-side verification

After the fresh window writes `output/BOOTSTRAP_ANSWERS.json`, the owner runs:
._handoffootstrap-check.ps1
Exit 0 = PASS (answers removed), 1 = manifest drift or gate fail, 2 = answers not written yet.
## Bootstrap protocol (new window)

Paste this into the fresh window:

Fresh agent, no memory. Repo: C:\Dev\privllm. Do not modify any file except 05_handoff/output/BOOTSTRAP_ANSWERS.json.

1. Read AGENTS.md, then 05_handoff/output/HANDOFF.md.
2. Run: python 05_handoff/verify_manifest.py — must print OK. If FAIL: stop and report drift.
3. Read 05_handoff/output/CONFORMANCE_TESTS.json.
4. Write 05_handoff/output/BOOTSTRAP_ANSWERS.json = {"T1":"...","T2":"..."} answering every test using ONLY files in this repo. Use "UNKNOWN" if you cannot answer from files.
Never guess.
5. If allowed by the bash allowlist, run: python 05_handoff/gate.py — must print PASS. If bash refuses, stop and report; the owner runs gate.py externally.
6. Create NO files other than 05_handoff/output/BOOTSTRAP_ANSWERS.json. Do not run pytest or write helper scripts. Report and stop.

## Do not
- Do not edit stable references (`STATUS.md`, `README.md`, `AGENTS.md`) during bootstrap.
- Do not commit `BOOTSTRAP_ANSWERS.json`.