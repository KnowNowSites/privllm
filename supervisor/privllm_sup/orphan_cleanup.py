"""Detect and clean up orphaned llama-server processes at supervisor startup.

An "orphan" is a llama-server.exe process whose parent is not this supervisor.
Common causes: crashed supervisor, Ctrl+C during spawn, prior Python session
that was killed without cleanup. Orphans hold ports and RAM and are not
covered by any firewall rule created in this session (the rule is per-path,
so they ARE covered by the rule, but the job object — and kill-on-close —
is lost).

Policy:
  - Default: kill any orphan llama-server whose image path matches ours
  - Env override PRIVLLM_KEEP_ORPHANS=1: log and leave alone (for debugging)
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import psutil


@dataclass
class OrphanReport:
    scanned_at: float = field(default_factory=time.time)
    total_found: int = 0
    killed: list[dict] = field(default_factory=list)
    kept: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "scanned_at": self.scanned_at,
            "total_found": self.total_found,
            "killed": self.killed,
            "kept": self.kept,
            "errors": self.errors,
        }


def cleanup_orphans(
    llama_server_path: Path,
    keep: bool = False,
    timeout: float = 5.0,
) -> OrphanReport:
    """Kill any llama-server process whose image path matches llama_server_path.

    Identification is by image path (via psutil.Process.exe()) — not just by name —
    so a user running two llama.cpp builds on the same machine won't have their
    other build's processes killed. If psutil can't read exe() (AccessDenied),
    we skip that process and log an error rather than risk killing the wrong one.
    """
    report = OrphanReport()
    target = llama_server_path.resolve()

    candidates: list[psutil.Process] = []
    for p in psutil.process_iter(attrs=["pid", "name", "exe"]):
        try:
            name = (p.info.get("name") or "").lower()
            if "llama-server" not in name and "llama_server" not in name:
                continue
            exe = p.info.get("exe")
            if exe is None:
                # Can't verify path — do not touch
                report.errors.append(
                    f"pid {p.info['pid']}: exe() inaccessible; skipped to avoid false-positive kill"
                )
                continue
            if Path(exe).resolve() != target:
                # Different llama-server build — leave alone
                continue
            candidates.append(p)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    report.total_found = len(candidates)

    for proc in candidates:
        entry = {
            "pid": proc.pid,
            "exe": proc.info.get("exe"),
            "started_at": proc.create_time() if hasattr(proc, "create_time") else None,
        }
        try:
            mem_mb = round(proc.memory_info().rss / (1024 * 1024), 1)
            entry["rss_mb"] = mem_mb
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

        if keep:
            report.kept.append(entry)
            continue

        try:
            proc.terminate()
            try:
                proc.wait(timeout=timeout)
                entry["termination"] = "terminated"
            except psutil.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=timeout)
                entry["termination"] = "killed"
            report.killed.append(entry)
        except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
            entry["error"] = str(e)
            report.errors.append(f"pid {proc.pid}: {e}")
            report.kept.append(entry)

    return report