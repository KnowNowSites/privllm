# HANDOFF — PrivLLM

> Pointer file. Do not edit. Manifest + hash verification live in `verify_manifest.py`.

## Read in this order
1. `STATUS.md` — current state (authoritative)
2. `AGENTS.md` — routing map
3. `05_handoff/output/CONFORMANCE_TESTS.json` — the 12 tests you must pass

## Verify before acting
python 05_handoff/verify_manifest.py

Must print `OK`. If `FAIL`, stop and report drift — the workspace differs from what was handed off.

## Bootstrap protocol
See `05_handoff/CONTEXT.md` — full protocol, including writing `BOOTSTRAP_ANSWERS.json` and running `gate.py`.