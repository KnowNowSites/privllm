"""Process supervisor for llama-server child processes, with audit gate."""
from __future__ import annotations

import os
import re
import socket
import subprocess
import time
import uuid
import psutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import httpx

from .auditor import AuditReport, Auditor
from .audit_store import AuditStore
from .containment import Containment, ContainmentStatus
from .job_object import JobObject, JobObjectError

_SPLIT_RE = re.compile(
    r"^(?P<base>.+?)-(?P<part>\d{5})-of-(?P<total>\d{5})\.gguf$"
)

_MMPROJ_RE = re.compile(r"mmproj", re.IGNORECASE)

@dataclass
class ServerHandle:
    id: str
    model_id: str
    model_path: Path
    port: int
    process: subprocess.Popen
    started_at: float
    log_path: Path
    status: str = "starting"   # starting | ready | stopped | error
    error: Optional[str] = None
    job: Optional[JobObject] = None           # NEW
    containment: Optional[dict] = None        # NEW (snapshot of status at spawn)
    last_net_sent: int = 0
    last_net_recv: int = 0

class AuditRefused(Exception):
    """Raised when a model has not been audited or has failed its audit."""


class ModelManager:
    def __init__(
        self,
        llama_server: Path,
        models_dir: Path,
        logs_dir: Path,
        auditor: Auditor,
        audit_store: AuditStore,
        containment: Containment,             # NEW
        default_threads: int = 20,
        default_ctx: int = 4096,
    ) -> None:
        self.llama_server = Path(llama_server)
        self.models_dir = Path(models_dir)
        self.logs_dir = Path(logs_dir)
        self.auditor = auditor
        self.audit_store = audit_store
        self.containment = containment        # NEW
        self.default_threads = default_threads
        self.default_ctx = default_ctx
        self.servers: dict[str, ServerHandle] = {}

        if not self.llama_server.exists():
            raise FileNotFoundError(f"llama-server not found: {self.llama_server}")
        self.logs_dir.mkdir(parents=True, exist_ok=True)

    # ---------- Model registry ----------

    def list_models(self) -> list[dict]:
        """Lists all GGUF models on disk.

        List models, grouping split GGUF parts into a single logical entry.

        A file like ``foo-Q4_K_M-00001-of-00002.gguf`` plus its sibling
        ``...-00002-of-00002.gguf`` appears once under id ``foo-Q4_K_M``.
        The ``path`` field points at part 1 (the file llama-server must be
        given — it discovers the remaining parts by filename pattern).
        """
        groups: dict[str, dict] = {}
        for f in sorted(self.models_dir.glob("*.gguf")):
            if _MMPROJ_RE.search(f.name):
                continue  # mmproj-* is a multimodal projector, not a loadable chat model
            stat = f.stat()
            m = _SPLIT_RE.match(f.name)
            if m:
                base = m.group("base")
                part_num = int(m.group("part"))
                total = int(m.group("total"))
                is_split = True
            else:
                base = f.stem
                part_num = 1
                total = 1
                is_split = False

            g = groups.setdefault(base, {
                "id": base,
                "path": None,
                "size_bytes": 0,
                "modified": 0.0,
                "is_split": is_split,
                "parts_count": total,
                "parts": [],
            })
            g["size_bytes"] += stat.st_size
            g["modified"] = max(g["modified"], stat.st_mtime)
            g["parts"].append({
                "part": part_num,
                "path": str(f),
                "size_bytes": stat.st_size,
            })
            if part_num == 1:
                g["path"] = str(f)

        # If a split model had no part 1 (unexpected), fall back to first part
        for g in groups.values():
            if g["path"] is None and g["parts"]:
                g["path"] = g["parts"][0]["path"]

        return sorted(groups.values(), key=lambda x: x["id"])

    def get_model(self, model_id: str) -> Optional[dict]:
        for m in self.list_models():
            if m["id"] == model_id:
                return m
        return None

    # ---------- Audit gate ----------

    def audit_model(self, model_id: str, force: bool = False) -> AuditReport:
        """Audit (or return cached audit for) the given model.

        Caching is keyed by SHA-256 — a changed file always re-audits.
        """
        model = self.get_model(model_id)
        if not model:
            raise ValueError(f"Model not found: {model_id}")

        path = Path(model["path"])

        if not force:
            # Peek at the sha to look up cache — but we can't know sha without hashing.
            # Cheap path: trust sha-based cache only if report exists for a report
            # whose size matches. Full correctness comes from the auditor's own sha.
            pass

        report = self.auditor.audit(model_id, path)
        self.audit_store.put(report)
        return report

    def get_cached_report(self, model_id: str) -> Optional[AuditReport]:
        """Return the most recent cached audit for this model_id.

        Reports are keyed by SHA-256, so multiple versions of the same
        model_id can coexist. We return the latest by audited_at.
        """
        latest: Optional[AuditReport] = None
        for r in self.audit_store.all():
            if r.model_id != model_id:
                continue
            if latest is None or r.audited_at > latest.audited_at:
                latest = r
        return latest

    def _ensure_audited(self, model_id: str, allow_warn: bool = True) -> AuditReport:
        """# AUDIT GATE — enforce a passing (or warn-level, if allowed) audit before start."""
        model = self.get_model(model_id)
        if not model:
            raise ValueError(f"Model not found: {model_id}")
        path = Path(model["path"])

        # Always compute the current hash to detect tampering since last audit.
        from .auditor import _sha256  # local import to avoid a circular-ish smell
        current_sha = _sha256(path)

        cached = self.audit_store.get(current_sha)
        if cached is None:
            # First-seen or changed file — run a fresh audit.
            cached = self.auditor.audit(model_id, path)
            self.audit_store.put(cached)
        elif cached.model_id != model_id:
            # SHA matched but the entry was stored under a stale model_id
            # (e.g., pre-grouping `foo-00001-of-00002` vs grouped `foo`).
            # Re-save under the current model_id so admin_models lookup succeeds.
            cached.model_id = model_id
            self.audit_store.put(cached)

        if cached.status == "fail":
            raise AuditRefused(
                f"Model '{model_id}' failed audit ({len(cached.findings)} findings); "
                f"starting is refused. See GET /admin/audit/{model_id} for details."
            )
        if cached.status == "warn" and not allow_warn:
            raise AuditRefused(
                f"Model '{model_id}' has audit warnings and allow_warn=false; "
                f"starting is refused."
            )
        return cached

    # ---------- Port allocation ----------

    @staticmethod
    def _find_free_port(start: int = 8100, end: int = 8199) -> int:
        for port in range(start, end + 1):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                if s.connect_ex(("127.0.0.1", port)) != 0:
                    return port
        raise RuntimeError(f"No free port in range {start}-{end}")

    # ---------- Lifecycle ----------

    def start(
        self,
        model_id: str,
        threads: Optional[int] = None,
        ctx: Optional[int] = None,
        allow_warn: bool = True,
        harness: bool = False,
    ) -> ServerHandle:
        # AUDIT GATE — this raises AuditRefused if the model has not passed
        self._ensure_audited(model_id, allow_warn=allow_warn)

        model = self.get_model(model_id)
        if not model:
            raise ValueError(f"Model not found: {model_id}")

        port = self._find_free_port()
        threads = threads or self.default_threads
        ctx = ctx or self.default_ctx
        server_id = str(uuid.uuid4())
        log_path = self.logs_dir / f"server-{model_id}-{int(time.time())}.log"
        log_file = open(log_path, "wb")

        cmd = [
            str(self.llama_server),
            "-m", model["path"],
            "-c", str(ctx),
            "-t", str(threads),
            "--host", "127.0.0.1",
            "--port", str(port),
            "-ngl", "0",
        ]
        if harness:
            cmd.extend(["-np", "1", "--no-reasoning-preserve", "--jinja"])
        creationflags = 0
        if os.name == "nt":
            creationflags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW

        # CONTAINMENT GATE — refuse to spawn if firewall rule is not active
        cstatus = self.containment.verify()
        if not cstatus.active:
            log_file.close()
            raise RuntimeError(
                f"Containment not active: rule_present={cstatus.rule_present}, "
                f"rule_correct={cstatus.rule_correct}, "
                f"errors={cstatus.errors}, warnings={cstatus.warnings}. "
                f"Run POST /admin/isolation/setup (elevated supervisor required) first."
            )

        job: Optional[JobObject] = None
        try:
            # Create the job object BEFORE spawning, so assignment is atomic from child's view
            job = JobObject(max_processes=1, kill_on_close=True)

            proc = subprocess.Popen(
                cmd, stdout=log_file, stderr=subprocess.STDOUT,
                cwd=str(self.llama_server.parent), creationflags=creationflags,
            )
            try:
                job.assign(proc)
            except JobObjectError as e:
                # Job assignment failed — kill the child immediately, do not proceed
                try:
                    proc.kill()
                except Exception:
                    pass
                raise RuntimeError(f"Job object assignment failed: {e}") from e
        except Exception as e:
            log_file.close()
            if job is not None:
                try:
                    job.terminate(1)
                    job.close()
                except Exception:
                    pass
            raise RuntimeError(f"Failed to spawn contained llama-server: {e}") from e
        finally:
            log_file.close()

        handle = ServerHandle(
            id=server_id, model_id=model_id, model_path=Path(model["path"]),
            port=port, process=proc, started_at=time.time(), log_path=log_path,
            job=job, containment=cstatus.to_dict(),
        )
        self.servers[server_id] = handle

        if not self._wait_until_ready(handle, timeout=60.0):
            self.stop(server_id)
            raise RuntimeError(
                f"Server failed to become ready within 60s (see {log_path}). "
                f"Last status: {handle.error or handle.status}"
            )
        handle.status = "ready"
        return handle

    def _wait_until_ready(self, handle: ServerHandle, timeout: float) -> bool:
        deadline = time.time() + timeout
        url = f"http://127.0.0.1:{handle.port}/health"
        while time.time() < deadline:
            if handle.process.poll() is not None:
                handle.status = "error"
                handle.error = f"process exited with code {handle.process.returncode}"
                return False
            try:
                if httpx.get(url, timeout=2.0).status_code == 200:
                    return True
            except Exception:
                pass
            time.sleep(0.5)
        handle.status = "error"
        handle.error = "timeout waiting for /health"
        return False

    def stop(self, server_id: str) -> bool:
        handle = self.servers.get(server_id)
        if not handle:
            return False
        # Terminate the job first (kills the process and any hypothetical children)
        if handle.job is not None:
            try:
                handle.job.terminate(0)
            except Exception:
                pass
        # Then ensure the process itself is gone
        if handle.process.poll() is None:
            try:
                handle.process.terminate()
                handle.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                handle.process.kill()
                handle.process.wait(timeout=5)
            except Exception:
                try:
                    handle.process.kill()
                except Exception:
                    pass
        # Close the job handle (kill_on_close is belt-and-suspenders)
        if handle.job is not None:
            try:
                handle.job.close()
            except Exception:
                pass
            handle.job = None
        handle.status = "stopped"
        return True

    def stop_all(self) -> None:
        for sid in list(self.servers.keys()):
            self.stop(sid)

    def running(self) -> list[dict]:
        out = []
        for h in self.servers.values():
            if h.process.poll() is not None and h.status != "ready":
                continue
            entry = {
                "id": h.id, "model_id": h.model_id, "port": h.port,
                "status": h.status, "uptime_seconds": round(time.time() - h.started_at, 1),
                "pid": h.process.pid if h.process.poll() is None else None,
                "log_path": str(h.log_path),
            }
            if h.job is not None:
                try:
                    entry["job_active_processes"] = h.job.active_process_count()
                except Exception:
                    entry["job_active_processes"] = -1
            if h.containment is not None:
                d = h.containment.get("details") or {}
                entry["containment_at_spawn"] = {
                    "active": h.containment.get("active"),
                    "rule_name_sha": (d.get("DisplayName") or "")[-8:],
                }

            out.append(entry)
        return out

    def get_telemetry_and_enforce(self) -> list[dict]:
        """Reads I/O stats and enforces the kill-switch if external connections exist.

        Per-process network byte counters are not available cross-platform in psutil,
        so we report:
          - Per-process disk I/O (accurate)
          - Per-process connection count (accurate)
          - System-wide network counters (accurate but global — labeled in the UI)
        The kill switch on non-loopback connections is the real security guarantee.
        """
        telemetry = []
        for h in self.servers.values():
            if h.process.poll() is not None:
                continue

            try:
                proc = psutil.Process(h.process.pid)

                # 1. Network connection inspection + kill switch
                try:
                    connections = proc.net_connections(kind="inet")
                except (psutil.AccessDenied, psutil.NoSuchProcess):
                    connections = []

                violations = []
                loopback_count = 0
                for c in connections:
                    if c.raddr:
                        ip = c.raddr.ip
                        if ip.startswith("127.") or ip == "::1" or ip == "0.0.0.0":
                            loopback_count += 1
                        else:
                            violations.append(f"{ip}:{c.raddr.port}")
                    else:
                        # Listening socket — count as loopback if bound to 127.x
                        loopback_count += 1

                if violations:
                    h.process.kill()
                    h.status = "error"
                    h.error = f"SECURITY VIOLATION: Blocked external connection to {violations}"
                    print(f"[SENSOR] KILLED {h.model_id}: {h.error}")
                    continue

                # 2. Per-process disk I/O (works on all platforms)
                disk_read = 0
                disk_write = 0
                try:
                    io = proc.io_counters()
                    disk_read = io.read_bytes
                    disk_write = io.write_bytes
                except (psutil.AccessDenied, AttributeError):
                    pass

                # 3. System-wide network counters (global context, not per-process)
                net_sent = 0
                net_recv = 0
                try:
                    sys_net = psutil.net_io_counters()
                    net_sent = sys_net.bytes_sent
                    net_recv = sys_net.bytes_recv
                except Exception:
                    pass

                telemetry.append({
                    "model_id": h.model_id,
                    "pid": h.process.pid,
                    "connections_count": len(connections),
                    "loopback_count": loopback_count,
                    "net_sent_bytes_system": net_sent,
                    "net_recv_bytes_system": net_recv,
                    "disk_read_bytes": disk_read,
                    "disk_write_bytes": disk_write,
                    "status": "secure" if not violations else "violation",
                })

            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        return telemetry

    def find_by_model(self, model_id: str) -> Optional[ServerHandle]:
        for h in self.servers.values():
            if h.model_id == model_id and h.status == "ready" and h.process.poll() is None:
                return h
        return None