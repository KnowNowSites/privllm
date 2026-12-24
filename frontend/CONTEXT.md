# Frontend Stage Contract

## Purpose

Tauri + React desktop frontend for PrivLLM. Provides the user-facing UI for model management, chat, harness sessions, and benchmark orchestration. Communicates with the Python supervisor sidecar via HTTP on 127.0.0.1:8079.

## Entry Points

- `src/main.tsx` — React app bootstrap.
- `src-tauri/src/main.rs` — Tauri process entry; spawns supervisor sidecar.
- `src/HarnessChat.tsx` — Code tab UI for harness sessions.

## Build

```bash
npm run tauri build -- --bundles nsis
```

## Invariants

- Tauri capabilities: sidecar spawn only; no arbitrary shell.
- Sidecar spawn: supervisor binary launched by Tauri at startup; lifecycle managed.
- API client: all HTTP calls go through `src/api.ts`; no direct fetch elsewhere.
## Check

Run from `frontend/`: `npm run build` — expect exit 0.