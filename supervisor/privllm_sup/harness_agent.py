"""Agent loop for the harness. Runs tool-call / tool-result cycles until final answer."""
from __future__ import annotations

import json
import time
import os as _os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import httpx

from .harness_tools import TOOL_SCHEMAS, execute_tool, serialize_tool_result
from .harness_permissions import log_tool_call

_LOG_ROOT = Path(_os.environ.get("PRIVLLM_HOME", r"C:\Dev\privllm")) / "logs"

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
"""

MAX_TURNS = 12
COMPACT_THRESHOLD = 14500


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
    created_at: float = field(default_factory=time.time)
    save_fn: Optional[Callable[["HarnessSession"], None]] = None

    def __post_init__(self) -> None:
        if not self.messages:
            self.messages.append({"role": "system", "content": SYSTEM_PROMPT})

    def _save(self) -> None:
        if self.save_fn:
            try:
                self.save_fn(self)
            except Exception as e:
                print(f"[harness] save failed: {e}")

    async def _call_llama(self) -> dict:
        url = f"http://127.0.0.1:{self.port}/v1/chat/completions"
        body = {
            "messages": self.messages,
            "tools": TOOL_SCHEMAS,
            "tool_choice": "auto",
            "max_tokens": 1024,
            "temperature": 0.2,
            "stream": False,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        async with httpx.AsyncClient(timeout=600.0) as client:
            r = await client.post(url, json=body)
            r.raise_for_status()
            return r.json()

    async def run_turn(self, user_message: str) -> dict:
        # Context guard — checked BEFORE appending the user message
        if self.last_prompt_tokens > COMPACT_THRESHOLD:
            return {
                "error": (
                    f"Context window nearly full ({self.last_prompt_tokens} tokens). "
                    f"Run /compact before continuing."
                ),
                "context_tokens": self.last_prompt_tokens,
                "context_limit": 16384,
                "requires_compact": True,
            }

        self.messages.append({"role": "user", "content": user_message})
        turn_start = time.time()
        tool_calls_made: list[dict] = []
        turns_this_request = 0

        while turns_this_request < MAX_TURNS:
            turns_this_request += 1

            try:
                response = await self._call_llama()
            except Exception as e:
                self._save()
                return {
                    "error": f"llama call failed: {e}",
                    "tool_calls": tool_calls_made,
                    "turns": turns_this_request,
                }

            timings = response.get("timings", {}) or {}
            self.total_prompt_tokens += int(timings.get("prompt_n", 0) or 0)
            self.last_prompt_tokens = int(timings.get("cache_n", 0) or 0) + int(
                timings.get("prompt_n", 0) or 0
            )
            self.turns_used += 1

            msg = response["choices"][0]["message"]

            # No tool calls → final answer
            if not msg.get("tool_calls"):
                self.messages.append(
                    {"role": "assistant", "content": msg.get("content", "")}
                )
                self._save()
                return {
                    "response": msg.get("content", ""),
                    "tool_calls": tool_calls_made,
                    "turns": turns_this_request,
                    "duration_s": round(time.time() - turn_start, 2),
                    "total_prompt_tokens": self.total_prompt_tokens,
                    "last_prompt_tokens": self.last_prompt_tokens,
                }

            # Tool call round
            self.messages.append(msg)
            for tc in msg["tool_calls"]:
                fn = tc["function"]
                name = fn["name"]
                try:
                    args = json.loads(fn["arguments"])
                except json.JSONDecodeError:
                    args = {}

                result = execute_tool(name, args, self.working_dir, self.read_paths)

                # Track successful read for read-before-edit enforcement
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

        # Max turns exceeded
        self._save()
        return {
            "error": f"max_turns ({MAX_TURNS}) exceeded without final answer",
            "tool_calls": tool_calls_made,
            "turns": turns_this_request,
        }

    async def compact(self) -> dict:
        """Summarize oldest messages, keep recent, preserve context."""
        old_count = len(self.messages)
        if old_count <= 6:
            return {
                "compacted": False,
                "reason": "not enough history",
                "messages": old_count,
            }

        system_msg = self.messages[0]
        history = self.messages[1:]
        to_summarize = history[:-4]
        to_keep = history[-4:]

        summary_prompt = (
            "Summarize this conversation concisely to preserve context. "
            "Keep all file paths, tool call results, and key facts. "
            "Under 400 words. Reply with only the summary, no preamble."
        )
        convo_text = "\n".join(
            f"[{m.get('role', '?')}] {(m.get('content') or '')[:500]}"
            for m in to_summarize
        )

        temp_messages = list(self.messages)
        self.messages = [
            system_msg,
            {"role": "user", "content": summary_prompt + "\n\n" + convo_text},
        ]

        try:
            response = await self._call_llama()
            summary = response["choices"][0]["message"].get("content", "")
        except Exception as e:
            self.messages = temp_messages
            return {"compacted": False, "error": str(e)}

        self.messages = [
            system_msg,
            {"role": "user", "content": f"[Prior conversation summary]\n\n{summary}"},
            {"role": "assistant", "content": "Understood. Continuing from here."},
        ] + to_keep

        # Reset the token counter since the summary is small
        self.last_prompt_tokens = 0
        self._save()

        return {
            "compacted": True,
            "messages_before": old_count,
            "messages_after": len(self.messages),
            "summary_est_tokens": len(summary) // 4,
        }