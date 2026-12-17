"""Agent loop for the harness. Runs tool-call / tool-result cycles until final answer."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from .harness_tools import TOOL_SCHEMAS, execute_tool, serialize_tool_result

SYSTEM_PROMPT = """You are a coding assistant. You work in a repository directory. You must verify before modifying.

Tools:
- read_file(path, offset?, limit?): Read up to `limit` lines from `offset`.
- search(pattern, path?, glob?): ripgrep for `pattern`. Returns paths + line numbers — use this before read_file.

Rules:
1. Search before reading. Locate code with search; read the exact region.
2. Never edit a file you have not read in this session.
3. Cap output. Report findings concisely.
4. Final message: bullet list of what you found. No preamble.
"""

MAX_TURNS = 12


@dataclass
class HarnessSession:
    session_id: str
    model_id: str
    working_dir: Path
    port: int
    server_id: str  # manager handle id
    messages: list[dict] = field(default_factory=list)
    turns_used: int = 0
    total_prompt_tokens: int = 0
    created_at: float = field(default_factory=time.time)

    def __post_init__(self):
        if not self.messages:
            self.messages.append({"role": "system", "content": SYSTEM_PROMPT})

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
        self.messages.append({"role": "user", "content": user_message})
        turn_start = time.time()
        tool_calls_made: list[dict] = []
        turns_this_request = 0

        while turns_this_request < MAX_TURNS:
            turns_this_request += 1
            try:
                response = await self._call_llama()
            except Exception as e:
                return {"error": f"llama call failed: {e}", "tool_calls": tool_calls_made}

            self.total_prompt_tokens += response.get("timings", {}).get("prompt_n", 0)
            msg = response["choices"][0]["message"]

            if not msg.get("tool_calls"):
                self.messages.append({"role": "assistant", "content": msg.get("content", "")})
                return {
                    "response": msg.get("content", ""),
                    "tool_calls": tool_calls_made,
                    "turns": turns_this_request,
                    "duration_s": round(time.time() - turn_start, 2),
                    "total_prompt_tokens": self.total_prompt_tokens,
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

                result = execute_tool(name, args, self.working_dir)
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

        return {
            "error": f"max_turns ({MAX_TURNS}) exceeded without final answer",
            "tool_calls": tool_calls_made,
            "turns": turns_this_request,
        }