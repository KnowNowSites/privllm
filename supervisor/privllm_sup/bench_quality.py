"""LIQE Quality Benchmark — coding (HumanEval) and reasoning (GSM8K)."""
from __future__ import annotations

import re
import time
from typing import Callable, Optional

import httpx

from .manager import ModelManager
from .bench_sandbox import run_python_sandboxed, check_python_available
from .data_humaneval import HUMANEVAL_PROBLEMS
from .data_gsm8k import GSM8K_PROBLEMS


# ============================================================
# Coding benchmark — HumanEval
# ============================================================

CODING_TIMEOUT_S = 120.0
CODING_MAX_TOKENS = 512
CODING_TEMPERATURE = 0.0
SANDBOX_TIMEOUT_S = 15.0
SANDBOX_MEMORY_MB = 512


def _extract_python_code(response: str, entry_point: str) -> str:
    """Extract the function body from a model response.

    Handles:
      - ```python ... ``` fenced blocks
      - ``` ... ``` generic fenced blocks
      - Raw output that starts with 'def <entry_point>'
    """
    # Try fenced code blocks first
    fenced = re.search(
        r"```(?:python|py)?\s*\n(.*?)```",
        response, re.DOTALL | re.IGNORECASE,
    )
    if fenced:
        body = fenced.group(1)
    else:
        # Look for the function definition
        match = re.search(
            rf"def\s+{re.escape(entry_point)}\s*\(.*?(?=\ndef\s|\Z)",
            response, re.DOTALL,
        )
        body = match.group(0) if match else response

    return body.strip()


# Type aliases that appear in HumanEval prompts. We strip typing imports
# (blocked in the sandbox) and replace these with equivalent built-ins.
_TYPE_ALIAS_REPLACEMENTS = [
    (r"\bList\[", "list["),
    (r"\bDict\[", "dict["),
    (r"\bTuple\[", "tuple["),
    (r"\bSet\[", "set["),
    (r"\bFrozenSet\[", "frozenset["),
    (r"\bOptional\[", "object["),  # invalid syntax but will only appear in annotations
    (r"\bAny\b", "object"),
]


def _sanitize_for_sandbox(code: str) -> str:
    """Remove typing imports and replace typing generics with built-in equivalents.

    The sandbox blocks `sys`, `_thread`, `traceback`, etc. which `typing`
    internally imports. HumanEval prompts use `from typing import List` for
    type hints, but type hints are cosmetic at runtime. We strip them and
    rewrite generics to built-in equivalents so tests run identically.
    """
    import re as _re

    # Remove "from typing import ..." lines (single-line, no continuation)
    code = _re.sub(
        r"^\s*from\s+typing\s+import\s+.*$",
        "", code, flags=_re.MULTILINE,
    )

    # Remove "import typing" lines
    code = _re.sub(
        r"^\s*import\s+typing\s*$",
        "", code, flags=_re.MULTILINE,
    )

    # Replace typing generics with built-in equivalents
    for pattern, replacement in _TYPE_ALIAS_REPLACEMENTS:
        code = _re.sub(pattern, replacement, code)

    # Collapse any resulting 3+ blank lines
    code = _re.sub(r"\n{3,}", "\n\n", code)

    return code


def _build_test_program(prompt: str, code: str, test: str) -> str:
    """Combine prompt + model code + test harness into one runnable file.

    Handles the case where the model's output includes the full function
    signature (needs to replace the prompt), or only the body (needs to be
    appended to the prompt).
    """
    stripped = code.lstrip()
    if stripped.startswith(("def ", "from ", "import ", "class ")):
        program = code
    else:
        program = prompt + "\n" + code

    # Sanitize typing imports BEFORE combining with test harness
    program = _sanitize_for_sandbox(program)

    entry_point = _extract_entry_point(test, prompt)
    program += "\n\n" + test + "\n\ncheck(" + entry_point + ")\n"
    return program


def _extract_entry_point(test: str, prompt: str) -> str:
    """Find the function name from the prompt (safer than parsing test)."""
    match = re.search(r"def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", prompt)
    if not match:
        raise ValueError("Cannot determine entry point from prompt")
    return match.group(1)


async def _call_model(
    port: int,
    prompt: str,
    max_tokens: int,
    temperature: float,
    timeout: float,
) -> str:
    """Send a prompt to the llama-server at the given port, return text."""
    url = f"http://127.0.0.1:{port}/v1/chat/completions"
    body = {
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False,
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(url, json=body)
        r.raise_for_status()
        data = r.json()
        return data["choices"][0]["message"]["content"]


def _run_humaneval_sync(
    manager: ModelManager,
    handle,
    progress: Callable[[str], None],
) -> dict:
    """Run all HumanEval problems against a running model server."""
    import asyncio

    results = []
    passed = 0

    for i, problem in enumerate(HUMANEVAL_PROBLEMS):
        progress(f"Problem {i+1}/{len(HUMANEVAL_PROBLEMS)}: {problem['task_id']}")

        full_prompt = (
            "Complete the following Python function. Return only the complete "
            "function definition, no explanation, no markdown fences.\n\n"
            + problem["prompt"]
        )

        try:
            model_output = asyncio.run(_call_model(
                port=handle.port,
                prompt=full_prompt,
                max_tokens=CODING_MAX_TOKENS,
                temperature=CODING_TEMPERATURE,
                timeout=CODING_TIMEOUT_S,
            ))
        except Exception as e:
            results.append({
                "task_id": problem["task_id"],
                "passed": False,
                "error": f"Model call failed: {e}",
            })
            continue

        extracted = _extract_python_code(model_output, problem["entry_point"])
        if not extracted:
            results.append({
                "task_id": problem["task_id"],
                "passed": False,
                "error": "Could not extract code from response",
                "raw": model_output[:500],
            })
            continue

        try:
            test_program = _build_test_program(
                problem["prompt"], extracted, problem["test"]
            )
        except Exception as e:
            results.append({
                "task_id": problem["task_id"],
                "passed": False,
                "error": f"Failed to build test program: {e}",
            })
            continue

        sandbox_result = run_python_sandboxed(
            test_program,
            timeout_s=SANDBOX_TIMEOUT_S,
            memory_mb=SANDBOX_MEMORY_MB,
        )

        if sandbox_result["success"]:
            passed += 1
            results.append({
                "task_id": problem["task_id"],
                "passed": True,
            })
        else:
            results.append({
                "task_id": problem["task_id"],
                "passed": False,
                "error": sandbox_result.get("error") or sandbox_result["stderr"][:300],
            })

    return {
        "passed": passed,
        "total": len(HUMANEVAL_PROBLEMS),
        "score": round(passed / len(HUMANEVAL_PROBLEMS), 3) if HUMANEVAL_PROBLEMS else 0.0,
        "problems": results,
    }


# ============================================================
# Reasoning benchmark — GSM8K
# ============================================================

REASONING_TIMEOUT_S = 120.0
REASONING_MAX_TOKENS = 512
REASONING_TEMPERATURE = 0.0


def _extract_final_number(text: str) -> Optional[str]:
    """Extract the final numeric answer from a model response.

    Handles:
      - "#### 42" / "#### $42" / "#### 70,000" / "#### 6.6"
      - "the answer is 42"
      - Fallback: last numeric token in the response

    Commas in thousands are stripped before matching, and any leading
    currency symbols are ignored.
    """
    # Pre-process: strip $ and thousands separators, but keep decimal points.
    # Important: don't strip commas inside words like "hello, world" — only
    # commas that sit between two digits.
    clean = re.sub(r"(?<=\d),(?=\d{3})", "", text)

    # GSM8K canonical format: #### followed by number
    m = re.search(r"####\s*\$?\s*(-?\d+(?:\.\d+)?)", clean)
    if m:
        return m.group(1)

    # "the answer is X"
    m = re.search(
        r"(?:the\s+)?(?:final\s+)?answer\s+is[:\s]*\$?\s*(-?\d+(?:\.\d+)?)",
        clean, re.IGNORECASE,
    )
    if m:
        return m.group(1)

    # Fallback: last standalone number
    numbers = re.findall(r"-?\d+(?:\.\d+)?", clean)
    if numbers:
        return numbers[-1]

    return None


def _run_gsm8k_sync(
    manager: ModelManager,
    handle,
    progress: Callable[[str], None],
) -> dict:
    import asyncio

    results = []
    correct = 0

    for i, problem in enumerate(GSM8K_PROBLEMS):
        progress(f"Problem {i+1}/{len(GSM8K_PROBLEMS)}")

        full_prompt = (
            problem["question"]
            + "\n\nShow your work. On the last line, write the final numeric "
            + "answer in the format: #### <number>"
        )

        try:
            model_output = asyncio.run(_call_model(
                port=handle.port,
                prompt=full_prompt,
                max_tokens=REASONING_MAX_TOKENS,
                temperature=REASONING_TEMPERATURE,
                timeout=REASONING_TIMEOUT_S,
            ))
        except Exception as e:
            results.append({
                "index": i,
                "correct": False,
                "error": f"Model call failed: {e}",
            })
            continue

        extracted = _extract_final_number(model_output)
        is_correct = (
            extracted is not None
            and extracted.strip() == problem["final_answer"].strip()
        )
        if is_correct:
            correct += 1

        results.append({
            "index": i,
            "correct": is_correct,
            "expected": problem["final_answer"],
            "got": extracted,
        })

    return {
        "correct": correct,
        "total": len(GSM8K_PROBLEMS),
        "score": round(correct / len(GSM8K_PROBLEMS), 3) if GSM8K_PROBLEMS else 0.0,
        "problems": results,
    }


# ============================================================
# Public entrypoint
# ============================================================

def run_quality_benchmark(
    manager: ModelManager,
    model_id: str,
    sha256: Optional[str] = None,
    progress_cb: Optional[Callable[[str], None]] = None,
    include_coding: bool = True,
    include_reasoning: bool = True,
) -> dict:
    """Run quality benchmarks (coding + reasoning) for a model."""

    def progress(msg: str) -> None:
        if progress_cb:
            try:
                progress_cb(msg)
            except Exception:
                pass
        print(f"[QUALITY] {model_id}: {msg}")

    result = {
        "model_id": model_id,
        "sha256": sha256,
        "timestamp": time.time(),
        "coding": None,
        "reasoning": None,
        "overall_score": None,
        "error": None,
        "notes": [],
    }

    # If coding is requested but sandbox isn't available, skip coding
    # gracefully rather than failing the whole benchmark.
    if include_coding and not check_python_available():
        progress("Coding benchmark unavailable (sandbox requires dev mode). Skipping.")
        result["notes"].append(
            "Coding benchmark skipped: sandbox needs a standalone Python interpreter "
            "(available in dev mode only, until v0.4.1 bundles sandbox-python.exe)."
        )
        include_coding = False

    if not include_coding and not include_reasoning:
        result["error"] = "Nothing to run: coding unavailable and reasoning disabled."
        return result

    # Stop any existing server for a clean start
    existing = manager.find_by_model(model_id)
    if existing is not None:
        progress("Stopping existing server...")
        manager.stop(existing.id)
        time.sleep(1.0)

    # Start the model
    progress("Starting model...")
    try:
        handle = manager.start(model_id, ctx=2048, allow_warn=True)
    except Exception as e:
        result["error"] = f"Failed to start model: {e}"
        return result

    try:
        if include_coding:
            progress("Running coding benchmark (HumanEval, 5 problems)...")
            result["coding"] = _run_humaneval_sync(manager, handle, progress)

        if include_reasoning:
            progress("Running reasoning benchmark (GSM8K, 10 problems)...")
            result["reasoning"] = _run_gsm8k_sync(manager, handle, progress)

        # Overall = average of available scores
        scores = []
        if result["coding"] is not None:
            scores.append(result["coding"]["score"])
        if result["reasoning"] is not None:
            scores.append(result["reasoning"]["score"])
        if scores:
            result["overall_score"] = round(sum(scores) / len(scores), 3)

    finally:
        progress("Stopping model...")
        try:
            manager.stop(handle.id)
        except Exception:
            pass

    progress(f"Done: overall={result.get('overall_score')}")
    return result