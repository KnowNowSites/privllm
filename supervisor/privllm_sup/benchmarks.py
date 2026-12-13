"""LIQE Orchestrator — runs benchmarks in the background and tracks status."""
from __future__ import annotations

import threading
import time
import uuid
from typing import Optional

from .bench_store import BenchmarkStore
from .bench_perf import run_perf_benchmark
from .manager import ModelManager
from .bench_quality import run_quality_benchmark

class BenchmarkOrchestrator:
    def __init__(self, manager: ModelManager, store: BenchmarkStore) -> None:
        self.manager = manager
        self.store = store
        self.tasks: dict[str, dict] = {}
        self._lock = threading.Lock()

    def start_run(self, model_id: str) -> dict:
        task_id = str(uuid.uuid4())
        with self._lock:
            self.tasks[task_id] = {
                "task_id": task_id,
                "model_id": model_id,
                "kind": "perf",
                "status": "queued",
                "progress": "Queued",
                "started_at": time.time(),
                "finished_at": None,
                "result": None,
                "error": None,
            }

        thread = threading.Thread(
            target=self._run_worker, args=(task_id, model_id), daemon=True
        )
        thread.start()
        return self.tasks[task_id]

    def start_quality_run(
        self, model_id: str, include_coding: bool = True, include_reasoning: bool = True
    ) -> dict:
        task_id = str(uuid.uuid4())
        with self._lock:
            self.tasks[task_id] = {
                "task_id": task_id,
                "model_id": model_id,
                "kind": "quality",
                "status": "queued",
                "progress": "Queued",
                "started_at": time.time(),
                "finished_at": None,
                "result": None,
                "error": None,
            }

        thread = threading.Thread(
            target=self._run_quality_worker,
            args=(task_id, model_id, include_coding, include_reasoning),
            daemon=True,
        )
        thread.start()
        return self.tasks[task_id]

    def _run_quality_worker(
        self, task_id: str, model_id: str,
        include_coding: bool, include_reasoning: bool,
    ) -> None:
        task = self.tasks.get(task_id)
        if not task:
            return

        def progress(msg: str) -> None:
            task["progress"] = msg

        try:
            task["status"] = "running"

            # Get SHA for reproducibility
            sha256 = None
            cached_report = self.manager.get_cached_report(model_id)
            if cached_report is not None:
                sha256 = cached_report.sha256

            result = run_quality_benchmark(
                self.manager, model_id,
                sha256=sha256, progress_cb=progress,
                include_coding=include_coding,
                include_reasoning=include_reasoning,
            )

            if result.get("error"):
                task["status"] = "error"
                task["error"] = result["error"]
            else:
                task["status"] = "completed"
                self.store.save_quality_result(result)
            task["result"] = result
        except Exception as e:
            task["status"] = "error"
            task["error"] = f"{type(e).__name__}: {e}"
        finally:
            task["finished_at"] = time.time()

    def _run_worker(self, task_id: str, model_id: str) -> None:
        task = self.tasks.get(task_id)
        if not task:
            return

        def progress(msg: str) -> None:
            task["progress"] = msg

        try:
            task["status"] = "running"
            # Get SHA-256 from the audit cache for reproducibility
            sha256 = None
            cached_report = self.manager.get_cached_report(model_id)
            if cached_report is not None:
                sha256 = cached_report.sha256

            result = run_perf_benchmark(
                self.manager, model_id, sha256=sha256, progress_cb=progress
            )
            if result.get("error"):
                task["status"] = "error"
                task["error"] = result["error"]
            else:
                task["status"] = "completed"
                self.store.save_result(result)
            task["result"] = result
        except Exception as e:
            task["status"] = "error"
            task["error"] = f"{type(e).__name__}: {e}"
        finally:
            task["finished_at"] = time.time()

    def get_task(self, task_id: str) -> Optional[dict]:
        return self.tasks.get(task_id)

    def list_recent(self, limit: int = 20) -> list[dict]:
        items = sorted(
            self.tasks.values(), key=lambda t: t["started_at"], reverse=True
        )
        return items[:limit]