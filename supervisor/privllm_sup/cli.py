"""Interactive CLI for the harness. `python -m privllm_sup.cli` or `privllm-code`."""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Optional

import httpx


def _read_api_key() -> str:
    home = Path(os.environ.get("PRIVLLM_HOME", r"C:\Dev\privllm"))
    key_file = home / ".supervisor_key"
    if not key_file.exists():
        print(f"Error: {key_file} not found. Start the supervisor first.", file=sys.stderr)
        sys.exit(1)
    return key_file.read_text(encoding="utf-8").strip()


def _print_help() -> None:
    print("""Commands:
  /help       show this help
  /status     show session stats
  /compact    compact the conversation to free context
  /tools      list available tools
  /model      show current model
  /quit       exit (also /exit, /q)
  <text>      send as a message to the model
""")


def _print_status(sid: str, host: str, headers: dict) -> None:
    try:
        r = httpx.get(f"{host}/harness/sessions/{sid}/status",
                      headers=headers, timeout=5.0)
        if r.status_code == 200:
            d = r.json()
            print(f"session:          {d.get('session_id')}")
            print(f"model:            {d.get('model_id')}")
            print(f"working_dir:      {d.get('working_dir')}")
            print(f"turns_used:       {d.get('turns_used')}")
            print(f"messages:         {d.get('messages_count')}")
            print(f"context:          {d.get('last_prompt_tokens')} / 16384")
            print(f"read_paths:       {len(d.get('read_paths', []))}")
        else:
            print(f"status: HTTP {r.status_code}")
    except Exception as e:
        print(f"status failed: {e}")


def _render_response(data: dict, verbose: bool = False) -> None:
    for tc in data.get("tool_calls", []):
        name = tc.get("name", "?")
        args = tc.get("args", {})
        summary = ""
        for k in ("path", "pattern", "command"):
            if k in args:
                v = str(args[k])
                summary = f'{k}="{v[:60]}"'
                break
        print(f"  ⚙  {name}({summary})")
        preview = tc.get("result_preview", "")
        if preview.startswith('{"error"'):
            print(f"     ✗ {preview[:200]}")
        else:
            print(f"     ✓ {preview[:200]}")
    if data.get("error"):
        print(f"[error] {data['error']}")
        if data.get("requires_compact"):
            print("Run /compact to continue.")
        return
    resp = data.get("response", "")
    if resp:
        print(f"\n{resp}\n")
    turns = data.get("turns", 0)
    dur = data.get("duration_s", 0)
    ctx = data.get("total_prompt_tokens", 0)
    print(f"[{turns}t, {dur}s, ctx+{ctx}]")


def main() -> None:
    parser = argparse.ArgumentParser(prog="privllm-code", description="Harness CLI")
    parser.add_argument("--model", default="Qwen4-35B-A3B-UD-Q4_K_M")
    parser.add_argument("--dir", default=os.getcwd())
    parser.add_argument("--host", default="http://127.0.0.1:8079")
    parser.add_argument("--verbose", "-v", action="store_true")
    parser.add_argument("args", nargs="*", default=[],
                        help="[resume] <session_id>")
    args = parser.parse_args()

    key = _read_api_key()
    headers = {"Authorization": f"Bearer {key}"}

    print(f"Connecting to {args.host}...")
    try:
        r = httpx.get(f"{args.host}/health", headers=headers, timeout=5.0)
        r.raise_for_status()
    except Exception as e:
        print(f"Cannot reach supervisor at {args.host}: {e}", file=sys.stderr)
        sys.exit(1)

    # Create or resume — accept both `<id>` and `resume <id>`
    positional = args.args
    resume_id = None
    if len(positional) == 0:
        pass
    elif len(positional) == 1:
        resume_id = positional[0]
    elif len(positional) == 2 and positional[0].lower() == "resume":
        resume_id = positional[1]
    else:
        parser.error(f"unexpected arguments: {positional}")

    # Create or resume
    if resume_id:
        try:
            r = httpx.post(f"{args.host}/harness/sessions/{resume_id}/resume",
                           headers=headers, timeout=300.0)
            r.raise_for_status()
            sid = resume_id
            print(f"Resumed session {sid}")
        except Exception as e:
            print(f"Failed to resume: {e}", file=sys.stderr)
            sys.exit(1)
    else:
        try:
            r = httpx.post(f"{args.host}/harness/sessions",
                           params={"model_id": args.model, "working_dir": args.dir},
                           headers=headers, timeout=300.0)
            r.raise_for_status()
            d = r.json()
            sid = d["session_id"]
            print(f"Session {sid} started on port {d['port']}")
            print(f"Model: {args.model}")
            print(f"Dir:   {args.dir}")
            print("Waiting for model load (~30s)...")
            time.sleep(30)
        except Exception as e:
            print(f"Failed to create session: {e}", file=sys.stderr)
            sys.exit(1)

    print("Type /help for commands, /quit to exit.\n")

    while True:
        try:
            user_input = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user_input:
            continue

        cmd = user_input.lower()
        if cmd in ("/quit", "/exit", "/q"):
            break
        if cmd == "/help":
            _print_help()
            continue
        if cmd == "/status":
            _print_status(sid, args.host, headers)
            continue
        if cmd == "/tools":
            print("  read_file  search  edit_file  write_file  bash")
            continue
        if cmd == "/model":
            print(f"  {args.model}")
            continue
        if cmd == "/compact":
            try:
                r = httpx.post(f"{args.host}/harness/sessions/{sid}/compact",
                               headers=headers, timeout=300.0)
                r.raise_for_status()
                d = r.json()
                if d.get("compacted"):
                    print(f"  compacted: {d['messages_before']} → {d['messages_after']} "
                          f"messages (~{d.get('summary_est_tokens', 0)} summary tokens)")
                else:
                    print(f"  not compacted: {d.get('reason') or d.get('error')}")
            except Exception as e:
                print(f"  compact failed: {e}")
            continue
        if user_input.startswith("/"):
            print(f"Unknown command: {user_input}. Try /help.")
            continue

        # Regular message → send to /turn
        try:
            r = httpx.post(
                f"{args.host}/harness/sessions/{sid}/turn",
                params={"message": user_input},
                headers=headers,
                timeout=600.0,
            )
            r.raise_for_status()
            _render_response(r.json(), verbose=args.verbose)
        except Exception as e:
            print(f"[error] {e}")

    print("\nBye.")


if __name__ == "__main__":
    main()