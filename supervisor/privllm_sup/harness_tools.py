"""Tool definitions + executor for the harness agent. MVP: read_file + search."""
from __future__ import annotations

import json
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

MAX_READ_LINES = 200
MAX_SEARCH_MATCHES = 50
MAX_RESULT_CHARS = 4000  # tool result truncation before sending to model
_EXCLUDE_DIRS = {".venv", ".git", "node_modules", "__pycache__", "target", "build", "dist"}
_DENY_DIR_PARTS = {".git", ".hg", ".svn", "node_modules", ".venv"}
_DENY_FILE_PATTERNS = [
    ".env", ".env.", "id_rsa", "id_ed25519", "id_dsa", ".pem", ".key",
    "secret", "credentials", "password", "token",
]

# ---- bash tool ----

# Shell metacharacters — rejected outright to prevent chaining/injection.
# One command per call. No `;`, `|`, `&`, backtick, `$`, `>`, `<`, `%`, `^`.
_BASH_FORBIDDEN_CHARS = [';', '|', '&', '`', '$', '>', '<', '%', '^', '\n', '\r']

# First-token allowlist. Command must start with one of these executables.
_BASH_SAFE_EXECUTABLES = {
    "git", "pytest", "python", "python3", "npm", "npx", "node",
    "cargo", "rustc", "pip", "pip3", "ls", "dir", "head", "tail",
    "wc", "file", "find", "grep", "rg", "pwd", "make", "cmake",
}

# Git subcommands that are READ-ONLY (safe to auto-run)
_GIT_SAFE_SUBCOMMANDS = {
    "status", "diff", "log", "show", "branch", "rev-parse",
    "blame", "ls-files", "ls-tree", "describe", "config",
    "tag", "remote", "stash", "rev-list", "cat-file", "grep",
}

# Git subcommands that MUTATE — explicit reject
_GIT_DANGEROUS_SUBCOMMANDS = {
    "commit", "push", "pull", "reset", "checkout", "clean",
    "rebase", "merge", "cherry-pick", "revert", "add", "rm",
    "mv", "init", "clone", "fetch", "apply", "am", "gc",
}

# Python interpreter safe flags (no `-c` — that executes arbitrary code)
_PYTHON_SAFE_FLAGS = {"--version", "-V", "--help", "-h"}

# Python `-m <module>` allowlist
_PYTHON_SAFE_MODULES = {"pytest", "unittest", "py_compile", "compileall", "pip"}

# pip subcommands that don't mutate
_PIP_SAFE_SUBCOMMANDS = {"list", "show", "freeze", "check", "--version"}

# npm subcommands that don't mutate
_NPM_SAFE_SUBCOMMANDS = {"test", "list", "ls", "outdated", "view", "info", "--version", "version"}
_NPM_SAFE_RUN_SCRIPTS = {"test", "build", "lint", "check", "typecheck"}

_MAX_BASH_OUTPUT_CHARS = 2000  # ~500 tokens
_MAX_BASH_TIMEOUT_MS = 60000


def _check_bash_command(cmd: str) -> tuple[bool, str]:
    """Validate command. Returns (allowed, reason_if_refused)."""
    if not cmd or not cmd.strip():
        return False, "empty command"

    # 1. Metachar rejection — the whole safety guarantee
    for ch in _BASH_FORBIDDEN_CHARS:
        if ch in cmd:
            return False, f"forbidden shell character: {ch!r}"

    # 2. Tokenize (posix=False so Windows backslashes survive)
    try:
        tokens = shlex.split(cmd, posix=False)
    except ValueError as e:
        return False, f"cannot parse command: {e}"
    if not tokens:
        return False, "no tokens"

    exe = tokens[0].strip('"').strip("'").lower()
    if exe.endswith(".exe"):
        exe = exe[:-4]

    if exe not in _BASH_SAFE_EXECUTABLES:
        return False, f"executable '{exe}' not in allowlist"

    # 3. Per-executable subcommand checks
    if exe == "git":
        if len(tokens) < 2:
            return False, "git requires a subcommand"
        sub = tokens[1].strip('"').strip("'").lower()
        if sub in _GIT_DANGEROUS_SUBCOMMANDS:
            return False, f"git subcommand '{sub}' requires approval (mutating)"
        if sub not in _GIT_SAFE_SUBCOMMANDS:
            return False, f"git subcommand '{sub}' not in safe allowlist"

    elif exe in ("python", "python3"):
        if len(tokens) < 2:
            return False, "python requires an argument"
        arg = tokens[1].strip('"').strip("'").lower()
        if arg == "-c":
            return False, "python -c executes arbitrary code — not allowed"
        if arg == "-m":
            if len(tokens) < 3:
                return False, "python -m requires a module name"
            mod = tokens[2].strip('"').strip("'").lower()
            if mod not in _PYTHON_SAFE_MODULES:
                return False, f"python -m {mod} not in safe module allowlist"
            if mod == "pip" and len(tokens) > 3:
                pip_sub = tokens[3].strip('"').strip("'").lower()
                if pip_sub not in _PIP_SAFE_SUBCOMMANDS:
                    return False, f"pip {pip_sub} requires approval (mutating)"
        elif arg not in _PYTHON_SAFE_FLAGS:
            return False, f"python argument '{arg}' not in safe allowlist"

    elif exe in ("pip", "pip3"):
        if len(tokens) < 2:
            return False, "pip requires an argument"
        sub = tokens[1].strip('"').strip("'").lower()
        if sub not in _PIP_SAFE_SUBCOMMANDS:
            return False, f"pip {sub} requires approval (mutating)"

    elif exe == "npm":
        if len(tokens) < 2:
            return False, "npm requires a subcommand"
        sub = tokens[1].strip('"').strip("'").lower()
        if sub == "run":
            if len(tokens) < 3:
                return False, "npm run requires a script name"
            script = tokens[2].strip('"').strip("'").lower()
            if script not in _NPM_SAFE_RUN_SCRIPTS:
                return False, f"npm run {script} requires approval (unknown script)"
        elif sub not in _NPM_SAFE_SUBCOMMANDS:
            return False, f"npm subcommand '{sub}' not in safe allowlist"

    return True, ""


def tool_bash(working_dir: Path, args: dict) -> dict:
    cmd = args.get("command", "")
    timeout_ms = args.get("timeout_ms", 30000)
    try:
        timeout_ms = min(int(timeout_ms), _MAX_BASH_TIMEOUT_MS)
    except (TypeError, ValueError):
        timeout_ms = 30000
    timeout_s = timeout_ms / 1000.0

    allowed, reason = _check_bash_command(cmd)
    if not allowed:
        return {"error": f"bash refused: {reason}", "command": cmd[:200]}

    try:
        result = subprocess.run(
            cmd,
            shell=True,          # safe: metachar check above guarantees no chaining
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            cwd=str(working_dir),
        )
    except subprocess.TimeoutExpired:
        return {"error": f"command timed out after {timeout_s:.0f}s", "command": cmd[:200]}
    except Exception as e:
        return {"error": f"bash execution failed: {e}", "command": cmd[:200]}

    stdout = (result.stdout or "")[:_MAX_BASH_OUTPUT_CHARS]
    stderr = (result.stderr or "")[:_MAX_BASH_OUTPUT_CHARS]

    return {
        "command": cmd[:200],
        "exit_code": result.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "truncated": (len(result.stdout or "") > _MAX_BASH_OUTPUT_CHARS)
                     or (len(result.stderr or "") > _MAX_BASH_OUTPUT_CHARS),
    }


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
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": (
                "Run ONE shell command. Do not chain commands. "
                "Forbidden shell characters: ; | & ` $ > < % ^ and newlines. "
                "No pipes — use tool flags instead (e.g. `git log -20` not `git log | head`). "
                "Output truncated to ~500 tokens. Timeout 30s (max 60s). "
                "Safe allowlist: git read-only (status/diff/log/show/branch/rev-parse/blame), "
                "pytest, python -m pytest, python -m py_compile, npm test/build/lint, "
                "cargo test/build, ls/dir/head/tail/wc/file, pip list/show/freeze."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Single shell command, no chaining"},
                    "timeout_ms": {"type": "integer", "description": "Optional timeout, default 30000, max 60000"},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": (
                "List files and directories under a path. Excludes .git, .venv, "
                "node_modules, __pycache__, target, build, dist. Returns a compact "
                "tree, max 250 entries, depth 3. Use this once to map the repo "
                "instead of running dir for each subdirectory."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path, default '.'"},
                    "depth": {"type": "integer", "description": "Max depth, default 2, max 3"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "append_file",
            "description": (
                "Append content at the end of an existing file. The file must have "
                "been read or created in this session first. Use this to build a "
                "long file in sections — write_file for the first section, then "
                "append_file for the rest. Never overwrites; only adds at end."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string", "description": "Text to append at end of file"},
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

def tool_write_file(working_dir: Path, args: dict, read_paths: set[str] = None) -> dict:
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

    # The session authored this content, so subsequent edit_file / append_file
    # on the same path is allowed without a re-read.
    if read_paths is not None:
        try:
            norm = str(resolved.relative_to(working_dir.resolve()))
            read_paths.add(norm)
        except Exception:
            pass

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

def tool_list_dir(working_dir: Path, args: dict) -> dict:
    """Compact directory tree. Excludes _EXCLUDE_DIRS. Max 250 entries, depth 3."""
    path_arg = args.get("path", ".")
    try:
        depth = int(args.get("depth", 2))
    except (TypeError, ValueError):
        depth = 2
    depth = max(1, min(3, depth))

    resolved = _safe_path(working_dir, path_arg)
    if resolved is None:
        return {"error": f"path '{path_arg}' is outside working directory or invalid"}
    if not resolved.exists():
        return {"error": f"path not found: {path_arg}"}
    if not resolved.is_dir():
        return {"error": f"path '{path_arg}' is not a directory. Use read_file."}

    entries: list[str] = []
    MAX_ENTRIES = 250

    def walk(p: Path, level: int) -> None:
        if len(entries) >= MAX_ENTRIES:
            return
        try:
            children = sorted(
                p.iterdir(), key=lambda c: (c.is_file(), c.name.lower())
            )
        except Exception:
            return
        for child in children:
            if len(entries) >= MAX_ENTRIES:
                return
            if child.name in _EXCLUDE_DIRS:
                continue
            try:
                rel = child.relative_to(working_dir).as_posix()
            except ValueError:
                continue
            entries.append(rel + ("/" if child.is_dir() else ""))
            if child.is_dir() and level < depth:
                walk(child, level + 1)

    walk(resolved, 1)
    return {
        "path": path_arg,
        "depth": depth,
        "entries": entries,
        "count": len(entries),
        "truncated": len(entries) >= MAX_ENTRIES,
    }


def tool_append_file(working_dir: Path, args: dict, read_paths: set[str]) -> dict:
    """Append text at the end of an existing file the session has seen."""
    path_arg = args.get("path", "")
    content = args.get("content", "")
    if not path_arg:
        return {"error": "path required"}
    if not content:
        return {"error": "content required"}

    resolved = _safe_path(working_dir, path_arg)
    if resolved is None:
        return {"error": f"path '{path_arg}' is outside working directory or invalid"}
    denied = _is_denied(resolved)
    if denied:
        return {"error": f"cannot append '{path_arg}': {denied}"}

    norm = str(resolved.relative_to(working_dir.resolve()))
    if norm not in read_paths:
        return {
            "error": f"refusing to append to unread file '{path_arg}'. "
                     f"Call read_file or write_file on this path first."
        }

    if not resolved.exists():
        return {"error": f"file not found: {path_arg}. Use write_file to create."}

    resolved.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(resolved, "a", encoding="utf-8") as f:
            f.write(content)
    except Exception as e:
        return {"error": f"append failed: {e}"}

    return {
        "path": path_arg,
        "appended_chars": len(content),
        "bytes_written": len(content.encode("utf-8")),
    }

def execute_tool(name: str, args: dict, working_dir: Path, read_paths: set[str]) -> dict:
    if name == "read_file":
        return tool_read_file(working_dir, args)
    if name == "search":
        return tool_search(working_dir, args)
    if name == "edit_file":
        return tool_edit_file(working_dir, args, read_paths)
    if name == "write_file":
        return tool_write_file(working_dir, args, read_paths)
    if name == "append_file":
        return tool_append_file(working_dir, args, read_paths)
    if name == "list_dir":
        return tool_list_dir(working_dir, args)
    if name == "bash":
        return tool_bash(working_dir, args)
    return {"error": f"unknown tool: {name}"}


def serialize_tool_result(result: dict) -> str:
    """JSON-serialize + truncate to MAX_RESULT_CHARS."""
    s = json.dumps(result)
    if len(s) > MAX_RESULT_CHARS:
        s = s[:MAX_RESULT_CHARS] + "... [truncated]"
    return s