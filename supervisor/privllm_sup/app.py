"""FastAPI supervisor: OpenAI-compatible proxy + admin endpoints (with audit gate)."""
from __future__ import annotations

import atexit
import os
import secrets
import asyncio
import logging
import re as _re
import uuid as _uuid
import time
from pathlib import Path
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request, BackgroundTasks
from fastapi.responses import JSONResponse, StreamingResponse

from .auditor import GGUFStaticAuditor
from .audit_store import AuditStore
from .manager import AuditRefused, ModelManager
from .containment import ContainmentStatus, WindowsFirewallContainment
from .job_object import JobObjectError
from .downloader import DownloadManager
from .conversations import ConversationStore
from .bench_store import BenchmarkStore
from .benchmarks import BenchmarkOrchestrator
from fastapi.middleware.cors import CORSMiddleware
from .harness_agent import HarnessSession, probe_server_ctx

# Windows asyncio emits spurious ConnectionResetError tracebacks when a client
# closes a stream abruptly (WinError 10054). These are cosmetic — silence them.
class _ConnectionResetFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info and record.exc_info[0] is ConnectionResetError:
            return False
        return True

logging.getLogger("asyncio").addFilter(_ConnectionResetFilter())

# ---------- Config ----------

def get_base_dir() -> Path:
    env = os.environ.get("PRIVLLM_HOME")
    if env:
        return Path(env).resolve()
    return Path(r"C:\Dev\privllm").resolve()

BASE = get_base_dir()
LLAMA_SERVER = BASE / "bin" / "llama-server.exe"
MODELS_DIR = BASE / "models"
LOGS_DIR = BASE / "logs"
AUDIT_STORE_PATH = BASE / "audit" / "audits.json"

KEY_FILE = BASE / ".supervisor_key"

def _resolve_api_key() -> tuple[str, str]:
    """Returns (key, source) where source is 'env', 'file', or 'generated'."""
    env = os.environ.get("PRIVLLM_KEY")
    if env:
        return env, "env"
    if KEY_FILE.exists():
        try:
            k = KEY_FILE.read_text(encoding="utf-8").strip()
            if k:
                return k, "file"
        except Exception:
            pass
    k = secrets.token_hex(24)
    try:
        KEY_FILE.write_text(k, encoding="utf-8")
        if os.name == "nt":
            import subprocess as _sp, getpass
            user = getpass.getuser()
            _sp.run(
                ["icacls", str(KEY_FILE), "/inheritance:r", "/grant:r", f"{user}:(R)"],
                capture_output=True, timeout=10,
            )
    except Exception:
        pass
    return k, "generated"

API_KEY, KEY_SOURCE = _resolve_api_key()
DEFAULT_THREADS = int(os.environ.get("PRIVLLM_THREADS", "20"))
DEFAULT_CTX = int(os.environ.get("PRIVLLM_CTX", "4096"))
ALLOW_WARN = os.environ.get("PRIVLLM_ALLOW_WARN", "1") == "1"

# ---------- Setup ----------

auditor = GGUFStaticAuditor()
audit_store = AuditStore(AUDIT_STORE_PATH)

containment = WindowsFirewallContainment(LLAMA_SERVER)

manager = ModelManager(
    llama_server=LLAMA_SERVER,
    models_dir=MODELS_DIR,
    logs_dir=LOGS_DIR,
    auditor=auditor,
    audit_store=audit_store,
    containment=containment,
    default_threads=DEFAULT_THREADS,
    default_ctx=DEFAULT_CTX,
)

downloader = DownloadManager(MODELS_DIR)
CONVERSATIONS_DB = BASE / "data" / "conversations.db"
conv_store = ConversationStore(CONVERSATIONS_DB)
BENCHMARKS_DB = BASE / "data" / "benchmarks.db"
bench_store = BenchmarkStore(BENCHMARKS_DB)
bench_orch = BenchmarkOrchestrator(manager, bench_store)

atexit.register(manager.stop_all)

# ---------- Startup orphan cleanup ----------

from .orphan_cleanup import cleanup_orphans

_keep_orphans = os.environ.get("PRIVLLM_KEEP_ORPHANS", "0") == "1"
_orphan_report = cleanup_orphans(LLAMA_SERVER, keep=_keep_orphans)
if _orphan_report.total_found:
    print(
        f"[startup] Found {_orphan_report.total_found} orphan llama-server process(es); "
        f"killed={len(_orphan_report.killed)} kept={len(_orphan_report.kept)} "
        f"errors={len(_orphan_report.errors)}"
    )
    for k in _orphan_report.killed:
        print(f"  killed pid={k['pid']} rss={k.get('rss_mb', '?')}MB")

app = FastAPI(title="PrivLLM Supervisor", version="0.2.0")

# CORS: The installed Tauri app runs on http://tauri.localhost.
# Since we bind strictly to 127.0.0.1, allowing * is safe and robust.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- Auth ----------

def require_key(authorization: Optional[str] = Header(None)) -> None:
    if not authorization:
        raise HTTPException(401, "Missing Authorization header")
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Authorization must be 'Bearer <key>'")
    if not secrets.compare_digest(authorization[7:], API_KEY):
        raise HTTPException(401, "Invalid API key")


# ---------- Public ----------

@app.get("/health")
def health() -> dict:
    c = containment.verify()
    return {
        "status": "ok",
        "service": "privllm-supervisor",
        "version": "0.4.0",
        "running_servers": len(manager.running()),
        "auditor": auditor.name,
        "allow_warn": ALLOW_WARN,
        "containment": {
            "name": c.name,
            "active": c.active,
            "rule_present": c.rule_present,
            "rule_correct": c.rule_correct,
            "elevated": c.elevated,
        },
        "startup_orphans": {
            "found": _orphan_report.total_found,
            "killed": len(_orphan_report.killed),
            "kept": len(_orphan_report.kept),
            "errors": _orphan_report.errors,
        },
    }


# ---------- OpenAI-compatible surface ----------

@app.get("/v1/models", dependencies=[Depends(require_key)])
def list_models() -> dict:
    out = []
    for m in manager.list_models():
        report = manager.get_cached_report(m["id"])
        # Only expose models that are pass or warn (fail and never-audited are hidden)
        if report and report.status in ("pass", "warn"):
            out.append({
                "id": m["id"],
                "object": "model",
                "owned_by": "local",
                "size_bytes": m["size_bytes"],
            })
    return {"object": "list", "data": out}


@app.post("/v1/chat/completions", dependencies=[Depends(require_key)])
async def chat_completions(request: Request):
    body = await request.json()
    model_id = body.get("model")
    if not model_id:
        raise HTTPException(400, "Missing 'model' field")

    handle = manager.find_by_model(model_id)
    if not handle:
        try:
            handle = manager.start(model_id, allow_warn=ALLOW_WARN)
        except AuditRefused as e:
            raise HTTPException(403, str(e))
        except Exception as e:
            raise HTTPException(503, f"Auto-start failed: {e}")

    upstream = f"http://127.0.0.1:{handle.port}/v1/chat/completions"

    if body.get("stream", False):
        async def stream():
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream("POST", upstream, json=body) as resp:
                    async for chunk in resp.aiter_bytes():
                        yield chunk
        return StreamingResponse(stream(), media_type="text/event-stream")

    async with httpx.AsyncClient(timeout=600.0) as client:
        r = await client.post(upstream, json=body)
    return JSONResponse(content=r.json(), status_code=r.status_code)


# ---------- Admin: audit ----------

@app.get("/admin/models", dependencies=[Depends(require_key)])
def admin_models() -> dict:
    items = []
    for m in manager.list_models():
        report = manager.get_cached_report(m["id"])

        # Freshness check: does the cached report still describe the current
        # primary file? For grouped split models, the report describes part 1
        # (the file _ensure_audited hashes), so compare against part 1's size.
        primary_size = -1
        try:
            primary_size = Path(m["path"]).stat().st_size
        except Exception:
            pass

        fresh = report is not None and report.size_bytes == primary_size

        items.append({
            "id": m["id"],
            "size_bytes": m["size_bytes"],
            "is_split": m.get("is_split", False),
            "parts_count": m.get("parts_count", 1),
            "audit_status": report.status if fresh else "un_audited",
            "audit_sha256": report.sha256 if fresh else None,
            "audit_findings_count": len(report.findings) if fresh else 0,
        })
    return {"models": items}

@app.delete("/admin/models/{model_id}", dependencies=[Depends(require_key)])
def admin_delete_model(model_id: str) -> dict:
    # 1. Stop the server if it's running
    handle = manager.find_by_model(model_id)
    if handle is not None:
        manager.stop(handle.id)
    
    # 2. Verify the model exists
    model = manager.get_model(model_id)
    if not model:
        raise HTTPException(404, f"Model not found: {model_id}")
    
    # 3. Delete all parts of the model (single file or split group)
    parts = model.get("parts") or [{"path": model["path"]}]
    deleted = 0
    for p in parts:
        try:
            Path(p["path"]).unlink()
            deleted += 1
        except FileNotFoundError:
            pass
        except Exception as e:
            raise HTTPException(500, f"Failed to delete {p['path']}: {e}")

    return {"status": "deleted", "model_id": model_id, "deleted_parts": deleted}

@app.post("/admin/audit/{model_id}", dependencies=[Depends(require_key)])
def admin_audit(model_id: str, force: bool = False) -> dict:
    try:
        report = manager.audit_model(model_id, force=force)
    except ValueError as e:
        raise HTTPException(404, str(e))
    return report.to_dict()


@app.get("/admin/audit/{model_id}", dependencies=[Depends(require_key)])
def admin_get_audit(model_id: str) -> dict:
    model = manager.get_model(model_id)
    if not model:
        raise HTTPException(404, f"Model not found: {model_id}")
    report = manager.get_cached_report(model_id)
    if not report:
        raise HTTPException(
            404, f"No cached audit for '{model_id}'. POST /admin/audit/{model_id} to run one."
        )
    # Freshness: if the cached report describes a different file size than
    # the current primary file, return 404 so the caller knows to re-audit.
    try:
        primary_size = Path(model["path"]).stat().st_size
    except Exception:
        primary_size = -1
    if report.size_bytes != primary_size:
        raise HTTPException(
            404,
            f"Cached audit for '{model_id}' is stale (file changed since last audit). "
            f"Run POST /admin/audit/{model_id}?force=true to re-audit.",
        )
    return report.to_dict()


# ---------- Admin: lifecycle ----------

@app.get("/admin/running", dependencies=[Depends(require_key)])
def admin_running() -> dict:
    return {"servers": manager.running()}


@app.post("/admin/start/{model_id}", dependencies=[Depends(require_key)])
def admin_start(
    model_id: str,
    threads: Optional[int] = None,
    ctx: Optional[int] = None,
    allow_warn: Optional[bool] = None,
    reuse_if_running: bool = True,
) -> dict:
    aw = ALLOW_WARN if allow_warn is None else allow_warn

    # Dedup: if a server for this model is already running and reuse was requested,
    # return the existing handle instead of spawning a second one.
    if reuse_if_running and threads is None and ctx is None:
        existing = manager.find_by_model(model_id)
        if existing is not None:
            return {
                "server_id": existing.id,
                "model_id": existing.model_id,
                "port": existing.port,
                "status": existing.status,
                "log_path": str(existing.log_path),
                "reused": True,
            }

    try:
        h = manager.start(model_id, threads=threads, ctx=ctx, allow_warn=aw)
    except AuditRefused as e:
        raise HTTPException(403, str(e))
    except Exception as e:
        raise HTTPException(400, str(e))
    return {
        "server_id": h.id, "model_id": h.model_id, "port": h.port,
        "status": h.status, "log_path": str(h.log_path), "reused": False,
    }


@app.post("/admin/stop/{server_id}", dependencies=[Depends(require_key)])
def admin_stop(server_id: str) -> dict:
    if not manager.stop(server_id):
        raise HTTPException(404, f"Unknown server id: {server_id}")
    return {"status": "stopped", "server_id": server_id}


@app.post("/admin/stop-all", dependencies=[Depends(require_key)])
def admin_stop_all() -> dict:
    before = len(manager.running())
    manager.stop_all()
    return {"stopped": before}

# ---------- Admin: isolation / containment ----------

@app.get("/admin/isolation/status", dependencies=[Depends(require_key)])
def admin_isolation_status() -> dict:
    return containment.verify().to_dict()


@app.post("/admin/isolation/setup", dependencies=[Depends(require_key)])
def admin_isolation_setup() -> dict:
    status = containment.setup()
    return status.to_dict()


@app.post("/admin/isolation/teardown", dependencies=[Depends(require_key)])
def admin_isolation_teardown() -> dict:
    status = containment.teardown()
    return status.to_dict()


@app.post("/admin/isolation/check/{server_id}", dependencies=[Depends(require_key)])
def admin_isolation_check(server_id: str) -> dict:
    handle = manager.servers.get(server_id)
    if handle is None or handle.process.poll() is not None:
        raise HTTPException(404, f"No live server with id '{server_id}'")
    oc = containment.check_outbound(handle.process.pid)
    return {
        "server_id": server_id,
        "pid": handle.process.pid,
        "outbound": oc.to_dict(),
        "job_active_processes": (
            handle.job.active_process_count() if handle.job is not None else None
        ),
    }


@app.post("/admin/isolation/verify/{server_id}", dependencies=[Depends(require_key)])
def admin_isolation_verify(server_id: str) -> dict:
    """End-to-end check: verify rule, run a test inference, re-check outbound."""
    handle = manager.servers.get(server_id)
    if handle is None or handle.process.poll() is not None:
        raise HTTPException(404, f"No live server with id '{server_id}'")

    status = containment.verify()

    # Baseline outbound before inference
    before = containment.check_outbound(handle.process.pid)

    # Run a small test inference directly against the child (bypass supervisor proxy)
    upstream = f"http://127.0.0.1:{handle.port}/v1/chat/completions"
    test_body = {
        "model": handle.model_id,
        "messages": [{"role": "user", "content": "Reply with exactly: ISO_OK"}],
        "max_tokens": 8,
        "temperature": 0.0,
        "stream": False,
    }
    inference_ok = False
    inference_error: Optional[str] = None
    try:
        with httpx.Client(timeout=60.0) as client:
            r = client.post(upstream, json=test_body)
            r.raise_for_status()
            body = r.json()
            text = (body.get("choices", [{}])[0]
                    .get("message", {})
                    .get("content", ""))
            inference_ok = "ISO_OK" in text
    except Exception as e:
        inference_error = f"{type(e).__name__}: {e}"

    # Re-check outbound after inference
    after = containment.check_outbound(handle.process.pid)

    return {
        "server_id": server_id,
        "pid": handle.process.pid,
        "containment": status.to_dict(),
        "before": before.to_dict(),
        "after": after.to_dict(),
        "inference": {
            "ok": inference_ok,
            "error": inference_error,
        },
        "job_active_processes": (
            handle.job.active_process_count() if handle.job is not None else None
        ),
        "verdict": (
            "PASS"
            if (status.active and inference_ok
                and len(before.non_loopback) == 0
                and len(after.non_loopback) == 0)
            else "FAIL"
        ),
    }

@app.get("/admin/isolation/job/{server_id}", dependencies=[Depends(require_key)])
def admin_isolation_job(server_id: str) -> dict:
    handle = manager.servers.get(server_id)
    if handle is None or handle.process.poll() is not None:
        raise HTTPException(404, f"No live server with id '{server_id}'")
    if handle.job is None:
        raise HTTPException(400, "No job object attached to this server")
    return {
        "server_id": server_id,
        "pid": handle.process.pid,
        "members": handle.job.list_members(),
        "active_process_count": handle.job.active_process_count(),
    }

@app.get("/admin/orphans/scan", dependencies=[Depends(require_key)])
def admin_orphans_scan() -> dict:
    """Diagnostic: show exactly what psutil sees for llama-server processes.

    This endpoint runs the same filter logic as startup orphan cleanup,
    so it will show why a given process was or was not found.
    """
    import psutil
    target = LLAMA_SERVER.resolve()
    seen: list[dict] = []
    for p in psutil.process_iter(attrs=["pid", "name", "exe"]):
        try:
            name = (p.info.get("name") or "").lower()
            if "llama-server" not in name and "llama_server" not in name:
                continue
            exe = p.info.get("exe")
            entry = {
                "pid": p.info["pid"],
                "name": p.info.get("name"),
                "exe": exe,
                "exe_resolved": str(Path(exe).resolve()) if exe else None,
                "exe_matches_target": (Path(exe).resolve() == target) if exe else None,
                "matches_name_filter": True,
            }
            if exe is None:
                entry["reason_skipped"] = "exe_unreadable"
            elif Path(exe).resolve() != target:
                entry["reason_skipped"] = "path_mismatch"
                entry["target"] = str(target)
            else:
                entry["reason_skipped"] = None
            seen.append(entry)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return {
        "target": str(target),
        "candidates_seen": seen,
        "would_be_found": sum(1 for e in seen if e.get("reason_skipped") is None),
        "startup_orphan_report": _orphan_report.to_dict(),
    }

@app.get("/admin/downloads", dependencies=[Depends(require_key)])
def list_downloads():
    return {"downloads": downloader.list_tasks()}

@app.post("/admin/download", dependencies=[Depends(require_key)])
def start_download(url: str, filename: str, background_tasks: BackgroundTasks):
    try:
        task = downloader.start_download(url, filename)
        # We pass the coroutine to background_tasks. FastAPI handles awaiting it.
        background_tasks.add_task(downloader.execute_download, task.id)
        return task.to_dict()
    except ValueError as e:
        raise HTTPException(400, str(e))

@app.get("/admin/hf/search", dependencies=[Depends(require_key)])
async def hf_search(q: str):
    # Search for GGUF models, sorted by downloads
    url = f"https://huggingface.co/api/models?search={q}&filter=gguf&limit=20&sort=downloads&direction=-1"
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            r = await client.get(url)
            r.raise_for_status()
            data = r.json()
            return {
                "results": [
                    {
                        "id": m["id"],
                        "downloads": m.get("downloads", 0),
                        "likes": m.get("likes", 0),
                    }
                    for m in data
                ]
            }
        except Exception as e:
            raise HTTPException(502, f"Hugging Face search failed: {e}")

_HF_SPLIT_RE = _re.compile(
    r"^(?P<base>.+?)-(?P<part>\d{5})-of-(?P<total>\d{5})\.gguf$", _re.IGNORECASE
)
_HF_MMPROJ_RE = _re.compile(r"mmproj", _re.IGNORECASE)
_HF_QUANT_RE = _re.compile(
    r"(?P<quant>(?:UD-)?(?:IQ\d|Q\d|F\d+|BF\d+)(?:_[A-Za-z0-9]+)*)", _re.IGNORECASE
)


def _parse_hf_gguf_groups(files_raw: list[dict]) -> list[dict]:
    """Group HF tree listing into logical model entries.

    Handles:
      - Single-file models: qwen2.5-7b-instruct-q4_k_m.gguf
      - Split models: model-00001-of-00002.gguf + model-00002-of-00002.gguf
      - Multimodal projectors: mmproj-*.gguf (flagged is_mmproj=true)

    The returned list is sorted by total_size ascending (smallest first).
    """
    groups: dict[str, dict] = {}
    for f in files_raw:
        path = f.get("path", "")
        if not path.lower().endswith(".gguf"):
            continue
        size = int(f.get("size", 0) or 0)

        m = _HF_SPLIT_RE.match(path)
        if m:
            base = m.group("base")
            part_num = int(m.group("part"))
            total = int(m.group("total"))
            is_split = True
        else:
            base = path[:-5]  # strip .gguf
            part_num = 1
            total = 1
            is_split = False

        is_mmproj = bool(_HF_MMPROJ_RE.search(base))

        if base not in groups:
            qm = _HF_QUANT_RE.search(base)
            quant = qm.group("quant").upper() if qm else None
            groups[base] = {
                "id": base,
                "quantization": quant,
                "is_split": is_split,
                "is_mmproj": is_mmproj,
                "expected_parts": total,
                "parts": [],
                "total_size": 0,
            }
        groups[base]["parts"].append({
            "filename": path,
            "size": size,
            "part_num": part_num,
        })
        groups[base]["total_size"] += size

    result = []
    for g in groups.values():
        g["parts"].sort(key=lambda p: p["part_num"])
        g["complete"] = len(g["parts"]) == g["expected_parts"]
        result.append(g)
    return result


@app.get("/admin/hf/files", dependencies=[Depends(require_key)])
async def hf_files(repo_id: str, include_mmproj: bool = False):
    # recursive=true so we pick up files inside subdirectories
    url = (
        f"https://huggingface.co/api/models/{repo_id}/tree/main"
        f"?recursive=true&limit=1000"
    )
    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            r = await client.get(url)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            raise HTTPException(502, f"Failed to fetch repo files: {e}")

    # Only keep files (skip directory markers)
    flat_files = [f for f in data if f.get("type") == "file"]

    groups = _parse_hf_gguf_groups(flat_files)

    if not include_mmproj:
        groups = [g for g in groups if not g["is_mmproj"]]

    groups.sort(key=lambda g: g["total_size"])

    print(f"[HF] {repo_id}: {len(flat_files)} files, {len(groups)} groups after filter")
    return {"repo_id": repo_id, "files": groups}

@app.get("/admin/telemetry", dependencies=[Depends(require_key)])
def admin_telemetry() -> dict:
    return {"sensors": manager.get_telemetry_and_enforce()}

# ---------- Admin: conversations ----------

@app.get("/admin/conversations", dependencies=[Depends(require_key)])
def list_conversations() -> dict:
    return {"conversations": conv_store.list_conversations()}


@app.post("/admin/conversations", dependencies=[Depends(require_key)])
def create_conversation(
    title: str = "New Chat",
    model_id: Optional[str] = None,
) -> dict:
    return conv_store.create_conversation(title=title, model_id=model_id)


@app.get("/admin/conversations/{conv_id}", dependencies=[Depends(require_key)])
def get_conversation(conv_id: str) -> dict:
    conv = conv_store.get_conversation(conv_id)
    if conv is None:
        raise HTTPException(404, f"Conversation not found: {conv_id}")
    return conv


@app.patch("/admin/conversations/{conv_id}", dependencies=[Depends(require_key)])
def update_conversation(
    conv_id: str,
    title: Optional[str] = None,
    model_id: Optional[str] = None,
) -> dict:
    if not conv_store.update_conversation(conv_id, title=title, model_id=model_id):
        raise HTTPException(404, f"Conversation not found: {conv_id}")
    return {"status": "updated", "id": conv_id}


@app.delete("/admin/conversations/{conv_id}", dependencies=[Depends(require_key)])
def delete_conversation(conv_id: str) -> dict:
    if not conv_store.delete_conversation(conv_id):
        raise HTTPException(404, f"Conversation not found: {conv_id}")
    return {"status": "deleted", "id": conv_id}


@app.post(
    "/admin/conversations/{conv_id}/messages",
    dependencies=[Depends(require_key)],
)
def append_message(conv_id: str, role: str, content: str) -> dict:
    try:
        return conv_store.append_message(conv_id, role, content)
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.delete(
    "/admin/conversations/{conv_id}/messages",
    dependencies=[Depends(require_key)],
)
def clear_messages(conv_id: str) -> dict:
    return {"deleted": conv_store.clear_messages(conv_id)}

# ---------- Admin: LIQE benchmarks ----------

@app.post("/admin/benchmarks/run", dependencies=[Depends(require_key)])
def start_benchmark(model_id: str) -> dict:
    if manager.get_model(model_id) is None:
        raise HTTPException(404, f"Model not found: {model_id}")
    task = bench_orch.start_run(model_id)
    return task

@app.post("/admin/benchmarks/run-quality", dependencies=[Depends(require_key)])
def start_quality_benchmark(
    model_id: str,
    include_coding: bool = True,
    include_reasoning: bool = True,
) -> dict:
    if manager.get_model(model_id) is None:
        raise HTTPException(404, f"Model not found: {model_id}")
    task = bench_orch.start_quality_run(
        model_id,
        include_coding=include_coding,
        include_reasoning=include_reasoning,
    )
    return task


@app.get("/admin/benchmarks/quality/{model_id}", dependencies=[Depends(require_key)])
def get_quality_result(model_id: str) -> dict:
    result = bench_store.get_latest_quality(model_id)
    if result is None:
        raise HTTPException(404, f"No quality benchmark found for model: {model_id}")
    return result

@app.get("/admin/benchmarks/quality-leaderboard", dependencies=[Depends(require_key)])
def get_quality_leaderboard() -> dict:
    return {"leaderboard": bench_store.get_quality_leaderboard()}


@app.get("/admin/benchmarks/status/{task_id}", dependencies=[Depends(require_key)])
def get_benchmark_status(task_id: str) -> dict:
    task = bench_orch.get_task(task_id)
    if not task:
        raise HTTPException(404, f"Task not found: {task_id}")
    return task


@app.get("/admin/benchmarks/recent", dependencies=[Depends(require_key)])
def list_recent_benchmarks() -> dict:
    return {"tasks": bench_orch.list_recent()}


@app.get("/admin/benchmarks/results/{model_id}", dependencies=[Depends(require_key)])
def get_benchmark_result(model_id: str) -> dict:
    result = bench_store.get_latest(model_id)
    if result is None:
        raise HTTPException(404, f"No benchmark found for model: {model_id}")
    return result


@app.get("/admin/benchmarks/leaderboard", dependencies=[Depends(require_key)])
def get_leaderboard() -> dict:
    return {"leaderboard": bench_store.get_leaderboard()}


@app.delete("/admin/benchmarks/results/{model_id}", dependencies=[Depends(require_key)])
def clear_benchmark(model_id: str) -> dict:
    count = bench_store.delete_for_model(model_id)
    return {"deleted": count, "model_id": model_id}

# ---------- Admin: harness ----------

_harness_sessions: dict[str, HarnessSession] = {}

# Requested -c for harness spawns. Used only as a fallback when probe_server_ctx
# cannot reach the running llama-server. Must match the -c passed to manager.start.
HARNESS_CTX = 32768

def _to_display_messages(raw: list[dict]) -> list[dict]:
    """Convert raw session messages to UI-displayable format.

    Drops system + tool-result messages (tool results get folded into
    their parent assistant tool_calls as `result_preview`).
    """
    import json as _json
    display: list[dict] = []
    tool_results: dict[str, str] = {}
    for m in raw:
        if m.get("role") == "tool":
            tid = m.get("tool_call_id", "")
            content = m.get("content", "")
            tool_results[tid] = content[:200]

    for m in raw:
        role = m.get("role")
        if role == "system" or role == "tool":
            continue
        if role not in ("user", "assistant"):
            continue
        entry: dict = {"role": role, "content": m.get("content", "")}
        if m.get("tool_calls"):
            tcs = []
            for tc in m["tool_calls"]:
                fn = tc.get("function", {})
                name = fn.get("name", "")
                try:
                    args = _json.loads(fn.get("arguments", "{}"))
                except Exception:
                    args = {}
                tid = tc.get("id", "")
                tcs.append({
                    "name": name,
                    "args": args,
                    "result_preview": tool_results.get(tid, ""),
                })
            entry["tool_calls"] = tcs
        display.append(entry)
    return display


@app.post("/harness/sessions", dependencies=[Depends(require_key)])
async def harness_create_session(model_id: str, working_dir: str) -> dict:
    if model_id in [s.model_id for s in _harness_sessions.values()]:
        raise HTTPException(409, f"model {model_id} already has an active session")
    wd = Path(working_dir).resolve()
    if not wd.exists() or not wd.is_dir():
        raise HTTPException(400, f"working_dir does not exist: {working_dir}")
    try:
        handle = manager.start(model_id, threads=24, ctx=HARNESS_CTX, harness=True)
    except Exception as e:
        raise HTTPException(500, f"failed to start harness server: {e}")

    # Ask the running llama-server what context it actually allocated.
    probed = await probe_server_ctx(handle.port)
    server_ctx = probed or HARNESS_CTX

    sid = str(_uuid.uuid4())
    sess = HarnessSession(
        session_id=sid,
        model_id=model_id,
        working_dir=wd,
        port=handle.port,
        server_id=handle.id,
        server_ctx=server_ctx,
        save_fn=lambda s: conv_store.save_harness_session(
            session_id=s.session_id,
            model_id=s.model_id,
            working_dir=str(s.working_dir),
            created_at=s.created_at,
            messages=s.messages,
            read_paths=s.read_paths,
            turns_used=s.turns_used,
            last_prompt_tokens=s.last_prompt_tokens,
            context_limit=s.context_limit,
            server_ctx=s.server_ctx,
        ),
    )
    _harness_sessions[sid] = sess
    conv_store.save_harness_session(
        session_id=sid, model_id=model_id, working_dir=str(wd),
        created_at=sess.created_at, messages=sess.messages,
        read_paths=sess.read_paths, turns_used=sess.turns_used,
        last_prompt_tokens=sess.last_prompt_tokens,
        context_limit=sess.context_limit,
        server_ctx=sess.server_ctx,
    )
    return {
        "session_id": sid,
        "port": handle.port,
        "model_id": model_id,
        "server_ctx": sess.server_ctx,
        "context_limit": sess.context_limit,
    }


@app.post("/harness/sessions/{session_id}/turn", dependencies=[Depends(require_key)])
async def harness_turn(session_id: str, message: str) -> dict:
    sess = _harness_sessions.get(session_id)
    if not sess:
        raise HTTPException(404, f"session not found: {session_id}")
    return await sess.run_turn(message)


@app.get("/harness/sessions", dependencies=[Depends(require_key)])
def harness_list_sessions() -> dict:
    return {"sessions": [
        {
            "session_id": s.session_id, "model_id": s.model_id,
            "working_dir": str(s.working_dir), "port": s.port,
            "turns_used": s.turns_used, "total_prompt_tokens": s.total_prompt_tokens,
        }
        for s in _harness_sessions.values()
    ]}


@app.delete("/harness/sessions/{session_id}", dependencies=[Depends(require_key)])
def harness_close_session(session_id: str) -> dict:
    sess = _harness_sessions.pop(session_id, None)
    if not sess:
        raise HTTPException(404, f"session not found: {session_id}")
    try:
        manager.stop(sess.server_id)
    except Exception:
        pass
    return {"status": "closed", "session_id": session_id}

# ---------- list and resume ----------
@app.get("/harness/sessions/all", dependencies=[Depends(require_key)])
def harness_list_all_sessions() -> dict:
    """Return both active (in-memory) and historical (DB) sessions."""
    active = {sid for sid in _harness_sessions}
    historical = conv_store.list_harness_sessions()
    return {
        "active": [s for s in historical if s["session_id"] in active],
        "historical": [s for s in historical if s["session_id"] not in active],
    }


@app.post("/harness/sessions/{session_id}/resume", dependencies=[Depends(require_key)])
async def harness_resume_session(session_id: str) -> dict:
    # Already active in memory — re-probe in case the server was restarted.
    if session_id in _harness_sessions:
        s = _harness_sessions[session_id]
        probed = await probe_server_ctx(s.port)
        if probed:
            s.server_ctx = probed
            if s.context_limit > s.server_ctx:
                s.context_limit = s.server_ctx
            s._save()
        return {
            "session_id": session_id,
            "status": "already_active",
            "port": s.port,
            "server_ctx": s.server_ctx,
            "context_limit": s.context_limit,
        }

    # Load from SQLite
    data = conv_store.load_harness_session(session_id)
    if not data:
        raise HTTPException(404, f"session not found: {session_id}")

    # Respawn llama-server
    try:
        handle = manager.start(data["model_id"], threads=24, ctx=HARNESS_CTX, harness=True)
    except Exception as e:
        raise HTTPException(500, f"failed to respawn harness server: {e}")

    # The running server may have a different -c than when the session was saved.
    probed = await probe_server_ctx(handle.port)
    server_ctx = probed or int(data.get("server_ctx") or HARNESS_CTX)
    saved_limit = int(data.get("context_limit") or 8192)
    context_limit = min(saved_limit, server_ctx)

    sess = HarnessSession(
        session_id=session_id,
        model_id=data["model_id"],
        working_dir=Path(data["working_dir"]),
        port=handle.port,
        server_id=handle.id,
        messages=data["messages"],
        read_paths=data["read_paths"],
        turns_used=data["turns_used"],
        last_prompt_tokens=data["last_prompt_tokens"],
        server_ctx=server_ctx,
        context_limit=context_limit,
        created_at=data.get("created_at", time.time()) if "created_at" in data else None
            or (await _now()),
        save_fn=lambda s: conv_store.save_harness_session(
            session_id=s.session_id,
            model_id=s.model_id,
            working_dir=str(s.working_dir),
            created_at=data.get("created_at") or time.time(),
            messages=s.messages,
            read_paths=s.read_paths,
            turns_used=s.turns_used,
            last_prompt_tokens=s.last_prompt_tokens,
            context_limit=s.context_limit,
            server_ctx=s.server_ctx,
        ),
    )
    _harness_sessions[session_id] = sess
    sess._save()
    return {
        "session_id": session_id,
        "status": "resumed",
        "port": handle.port,
        "server_ctx": sess.server_ctx,
        "context_limit": sess.context_limit,
    }

# ---------- compaction endpoint + context-full guard---------
@app.post("/harness/sessions/{session_id}/compact", dependencies=[Depends(require_key)])
async def harness_compact(session_id: str) -> dict:
    sess = _harness_sessions.get(session_id)
    if not sess:
        raise HTTPException(404, f"session not found: {session_id}")
    return await sess.compact()

# ---------- /harness/sessions/{id}/status endpoint---------
@app.get("/harness/sessions/{session_id}/status", dependencies=[Depends(require_key)])
def harness_session_status(session_id: str) -> dict:
    sess = _harness_sessions.get(session_id)
    if not sess:
        raise HTTPException(404, f"session not found: {session_id}")
    return {
        "session_id": sess.session_id,
        "model_id": sess.model_id,
        "working_dir": str(sess.working_dir),
        "turns_used": sess.turns_used,
        "messages_count": len(sess.messages),
        "last_prompt_tokens": sess.last_prompt_tokens,
        "read_paths": sorted(sess.read_paths),
    }

@app.get("/harness/sessions/{session_id}/messages", dependencies=[Depends(require_key)])
def harness_session_messages(session_id: str) -> dict:
    sess = _harness_sessions.get(session_id)
    if sess:
        raw = sess.messages
    else:
        data = conv_store.load_harness_session(session_id)
        if not data:
            raise HTTPException(404, f"session not found: {session_id}")
        raw = data["messages"]
    return {"session_id": session_id, "messages": _to_display_messages(raw)}


# ---------- Entrypoint ----------

def main() -> None:
    import uvicorn

    cstatus = containment.verify()

    # Auto-setup: if elevated but no rule exists for this binary path,
    # create one now. This handles the case of the installer moving
    # llama-server.exe to %LOCALAPPDATA%\PrivLLM\bin, which has a new
    # path that doesn't match the rule created in dev.
    if not cstatus.active and containment.is_elevated():
        print("[startup] Containment not active but process is elevated - auto-creating firewall rule...")
        cstatus = containment.setup()
        if cstatus.active:
            print("[startup] Firewall rule created successfully.")
        else:
            print(f"[startup] Auto-setup failed: {cstatus.errors}")

    print("\n" + "=" * 64)
    print("  PrivLLM Supervisor v0.4 (audit + containment + orphan cleanup)")
    print("=" * 64)
    print(f"  Listening:    http://127.0.0.1:8079")
    print(f"  API Key:      {API_KEY}  (source: {KEY_SOURCE})")
    print(f"  Key file:     {KEY_FILE}")
    print(f"  Auditor:      {auditor.name}")
    print(f"  Containment:  {cstatus.name}")
    print(f"    active:     {cstatus.active}")
    print(f"    rule:       {cstatus.rule_present} (correct={cstatus.rule_correct})")
    print(f"    elevated:   {cstatus.elevated}")
    print(f"  Orphans:      found={_orphan_report.total_found} "
          f"killed={len(_orphan_report.killed)} kept={len(_orphan_report.kept)}")
    if not cstatus.active:
        print(f"  !! Containment not active. Run POST /admin/isolation/setup")
        print(f"     from an ELEVATED supervisor to create the rule.")
    print("=" * 64 + "\n")

    uvicorn.run(app, host="127.0.0.1", port=8079, log_level="info")

if __name__ == "__main__":
    main()