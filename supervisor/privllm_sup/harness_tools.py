"""Tool definitions + executor for the harness agent. MVP: read_file + search."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

MAX_READ_LINES = 200
MAX_SEARCH_MATCHES = 50
MAX_RESULT_CHARS = 2000  # tool result truncation before sending to model
_EXCLUDE_DIRS = {".venv", ".git", "node_modules", "__pycache__", "target", "build", "dist"}
_DENY_DIR_PARTS = {".git", ".hg", ".svn", "node_modules", ".venv"}
_DENY_FILE_PATTERNS = [
    ".env", ".env.", "id_rsa", "id_ed25519", "id_dsa", ".pem", ".key",
    "secret", "credentials", "password", "token",
]


def _is_denied(resolved: Path) -> str | None:
    """Return a reason string if the path should not be written, else None."""
    name_lower = resolved.name.lower()
    for part in _DENY_DIR_PARTS:
        if part in [p.lower() for p in resolved.parts]:
            return f"path inside denied directory '{part}'"
    for pat in _DENY_FILE_PATTERNS:
        if pat in name_lower or name_lower.startswith(pat):
            return f"filename matches deny pattern '{pat}'"
    return None

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read lines from a file in the working directory. Max 200 lines per call.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path from working directory"},
                    "offset": {"type": "integer", "description": "Start line, default 0"},
                    "limit": {"type": "integer", "description": "Lines to read, max 200"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search",
            "description": "ripgrep for a pattern in the working directory. Returns file paths and line numbers, not full content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Regex pattern"},
                    "path": {"type": "string", "description": "Subdirectory to search, default '.'"},
                    "glob": {"type": "string", "description": "File glob filter, e.g. '*.py'"},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace exactly one occurrence of old_str with new_str in an existing file. Requires old_str to match exactly once. File must have been read in this session first.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "old_str": {"type": "string", "description": "Exact existing text, must be unique in file"},
                    "new_str": {"type": "string", "description": "Replacement text"},
                },
                "required": ["path", "old_str", "new_str"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create a NEW file. Refuses if path exists — use edit_file for existing files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
]

def _atomic_write(path: Path, content: str) -> None:
    """Write via temp file + rename. Prevents partial writes."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    try:
        tmp.replace(path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise

def _safe_path(working_dir: Path, rel_path: str) -> Path | None:
    """Resolve rel_path within working_dir. Reject traversal, symlink escapes, absolute paths."""
    try:
        candidate = (working_dir / rel_path).resolve()
        root = working_dir.resolve()
        candidate.relative_to(root)  # raises ValueError if outside
        return candidate
    except (ValueError, OSError):
        return None


def tool_read_file(working_dir: Path, args: dict) -> dict:
    path_arg = args.get("path", "")
    if not path_arg:
        return {"error": "path required"}
    offset = max(0, int(args.get("offset", 0)))
    limit = min(MAX_READ_LINES, max(1, int(args.get("limit", 120))))

    resolved = _safe_path(working_dir, path_arg)
    if resolved is None:
        return {"error": f"path '{path_arg}' is outside working directory or invalid"}
    if not resolved.exists():
        return {"error": f"file not found: {path_arg}"}
    if resolved.is_dir():
        return {
            "error": f"path '{path_arg}' is a directory, not a file. "
                     f"Use search(pattern) to find files inside it."
        }
    if not resolved.is_file():
        return {"error": f"path '{path_arg}' is not a regular file"}

    try:
        size = resolved.stat().st_size
        if size > 1_000_000:
            return {"error": f"file too large ({size} bytes); max 1MB"}
    except Exception:
        pass

    try:
        lines = resolved.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception as e:
        return {"error": f"read failed: {e}"}

    total = len(lines)
    chunk = lines[offset : offset + limit]
    return {
        "path": path_arg,
        "start_line": offset,
        "end_line": offset + len(chunk) - 1,
        "total_lines": total,
        "content": "\n".join(f"{i + offset + 1}: {line}" for i, line in enumerate(chunk)),
        "truncated": offset + limit < total,
    }

def tool_write_file(working_dir: Path, args: dict) -> dict:
    path_arg = args.get("path", "")
    content = args.get("content", "")
    if not path_arg:
        return {"error": "path required"}

    resolved = _safe_path(working_dir, path_arg)
    if resolved is None:
        return {"error": f"path '{path_arg}' is outside working directory or invalid"}
    if resolved.exists():
        return {
            "error": f"file exists: {path_arg}. Use edit_file for existing files; "
                     f"write_file is for new files only."
        }
    denied = _is_denied(resolved)
    if denied:
        return {"error": f"cannot write '{path_arg}': {denied}"}

    resolved.parent.mkdir(parents=True, exist_ok=True)
    try:
        _atomic_write(resolved, content)
    except Exception as e:
        return {"error": f"write failed: {e}"}

    return {
        "path": path_arg,
        "bytes_written": len(content.encode("utf-8")),
        "lines_written": content.count("\n") + 1,
    }

def tool_edit_file(working_dir: Path, args: dict, read_paths: set[str]) -> dict:
    path_arg = args.get("path", "")
    old_str = args.get("old_str", "")
    new_str = args.get("new_str", "")

    if not path_arg:
        return {"error": "path required"}
    if not old_str:
        return {"error": "old_str required"}

    resolved = _safe_path(working_dir, path_arg)
    if resolved is None:
        return {"error": f"path '{path_arg}' is outside working directory or invalid"}
    if not resolved.is_file():
        return {"error": f"file not found: {path_arg}"}
    denied = _is_denied(resolved)
    if denied:
        return {"error": f"cannot edit '{path_arg}': {denied}"}

    # READ TRACKING — must have been read this session
    norm = str(resolved.relative_to(working_dir.resolve()))
    if norm not in read_paths:
        return {
            "error": f"refusing to edit unread file '{path_arg}'. "
                     f"Call read_file on this path first."
        }

    try:
        original = resolved.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return {"error": f"read failed: {e}"}

    count = original.count(old_str)
    if count == 0:
        return {
            "error": f"old_str not found in {path_arg}. "
                     f"Read the file again to get exact current content."
        }
    if count > 1:
        return {
            "error": f"old_str matches {count} times in {path_arg}. "
                     f"Include more surrounding context to make it unique."
        }

    updated = original.replace(old_str, new_str, 1)

    # Backup before first edit
    bak = resolved.with_suffix(resolved.suffix + ".bak")
    if not bak.exists():
        try:
            bak.write_text(original, encoding="utf-8")
        except Exception:
            pass  # non-fatal

    try:
        _atomic_write(resolved, updated)
    except Exception as e:
        return {"error": f"write failed: {e}"}

    return {
        "path": path_arg,
        "old_str_len": len(old_str),
        "new_str_len": len(new_str),
        "backup": str(bak.name),
    }

def tool_search(working_dir: Path, args: dict) -> dict:
    pattern = args.get("pattern", "")
    if not pattern:
        return {"error": "pattern required"}
    sub_path = args.get("path", ".")
    glob_pattern = args.get("glob")

    resolved = _safe_path(working_dir, sub_path)
    if resolved is None:
        return {"error": f"path '{sub_path}' is outside working directory"}
    if not resolved.exists():
        return {"error": f"path not found: {sub_path}"}

    try:
        rx = re.compile(pattern)
    except re.error as e:
        return {"error": f"invalid regex: {e}"}

    # Collect candidate files
    try:
        if resolved.is_file():
            candidates = [resolved]
        elif glob_pattern:
            # Normalize: "*.py" -> "**/*.py" so it also matches in subdirs
            gp = glob_pattern if glob_pattern.startswith("**") else f"**/{glob_pattern}"
            candidates = [p for p in resolved.rglob(gp) if p.is_file()]
        else:
            candidates = [p for p in resolved.rglob("*") if p.is_file()]
    except Exception as e:
        return {"error": f"file scan failed: {e}"}

    # Exclude dependency/build trees — critical so search finds real code
    candidates = [
        p for p in candidates
        if not any(part in _EXCLUDE_DIRS for part in p.parts)
    ]

    # Hard cap on files scanned (pathological tree protection)
    MAX_FILES_SCANNED = 5000
    matches: list[dict] = []
    scanned = 0

    for fpath in candidates:
        if scanned >= MAX_FILES_SCANNED:
            break
        scanned += 1

        try:
            text = fpath.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue  # binary / permission / too large — skip silently

        for line_no, line in enumerate(text.splitlines(), 1):
            if rx.search(line):
                try:
                    rel = fpath.relative_to(working_dir)
                except ValueError:
                    rel = fpath
                matches.append({
                    "file": str(rel),
                    "line": line_no,
                    "text": line[:200],
                })
                if len(matches) >= MAX_SEARCH_MATCHES:
                    break
        if len(matches) >= MAX_SEARCH_MATCHES:
            break

    return {
        "pattern": pattern,
        "matches": matches,
        "truncated": len(matches) >= MAX_SEARCH_MATCHES,
        "files_scanned": scanned,
    }


def execute_tool(name: str, args: dict, working_dir: Path, read_paths: set[str]) -> dict:
    if name == "read_file":
        return tool_read_file(working_dir, args)
    if name == "search":
        return tool_search(working_dir, args)
    if name == "edit_file":
        return tool_edit_file(working_dir, args, read_paths)
    if name == "write_file":
        return tool_write_file(working_dir, args)
    return {"error": f"unknown tool: {name}"}


def serialize_tool_result(result: dict) -> str:
    """JSON-serialize + truncate to MAX_RESULT_CHARS."""
    s = json.dumps(result)
    if len(s) > MAX_RESULT_CHARS:
        s = s[:MAX_RESULT_CHARS] + "... [truncated]"
    return s