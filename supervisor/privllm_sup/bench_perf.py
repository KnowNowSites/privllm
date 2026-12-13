"""LIQE Performance Benchmark — measures load time, TTFT, tok/s, RAM, stability."""
from __future__ import annotations

import threading
import time
from typing import Callable, Optional

import httpx
import psutil

from .manager import ModelManager


# Thresholds (from the decisions we made together)
PASS_TOK_S = 8.0
WARN_TOK_S = 3.0
PASS_TTFT_S = 2.0
WARN_TTFT_S = 10.0
PASS_LOAD_S = 30.0
WARN_LOAD_S = 120.0

BENCH_PROMPT = (
    "Write a concise 200-word explanation of how a modern CPU executes an "
    "instruction, from fetch to writeback. Do not use markdown."
)
BENCH_MAX_TOKENS = 250
BENCH_CTX = 2048
BENCH_TIMEOUT_S = 180.0


def _classify(value: float, pass_thr: float, warn_thr: float, higher_is_better: bool) -> str:
    """Returns 'PASS', 'WARN', or 'FAIL' for a single metric."""
    if higher_is_better:
        if value >= pass_thr:
            return "PASS"
        if value >= warn_thr:
            return "WARN"
        return "FAIL"
    else:
        # lower is better
        if value <= pass_thr:
            return "PASS"
        if value <= warn_thr:
            return "WARN"
        return "FAIL"


def _overall_verdict(metrics: dict) -> str:
    """PASS only if all metrics pass; FAIL if any fail; else WARN."""
    severities = [v["verdict"] for v in metrics.values() if v["verdict"]]
    if any(s == "FAIL" for s in severities):
        return "FAIL"
    if any(s == "WARN" for s in severities):
        return "WARN"
    return "PASS"


def run_perf_benchmark(
    manager: ModelManager,
    model_id: str,
    sha256: Optional[str] = None,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> dict:
    """Run the full performance benchmark for a model. Returns a result dict."""

    def progress(msg: str) -> None:
        if progress_cb:
            try:
                progress_cb(msg)
            except Exception:
                pass
        print(f"[BENCH] {model_id}: {msg}")

    result: dict = {
        "model_id": model_id,
        "sha256": sha256,
        "timestamp": time.time(),
        "load_time_s": None,
        "ttft_s": None,
        "gen_speed_tps": None,
        "peak_ram_mb": None,
        "stability": "unknown",
        "verdict": None,
        "details": {"metrics": {}},
        "error": None,
    }

    # 1. Ensure model is not already running for this benchmark
    #    (we want to measure cold load)
    existing = manager.find_by_model(model_id)
    if existing is not None:
        progress("Stopping existing server for a fresh load test...")
        manager.stop(existing.id)
        time.sleep(1.0)

    # 2. Start the model and measure load time
    progress("Starting model...")
    t_load_start = time.time()
    try:
        handle = manager.start(model_id, ctx=BENCH_CTX, allow_warn=True)
    except Exception as e:
        result["error"] = f"Failed to start model: {e}"
        result["stability"] = "fail"
        result["verdict"] = "FAIL"
        return result

    load_time = time.time() - t_load_start
    result["load_time_s"] = round(load_time, 2)
    progress(f"Model loaded in {load_time:.1f}s")

    # 3. Watch RAM in the background while we generate
    peak_ram_mb = 0.0
    stop_watch = threading.Event()

    def ram_watcher(pid: int) -> None:
        nonlocal peak_ram_mb
        try:
            p = psutil.Process(pid)
            while not stop_watch.is_set():
                try:
                    rss = p.memory_info().rss / (1024 * 1024)
                    if rss > peak_ram_mb:
                        peak_ram_mb = rss
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    return
                time.sleep(0.1)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    watcher = threading.Thread(target=ram_watcher, args=(handle.process.pid,), daemon=True)
    watcher.start()

    # 4. Send the benchmark prompt and measure TTFT + tok/s
    url = f"http://127.0.0.1:{handle.port}/v1/chat/completions"
    body = {
        "messages": [{"role": "user", "content": BENCH_PROMPT}],
        "max_tokens": BENCH_MAX_TOKENS,
        "temperature": 0.0,
        "stream": True,
    }

    progress("Running benchmark prompt...")
    ttft = None
    t_first_token = None
    t_last_token = None
    token_count = 0

    try:
        t_request_start = time.time()
        with httpx.Client(timeout=BENCH_TIMEOUT_S) as client:
            with client.stream("POST", url, json=body) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    payload = line[6:].strip()
                    if payload == "[DONE]":
                        break
                    if t_first_token is None:
                        t_first_token = time.time()
                        ttft = t_first_token - t_request_start
                    # Each SSE chunk contains 1 token delta for most models
                    token_count += 1
                    t_last_token = time.time()

        if t_first_token is None or t_last_token is None or token_count < 2:
            result["stability"] = "fail"
            result["error"] = "No tokens received"
        else:
            result["ttft_s"] = round(ttft, 3)
            gen_duration = t_last_token - t_first_token
            if gen_duration > 0:
                result["gen_speed_tps"] = round(token_count / gen_duration, 2)
            result["stability"] = "pass"
    except httpx.TimeoutException:
        result["stability"] = "fail"
        result["error"] = f"Timeout after {BENCH_TIMEOUT_S}s"
    except Exception as e:
        result["stability"] = "fail"
        result["error"] = f"{type(e).__name__}: {e}"

    stop_watch.set()
    watcher.join(timeout=2.0)
    result["peak_ram_mb"] = round(peak_ram_mb, 1)

    # 5. Stop the model cleanly
    progress("Stopping model...")
    try:
        manager.stop(handle.id)
    except Exception:
        pass

    # 6. Compute per-metric verdicts
    metrics: dict = {}
    if result["load_time_s"] is not None:
        metrics["load_time"] = {
            "value": result["load_time_s"],
            "verdict": _classify(result["load_time_s"], PASS_LOAD_S, WARN_LOAD_S, False),
        }
    if result["ttft_s"] is not None:
        metrics["ttft"] = {
            "value": result["ttft_s"],
            "verdict": _classify(result["ttft_s"], PASS_TTFT_S, WARN_TTFT_S, False),
        }
    if result["gen_speed_tps"] is not None:
        metrics["gen_speed"] = {
            "value": result["gen_speed_tps"],
            "verdict": _classify(result["gen_speed_tps"], PASS_TOK_S, WARN_TOK_S, True),
        }
    metrics["stability"] = {
        "value": result["stability"],
        "verdict": "PASS" if result["stability"] == "pass" else "FAIL",
    }

    result["details"]["metrics"] = metrics
    result["details"]["prompt"] = BENCH_PROMPT
    result["details"]["max_tokens"] = BENCH_MAX_TOKENS
    result["details"]["ctx"] = BENCH_CTX

    if result["error"]:
        result["verdict"] = "FAIL"
    else:
        result["verdict"] = _overall_verdict(metrics)

    progress(f"Done: {result['verdict']} ({result.get('gen_speed_tps', '?')} tok/s)")
    return result