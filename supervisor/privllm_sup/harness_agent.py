"""Agent loop for the harness. Runs tool-call / tool-result cycles until final answer."""
from __future__ import annotations

import json
import time
import os as _os
import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import httpx

from .harness_tools import TOOL_SCHEMAS, execute_tool, serialize_tool_result
from .harness_permissions import log_tool_call

_LOG_ROOT = Path(_os.environ.get("PRIVLLM_HOME", r"C:\Dev\privllm")) / "logs"


class LlamaError(Exception):
    def __init__(self, status: int, code: str, message: str, body: str):
        super().__init__(f"llama call failed: HTTP {status} {code}: {message[:300]}")
        self.status = status
        self.code = code
        self.message = message
        self.body = body

    @property
    def is_context_overflow(self) -> bool:
        hay = f"{self.code} {self.message} {self.body}".lower()
        return self.status == 400 and (
            "exceed_context_size" in hay
            or "exceeds the available context" in hay
            or "context size" in hay
        )


SYSTEM_PROMPT = """You are a coding assistant. You work in a repository directory. You must verify before modifying.

Tools:
- read_file(path, offset?, limit?): Read up to `limit` lines from `offset`.
- search(pattern, path?, glob?): Search for a regex pattern. Returns paths + line numbers — use this before read_file.
- edit_file(path, old_str, new_str): Replace exactly one occurrence of old_str with new_str. old_str must match exactly once. File must have been read in this session first.
- write_file(path, content): Create a NEW file. Refuses if path exists — use edit_file for existing files.
- bash(command, timeout_ms?): Run ONE shell command. No chaining, no pipes, no redirects. Forbidden chars: ; | & ` $ > < % ^. Output capped at ~500 tokens.

Rules:
1. Search before reading. Locate code with search; read the exact region.
2. Never edit a file you have not read in this session.
3. For edits, use edit_file with a unique context string. Never use write_file to modify existing files.
4. Use bash for tests, git read commands, and info queries. Never chain commands with `;` `&&` `||` `|`. For long output, use tool flags (e.g. `git log -20` not `git log | head -20`).
5. Run relevant tests after edits. Report pass/fail with counts.
6. If a command times out or errors, report the exact error. Do not retry blindly.
7. If you need to install a package or fetch network resources, stop and ask first.
8. Final message: bullet list of what you found or changed. No preamble.

Repository mapping:
- Use list_dir(".", depth=2) once to see the top-level tree.
  Do not run `dir` for each subdirectory.
- Use search(pattern, path, glob) to locate specific code.
  Returns paths and line numbers, not full file content.
- Read only the files you need. Do not re-read SKILL.md or any other file
  unless it changed.
- Batch independent read_file calls in one assistant message when possible.

Long reports:
- For a long output file, prefer ONE write_file call with the complete
  content. Aim for the whole file in one call.
- If a single write_file cannot fit, split across append_file calls.
  Never restart or duplicate content already written.
- Each write_file / append_file call can carry up to ~15000 tokens of
  content. Do NOT artificially shorten a section — if the plan needs
  10K tokens, emit 10K tokens.
- After each write_file / append_file, the file-content argument is
  pruned from context (replaced with a length marker). The file on disk
  is authoritative.
- DO NOT stop with "I've written X, let me know if you want more." Keep
  appending until every requested item is in the file. If you were
  interrupted by an output-length limit, your next message should be
  the NEXT chunk of content, not a restart or an apology.
"""

MAX_TURNS = 64
MAX_AUTO_CONTINUATIONS = 3
MAX_RESPONSE_TOKENS = 16384
WRITE_DEADLINE = 20
READ_TOOLS = {"read_file", "search", "list_dir", "bash"}
WRITE_TOOLS = {"write_file", "append_file", "edit_file"}

# Elastic budget configuration.
# DEFAULT_SERVER_CTX MUST match llama-server's -c flag. When you raise the
# spawn to -c 32768, pass server_ctx=32768 to HarnessSession (or bump here).
DEFAULT_SERVER_CTX = 16384
# Soft budget the session starts with. Grows x2 up to server_ctx on demand.
DEFAULT_CONTEXT_LIMIT = 8192
# Hard cap on any single response. Stops the model trying to write a huge file
# in one tool call.

# Budget reserved before the next request: one tool result + one reply + slack.
TOOL_RESULT_BUDGET = 1000
TOOL_CALL_MAX_TOKENS = 1024
SAFETY_MARGIN = 500


def _estimate_tokens(s: str) -> int:
    return max(1, len(s or "") // 4)

async def probe_server_ctx(port: int, timeout_s: float = 30.0) -> int | None:
    """Ask a running llama-server for its effective per-request context size.

    Returns None if the server is not reachable yet or exposes no n_ctx.
    This is the value llama.cpp will enforce in its 400 error, which may be
    lower than the -c you requested if the server auto-shrunk to fit VRAM.
    """
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + timeout_s

    async with httpx.AsyncClient(timeout=5.0) as client:
        # Primary source: GET /props.
        # default_generation_settings.n_ctx is the per-slot context.
        while time.monotonic() < deadline:
            try:
                r = await client.get(f"{base}/props")
                if r.status_code == 200:
                    data = r.json()
                    dgs = data.get("default_generation_settings") or {}
                    for candidate in (dgs.get("n_ctx"), data.get("n_ctx")):
                        if isinstance(candidate, int) and candidate > 0:
                            return candidate
            except Exception:
                pass
            await asyncio.sleep(0.5)

        # Fallback: GET /slots, which reports n_ctx per slot.
        # Disabled if the server was started with --no-slots.
        try:
            r = await client.get(f"{base}/slots")
            if r.status_code == 200:
                slots = r.json()
                vals = [
                    s["n_ctx"] for s in slots
                    if isinstance(s, dict) and isinstance(s.get("n_ctx"), int)
                ]
                if vals:
                    return max(vals)
        except Exception:
            pass

    return None


@dataclass
class HarnessSession:
    session_id: str
    model_id: str
    working_dir: Path
    port: int
    server_id: str
    messages: list[dict] = field(default_factory=list)
    turns_used: int = 0
    total_prompt_tokens: int = 0
    read_paths: set[str] = field(default_factory=set)
    last_prompt_tokens: int = 0
    pending_tokens: int = 0
    server_ctx: int = DEFAULT_SERVER_CTX
    context_limit: int = DEFAULT_CONTEXT_LIMIT
    original_task: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    save_fn: Optional[Callable[["HarnessSession"], None]] = None

    def __post_init__(self) -> None:
        if not self.messages:
            self.messages.append({"role": "system", "content": SYSTEM_PROMPT})
        # Clamp soft budget to the spawn ceiling.
        if self.context_limit > self.server_ctx:
            self.context_limit = self.server_ctx

    def _save(self) -> None:
        if self.save_fn:
            try:
                self.save_fn(self)
            except Exception as e:
                print(f"[harness] save failed: {e}")
    def _prune_tool_call_args(self, msg: dict) -> int:
        """Prune large tool-call args in place. Returns total bytes pruned."""
        total_pruned = 0
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            raw = fn.get("arguments", "")
            if len(raw) < 600:
                continue
            try:
                args = json.loads(raw)
            except Exception:
                continue
            changed = False
            for key in ("content", "new_str", "old_str"):
                v = args.get(key)
                if isinstance(v, str) and len(v) > 200:
                    args[key] = f"<{len(v)} chars not retained; see file on disk>"
                    changed = True
            if changed:
                new_raw = json.dumps(args, ensure_ascii=False)
                total_pruned += len(raw) - len(new_raw)
                fn["arguments"] = new_raw
        return total_pruned

    # ------------------------------------------------------------------ budget

    def _max_tokens_for_call(self) -> int:
        """Dynamic response ceiling — scales with server_ctx and shrinks with
        remaining room. At server_ctx=16K: ceiling=4096. At 32K: 8192.
        Never returns more than what fits after the prompt."""
        used = self.last_prompt_tokens + self.pending_tokens
        room = self.server_ctx - used - SAFETY_MARGIN
        dynamic_cap = max(2048, min(self.server_ctx - 2048, MAX_RESPONSE_TOKENS))
        return max(256, min(dynamic_cap, room))

    def _needs_compact(self, extra: int = 0) -> bool:
        """True when the next request would push us past the soft budget."""
        projected = self.last_prompt_tokens + self.pending_tokens + extra
        reserve = TOOL_RESULT_BUDGET + TOOL_CALL_MAX_TOKENS + SAFETY_MARGIN
        return projected + reserve > self.context_limit

    def _session_has_written(self) -> bool:
        for m in self.messages:
            if m.get("role") == "assistant":
                for tc in m.get("tool_calls") or []:
                    fn = tc.get("function", {})
                    if fn.get("name") in WRITE_TOOLS:
                        return True
        return False

    def _session_read_count(self) -> int:
        n = 0
        for m in self.messages:
            if m.get("role") == "assistant":
                for tc in m.get("tool_calls") or []:
                    fn = tc.get("function", {})
                    if fn.get("name") in READ_TOOLS:
                        n += 1
        return n

    async def _make_room(self, extra: int = 0) -> bool:
        """Grow the soft budget if we have headroom; compact at the ceiling.
        Returns True if room was made (or wasn't needed)."""
        if not self._needs_compact(extra):
            return True
        if self.context_limit < self.server_ctx:
            self.context_limit = min(self.context_limit * 2, self.server_ctx)
            self._save()
            if not self._needs_compact(extra):
                return True
        await self.compact()
        return not self._needs_compact(extra)

    # ------------------------------------------------------------------ llama

    async def _call_llama(
        self,
        *,
        include_tools: bool = True,
        max_tokens: int | None = None,
    ) -> dict:
        url = f"http://127.0.0.1:{self.port}/v1/chat/completions"
        if max_tokens is None:
            max_tokens = self._max_tokens_for_call()

        body: dict[str, Any] = {
            "messages": self.messages,
            "max_tokens": max_tokens,
            "temperature": 0.2,
            "stream": False,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if include_tools:
            body["tools"] = TOOL_SCHEMAS
            body["tool_choice"] = "auto"

        async with httpx.AsyncClient(timeout=1200.0) as client:
            r = await client.post(url, json=body)

        if r.status_code >= 400:
            raw = r.text[:4000]
            try:
                err = r.json().get("error") or {}
            except Exception:
                err = {}
            raise LlamaError(
                status=r.status_code,
                code=str(err.get("code", r.status_code)),
                message=str(err.get("message", raw[:500])),
                body=raw,
            )

        return r.json()

    # ------------------------------------------------------------------- turn

    async def run_turn(self, user_message: str) -> dict:
        # Make room for the user message itself.
        user_extra = _estimate_tokens(user_message) + 32
        if not await self._make_room(extra=user_extra):
            self._save()
            return {
                "error": (
                    f"Context full and compaction insufficient "
                    f"(limit={self.context_limit}, ceiling={self.server_ctx})"
                ),
                "context_tokens": self.last_prompt_tokens,
                "context_limit": self.context_limit,
                "server_ctx": self.server_ctx,
                "requires_compact": True,
            }

        self.messages.append({"role": "user", "content": user_message})
        self.pending_tokens += user_extra

        # --- NEW: top-of-turn write reminder ---
        if (not self._session_has_written()
                and self._session_read_count() >= WRITE_DEADLINE):
            self.messages.append({
                "role": "user",
                "content": (
                    "[system] This session already has "
                    f"{self._session_read_count()} read calls and 0 writes. "
                    "STOP reading. You have enough information. Write the "
                    "requested file NOW with write_file or append_file. "
                    "Do not call read_file, search, list_dir, or bash again "
                    "until the file exists."
                ),
            })
            self.pending_tokens += _estimate_tokens(
                self.messages[-1]["content"]
            ) + 32
        # --- END ---

        if self.original_task is None:
            self.original_task = user_message

        turn_start = time.time()
        tool_calls_made: list[dict] = []
        turns_this_request = 0
        retried_overflow = False
        auto_continuations = 0

        while turns_this_request < MAX_TURNS:
            turns_this_request += 1

            # Proactive growth/compaction before the next request.
            if not await self._make_room():
                self._save()
                return {
                    "error": "context full mid-loop",
                    "tool_calls": tool_calls_made,
                    "turns": turns_this_request,
                    "context_limit": self.context_limit,
                    "server_ctx": self.server_ctx,
                }

            try:
                response = await self._call_llama()
            except LlamaError as e:
                if e.is_context_overflow and not retried_overflow:
                    retried_overflow = True
                    turns_this_request -= 1
                    result = await self.compact()
                    if not result.get("compacted"):
                        self._save()
                        return {
                            "error": f"context overflow and cannot compact: {e}",
                            "tool_calls": tool_calls_made,
                            "turns": turns_this_request,
                        }
                    continue
                self._save()
                return {
                    "error": str(e),
                    "tool_calls": tool_calls_made,
                    "turns": turns_this_request,
                }

            # Token accounting: usage is standard; fall back to timings.
            usage = response.get("usage") or {}
            if usage.get("prompt_tokens") is not None:
                self.total_prompt_tokens += int(usage["prompt_tokens"])
                self.last_prompt_tokens = int(usage["prompt_tokens"]) + int(
                    usage.get("completion_tokens", 0) or 0
                )
            else:
                timings = response.get("timings", {}) or {}
                pn = int(timings.get("prompt_n", 0) or 0)
                cn = int(timings.get("cache_n", 0) or 0)
                dn = int(timings.get("predicted_n", 0) or 0)
                self.total_prompt_tokens += pn
                self.last_prompt_tokens = pn + cn + dn

            finish = (response["choices"][0].get("finish_reason") or "").lower()
            msg = response["choices"][0]["message"]
            self.pending_tokens = 0
            self.turns_used += 1

            # ---- Final answer OR output-length truncation ----
            if not msg.get("tool_calls"):
                content = msg.get("content", "")
                self.messages.append({"role": "assistant", "content": content})

                if finish == "length" and auto_continuations < MAX_AUTO_CONTINUATIONS:
                    auto_continuations += 1
                    self.messages.append({
                        "role": "user",
                        "content": (
                            "[system] Your previous message was truncated by the "
                            "output token limit. Continue from exactly where you "
                            "left off. Do NOT restart, do NOT repeat, do NOT "
                            "say 'as I was saying'. If you were writing a file, "
                            "use append_file with the NEXT chunk (~3000 tokens "
                            "of content per call). If you were writing a "
                            "summary to the user, finish that summary."
                        ),
                    })
                    self.pending_tokens += _estimate_tokens(
                        self.messages[-1]["content"]
                    ) + 32
                    self._save()
                    continue

                self._save()
                return {
                    "response": content,
                    "tool_calls": tool_calls_made,
                    "turns": turns_this_request,
                    "duration_s": round(time.time() - turn_start, 2),
                    "total_prompt_tokens": self.total_prompt_tokens,
                    "last_prompt_tokens": self.last_prompt_tokens,
                    "context_limit": self.context_limit,
                    "server_ctx": self.server_ctx,
                    "finish_reason": finish,
                    "auto_continuations": auto_continuations,
                }

            # Tool-call round
            self.messages.append(msg)
            for tc in msg["tool_calls"]:
                fn = tc["function"]
                name = fn["name"]
                raw_args = fn.get("arguments", "")
                try:
                    args = json.loads(raw_args)
                    args_ok = True
                except json.JSONDecodeError:
                    args = {}
                    args_ok = False

                # Priority 1: write deadline — refuse read tools after 20 reads
                # with no writes in the session. Stronger than the prompt: the
                # read literally cannot execute.
                if (not self._session_has_written()
                        and self._session_read_count() >= WRITE_DEADLINE
                        and name in READ_TOOLS):
                    result = {
                        "error": (
                            f"Read budget exhausted "
                            f"({self._session_read_count()} reads, 0 writes). "
                            f"Call write_file or append_file NOW. "
                            f"Do not read any more files."
                        )
                    }

                # Priority 2: truncated args — the response hit the output
                # token limit mid-tool-call, so the JSON is incomplete. Do
                # NOT execute with empty args. Inject a tool result telling
                # the model to re-emit shorter.
                elif not args_ok and finish == "length":
                    self.messages.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": json.dumps({
                            "error": (
                                "Your tool call arguments were truncated by the "
                                "output token limit before the JSON closed. "
                                "Re-emit the same tool call with SHORTER content "
                                "— aim ~3000 tokens (~9000 chars) per call. "
                                "If writing a long file, split across multiple "
                                "append_file calls."
                            )
                        }),
                    })
                    continue

                # Normal execution
                else:
                    result = execute_tool(
                        name, args, self.working_dir, self.read_paths
                    )

                # Track successful read for read-before-edit enforcement.
                # Refusals have an "error" key, so this branch skips them —
                # correct, we don't want to add unread files to read_paths.
                if name == "read_file" and "error" not in result:
                    try:
                        resolved = (self.working_dir / args.get("path", "")).resolve()
                        norm = str(resolved.relative_to(self.working_dir.resolve()))
                        self.read_paths.add(norm)
                    except Exception:
                        pass

                log_tool_call(self.session_id, name, args, result, _LOG_ROOT)

                tool_calls_made.append({
                    "name": name,
                    "args": args,
                    "result_preview": json.dumps(result)[:200],
                })
                self.messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": serialize_tool_result(result),
                })

            # Estimate what the tool results just added to the prompt.
            for m in self.messages[-len(msg["tool_calls"]):]:
                if m.get("role") == "tool":
                    self.pending_tokens += _estimate_tokens(m.get("content", "")) + 32

            pruned = self._prune_tool_call_args(msg)
            if pruned > 0:
                # last_prompt_tokens was set as prompt + completion. The
                # completion included the now-pruned content. Reduce the
                # estimate by the pruned token count so _needs_compact
                # reflects the real next-prompt size.
                self.last_prompt_tokens = max(
                    0, self.last_prompt_tokens - pruned // 4
                )

            self._save()

        # Max turns exceeded — one wrap-up turn without tools so the model
        # can tell us what it did, instead of an empty response.
        summary = ""
        try:
            wrap = await self._call_llama(include_tools=False, max_tokens=512)
            summary = wrap["choices"][0]["message"].get("content", "") or ""
        except Exception as e:
            summary = f"(wrap-up turn failed: {e})"

        self._save()
        return {
            "error": f"max_turns ({MAX_TURNS}) exceeded without final answer",
            "response": summary,
            "tool_calls": tool_calls_made,
            "turns": turns_this_request,
            "context_limit": self.context_limit,
            "server_ctx": self.server_ctx,
            "finish_reason": "max_turns",
            "auto_continuations": auto_continuations,
        }

    # --------------------------------------------------------------- compact

    async def compact(self) -> dict:
        """Summarize the oldest messages; keep the tail; preserve the task."""
        old_count = len(self.messages)
        if old_count <= 6:
            return {
                "compacted": False,
                "reason": "not enough history",
                "messages": old_count,
            }

        system_msg = self.messages[0]
        history = self.messages[1:]

        # Keep the last 4 messages, but never start the tail with a `tool`
        # message — that would orphan a tool_call_id and can break templates.
        keep_start = max(0, len(history) - 4)
        while keep_start > 0 and history[keep_start].get("role") == "tool":
            keep_start -= 1
        to_keep = history[keep_start:]
        to_summarize = history[:keep_start]

        summary_prompt = (
            "Summarize this conversation concisely to preserve context. "
            "Keep all file paths, tool call results, and key facts. "
            "Under 400 words. Reply with only the summary, no preamble."
        )
        if self.original_task:
            summary_prompt = (
                f"The ORIGINAL TASK the user asked for was:\n"
                f"{self.original_task}\n\n" + summary_prompt
            )

        # Include tool-call names/args in the text so summaries don't forget
        # which files were read or edited.
        lines: list[str] = []
        for m in to_summarize:
            content = (m.get("content") or "")[:500]
            tc_desc = ""
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function", {})
                tc_desc += (
                    f" TOOL_CALL {fn.get('name')}"
                    f"({(fn.get('arguments') or '')[:160]})"
                )
            lines.append(f"[{m.get('role', '?')}] {content}{tc_desc}")
        convo_text = "\n".join(lines)

        temp_messages = list(self.messages)
        self.messages = [
            system_msg,
            {"role": "user", "content": summary_prompt + "\n\n" + convo_text},
        ]

        try:
            # No tools during summarization — otherwise the model may answer
            # with a tool call and the summary comes back empty.
            response = await self._call_llama(include_tools=False, max_tokens=512)
            summary = response["choices"][0]["message"].get("content", "")
        except Exception as e:
            self.messages = temp_messages
            return {"compacted": False, "error": str(e)}

        new_messages: list[dict] = [
            system_msg,
            {
                "role": "user",
                "content": f"[Prior conversation summary]\n\n{summary}",
            },
        ]
        # Ensure no two assistant messages in a row when re-attaching the tail.
        if not to_keep or to_keep[0].get("role") == "user":
            new_messages.append({
                "role": "assistant",
                "content": "Understood. Continuing from here.",
            })
        new_messages.extend(to_keep)
        self.messages = new_messages

        self.last_prompt_tokens = 0
        self.pending_tokens = 0
        self._save()

        return {
            "compacted": True,
            "messages_before": old_count,
            "messages_after": len(self.messages),
            "summary_est_tokens": len(summary) // 4,
        }