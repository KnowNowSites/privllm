"""Sandboxed Python code execution for LIQE coding benchmarks.

Threat model: We're defending against a model that generates buggy or
occasionally adversarial Python. We are NOT defending against a
determined human attacker with local access.

Defenses:
  1. Import blocking via a patched builtins.__import__
  2. Windows Job Object — process memory cap, single-process tree, kill on close
  3. Hard subprocess timeout (default 15s)
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

from .job_object import JobObject, JobObjectError


_BLOCKED_MODULES = {
    "os", "subprocess", "socket", "urllib", "urllib2", "urllib3",
    "http", "requests", "ftplib", "telnetlib", "smtplib", "poplib",
    "imaplib", "nntplib", "ssl", "asyncio", "shutil", "pathlib",
    "site", "pty", "fcntl", "termios", "select", "signal",
    "ctypes", "cffi", "imp", "importlib", "pickle", "shelve", "dbm",
    "sqlite3", "socketserver", "multiprocessing", "threading",
    "concurrent", "_thread", "posix", "nt", "winreg",
    "win32api", "win32con", "mswsock", "_winreg", "msvcrt",
    "builtins", "__builtin__", "gc", "inspect", "traceback",
    "pexpect", "ptyprocess", "webbrowser",
    "sys",  # test code cannot call sys.exit to fake success
}


# Sandbox wrapper prefix — prepended to test code (single combined file)
_WRAPPER_PREFIX = '''\
import builtins as _b
_BLOCKED = {blocked!r}
_orig = _b.__import__

def _gi(name, *args, **kw):
    root = name.split(".")[0]
    if root in _BLOCKED:
        raise ImportError("Module '" + name + "' is blocked by the sandbox.")
    return _orig(name, *args, **kw)

_b.__import__ = _gi

# ---- User code below ----
'''

def _is_sandbox_available() -> bool:
    """Return True if we have a usable standalone Python interpreter.

    In packaged builds, this is only True after the bundled sandbox-python
    has been copied to PRIVLLM_HOME/sandbox-python/ by the Rust setup code.
    In dev mode, it's always True (venv Python is available).
    """
    # Packaged build: check for bundled sandbox-python
    if getattr(sys, "frozen", False):
        import os as _os
        privllm_home = _os.environ.get("PRIVLLM_HOME")
        if privllm_home:
            bundled = Path(privllm_home) / "sandbox-python" / "python.exe"
            if bundled.exists():
                return True
        return False

    # Dev mode: venv Python is available
    return True

def _get_python_exe() -> str:
    """Return a Python interpreter path that can be spawned in the sandbox.

    Lookup order:
      1. Bundled sandbox-python in PRIVLLM_HOME/sandbox-python/python.exe
         (exists in packaged builds after first launch)
      2. sys._base_executable — the real Python when running in a venv
         (exists in dev mode)
      3. sys.executable — final fallback
    """
    import os as _os

    # 1. Bundled sandbox-python (packaged builds)
    privllm_home = _os.environ.get("PRIVLLM_HOME")
    if privllm_home:
        bundled = Path(privllm_home) / "sandbox-python" / "python.exe"
        if bundled.exists():
            return str(bundled)

    # 2. Real Python under venv (dev mode)
    base = getattr(sys, "_base_executable", None)
    if base and Path(base).exists():
        return base

    # 3. Venv's python.exe
    venv = _os.environ.get("VIRTUAL_ENV")
    if venv:
        cand = Path(venv) / "Scripts" / "python.exe"
        if cand.exists():
            return str(cand)

    # 4. Whatever sys.executable says
    return sys.executable


def run_python_sandboxed(
    code: str,
    timeout_s: float = 15.0,
    memory_mb: int = 512,
) -> dict:
    """Execute Python code in a sandboxed subprocess.

    Args:
        code: Python source to execute (typically a HumanEval test harness).
        timeout_s: Hard timeout; process is killed after this many seconds.
        memory_mb: Memory cap for the subprocess (enforced by Job Object).

    Returns:
        {
          "success": bool,
          "stdout": str,
          "stderr": str,
          "exit_code": int,
          "timed_out": bool,
          "error": str | None,
        }
    """
    result = {
        "success": False,
        "stdout": "",
        "stderr": "",
        "exit_code": -1,
        "timed_out": False,
        "error": None,
    }

    # Packaged-build guard: no python.exe available
    if not _is_sandbox_available():
        result["error"] = (
            "Sandbox unavailable: no standalone python.exe in packaged build. "
            "Coding benchmarks require dev mode (python -m privllm_sup.app)."
        )
        return result

    tmpdir = Path(tempfile.mkdtemp(prefix="privllm_sandbox_"))
    combined_path = tmpdir / "_combined.py"

    try:
        # One file: wrapper header + user code. No sys.argv needed.
        combined_source = _WRAPPER_PREFIX.format(blocked=_BLOCKED_MODULES) + code
        combined_path.write_text(combined_source, encoding="utf-8")

        python_exe = _get_python_exe()
        cmd = [python_exe, str(combined_path)]

        creationflags = 0
        if os.name == "nt":
            creationflags = subprocess.CREATE_NO_WINDOW

        # CRITICAL: max_processes must be >1 because the venv shim needs
        # to spawn the base python. Import blocking prevents the user code
        # from spawning further children, so max=2 is safe.
        job = JobObject(
            max_processes=2,
            kill_on_close=True,
            process_memory_mb=memory_mb,
        ) if os.name == "nt" else None

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creationflags,
                cwd=str(tmpdir),
            )

            if job is not None:
                try:
                    job.assign(proc)
                except JobObjectError as e:
                    result["error"] = f"Failed to sandbox: {e}"
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    return result

            try:
                stdout, stderr = proc.communicate(timeout=timeout_s)
                result["stdout"] = stdout
                result["stderr"] = stderr
                result["exit_code"] = proc.returncode
                result["success"] = proc.returncode == 0
            except subprocess.TimeoutExpired:
                result["timed_out"] = True
                result["error"] = f"Timeout after {timeout_s}s"
                try:
                    proc.kill()
                except Exception:
                    pass
                try:
                    proc.communicate(timeout=2.0)
                except Exception:
                    pass
                result["exit_code"] = -1

        finally:
            if job is not None:
                try:
                    job.terminate(0)
                    job.close()
                except Exception:
                    pass

    finally:
        for p in (combined_path,):
            try:
                p.unlink()
            except Exception:
                pass
        try:
            tmpdir.rmdir()
        except Exception:
            pass

    return result


def check_python_available() -> bool:
    """Sanity check that we can spawn a Python subprocess."""
    if not _is_sandbox_available():
        return False
    try:
        result = subprocess.run(
            [_get_python_exe(), "-c", "print('ok')"],
            capture_output=True, text=True, timeout=10,
        )
        return result.returncode == 0 and "ok" in result.stdout
    except Exception:
        return False