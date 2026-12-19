"""Permission + audit log for harness tool calls."""
from __future__ import annotations

import json
import time
from pathlib import Path


def log_tool_call(
    session_id: str,
    tool_name: str,
    args: dict,
    result: dict,
    log_root: Path,
) -> None:
    """Append one JSONL line per tool call for audit / debugging."""
    try:
        sess_dir = log_root / "harness_logs" / session_id
        sess_dir.mkdir(parents=True, exist_ok=True)
        log_path = sess_dir / "tool_calls.jsonl"
        entry = {
            "ts": time.time(),
            "tool": tool_name,
            "args_keys": list(args.keys()),
            "args_summary": _summarize_args(tool_name, args),
            "ok": "error" not in result,
            "error": result.get("error"),
        }
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass  # log failures never break the tool loop


def _summarize_args(tool: str, args: dict) -> dict:
    """Content-free summary — never log old_str/new_str/file content."""
    if tool == "read_file":
        return {"path": args.get("path"), "offset": args.get("offset"), "limit": args.get("limit")}
    if tool == "search":
        return {"pattern": args.get("pattern", "")[:80], "path": args.get("path"), "glob": args.get("glob")}
    if tool == "edit_file":
        return {
            "path": args.get("path"),
            "old_len": len(args.get("old_str", "")),
            "new_len": len(args.get("new_str", "")),
        }
    if tool == "write_file":
        return {"path": args.get("path"), "content_len": len(args.get("content", ""))}
    if tool == "bash":
        return {
            "command": args.get("command", "")[:80],
            "timeout_ms": args.get("timeout_ms"),
        }
    return {}