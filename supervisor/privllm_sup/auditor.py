"""Model auditor: static GGUF analysis producing pass/warn/fail reports.

Design note: `Auditor` is an ABC so external auditors (e.g. future versions
of c4nary / Tessera, or a behavioral prober) can be composed in without
changing the manager. The native `GGUFStaticAuditor` below is the baseline.
"""
from __future__ import annotations

import hashlib
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

from .gguf_reader import GGUFMetadata, GGUFParseError, read_gguf_metadata


# --------------------------------------------------------------------------
# Report data model
# --------------------------------------------------------------------------

@dataclass
class Finding:
    severity: str   # "info" | "warn" | "fail"
    code: str       # machine-readable: "SSTI_MARKER", "TEMPLATE_TOO_LARGE", etc.
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class AuditReport:
    model_id: str
    model_path: str
    sha256: str
    size_bytes: int
    audited_at: float
    auditor: str
    findings: list[Finding]
    status: str = "pass"   # "pass" | "warn" | "fail"

    def to_dict(self) -> dict:
        return {
            "model_id": self.model_id,
            "model_path": self.model_path,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "audited_at": self.audited_at,
            "auditor": self.auditor,
            "status": self.status,
            "findings": [asdict(f) for f in self.findings],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "AuditReport":
        return cls(
            model_id=d["model_id"],
            model_path=d["model_path"],
            sha256=d["sha256"],
            size_bytes=d["size_bytes"],
            audited_at=d["audited_at"],
            auditor=d["auditor"],
            findings=[Finding(**f) for f in d["findings"]],
            status=d.get("status", "pass"),
        )


# --------------------------------------------------------------------------
# Auditor interface
# --------------------------------------------------------------------------

class Auditor(ABC):
    name: str = "abstract"

    @abstractmethod
    def audit(self, model_id: str, model_path: Path) -> AuditReport:
        ...


# --------------------------------------------------------------------------
# Native GGUF static auditor
# --------------------------------------------------------------------------

# SSTI / code-execution markers commonly seen in malicious Jinja2 templates.
# These would only fire on loaders that render the template unsandboxed
# (llama.cpp currently does NOT, but c4nary documented attackers shipping them).
_SSTI_MARKERS = [
    "__class__", "__mro__", "__subclasses__", "__globals__", "__builtins__",
    "__import__", "__code__", "__reduce__", "__init__.__globals__",
    "{{ config }}", "{{ request }}", "{{ self }}", "{{ ''.__class__",
    "{{ cycler", "{{ joiner", "{{ namespace", "{% import",
    "{{ lipsum", "{{ url_for",
]

# Command / file / network execution markers
_EXEC_MARKERS = [
    "os.system", "os.popen", "subprocess.", "os.exec",
    "eval(", "exec(", "popen(", "open(",
    "socket.", "urllib.", "requests.", "http.client",
    "getenv(", "environ[",
]

# Suspicious Jinja2 constructs that deserve a warn (not fail)
_TEMPLATE_SUSPICIOUS_PATTERNS = [
    # Concatenation inside a role directive — role injection risk
    ("{%- if message.role ==", "info"),  # totally normal, listed for reference
    ("message.content +", "warn"),       # content concatenation in template
    ("messages[0]['content'] +", "warn"),
]

# Chat-template size heuristic: legit templates are < 8 KB in the vast majority
_TEMPLATE_WARN_BYTES = 16_384
_TEMPLATE_FAIL_BYTES = 65_536

# Sanity: modern LLM vocab sizes
_VOCAB_MIN = 1_000
_VOCAB_MAX = 1_000_000


class GGUFStaticAuditor(Auditor):
    """Native static auditor over GGUF metadata (template, tokenizer, arch)."""

    name = "gguf-static-v1"

    def audit(self, model_id: str, model_path: Path) -> AuditReport:
        model_path = Path(model_path)
        findings: list[Finding] = []

        # --- hash (needed for cache key + report identity) ---
        sha = _sha256(model_path)
        size = model_path.stat().st_size

        # --- structural parse ---
        try:
            gguf = read_gguf_metadata(model_path)
        except GGUFParseError as e:
            return AuditReport(
                model_id=model_id,
                model_path=str(model_path),
                sha256=sha,
                size_bytes=size,
                audited_at=time.time(),
                auditor=self.name,
                findings=[Finding("fail", "GGUF_PARSE_ERROR", str(e))],
                status="fail",
            )

        findings.append(Finding(
            "info", "GGUF_PARSED",
            f"Parsed GGUF v{gguf.version} with {gguf.tensor_count} tensors.",
            {"gguf_version": gguf.version, "tensor_count": gguf.tensor_count},
        ))

        # --- required metadata ---
        arch = gguf.get("general.architecture")
        if not arch:
            findings.append(Finding("fail", "MISSING_ARCH", "general.architecture is absent."))
        else:
            findings.append(Finding("info", "ARCH_PRESENT", f"architecture = {arch}"))

        name = gguf.get("general.name")
        if not name:
            findings.append(Finding("warn", "MISSING_NAME", "general.name is absent."))

        # --- chat template checks ---
        template = gguf.get("tokenizer.chat_template")
        if template is None:
            findings.append(Finding(
                "warn", "NO_CHAT_TEMPLATE",
                "No chat template embedded. The model can be used, but chat formatting "
                "will not match the model's training format; the server may apply a "
                "generic template.",
            ))
        elif not isinstance(template, str):
            findings.append(Finding("fail", "BAD_TEMPLATE_TYPE",
                                    f"chat_template is {type(template).__name__}, expected string."))
        else:
            findings.extend(self._scan_template(template))

        # --- tokenizer sanity ---
        tokens_count = gguf.array_count("tokenizer.ggml.tokens")
        if tokens_count is None:
            findings.append(Finding("warn", "NO_TOKENIZER", "tokenizer.ggml.tokens absent."))
        elif not (_VOCAB_MIN <= tokens_count <= _VOCAB_MAX):
            findings.append(Finding(
                "warn", "SUSPICIOUS_VOCAB_SIZE",
                f"Vocabulary size {tokens_count} outside expected range "
                f"[{_VOCAB_MIN}, {_VOCAB_MAX}].",
            ))
        else:
            findings.append(Finding("info", "VOCAB_OK", f"vocab size = {tokens_count}"))

        # --- roll up status ---
        severities = {f.severity for f in findings}
        if "fail" in severities:
            status = "fail"
        elif "warn" in severities:
            status = "warn"
        else:
            status = "pass"

        return AuditReport(
            model_id=model_id,
            model_path=str(model_path),
            sha256=sha,
            size_bytes=size,
            audited_at=time.time(),
            auditor=self.name,
            findings=findings,
            status=status,
        )

    def _scan_template(self, template: str) -> list[Finding]:
        out: list[Finding] = []
        lowered = template  # case-sensitive — markers are exact

        # Fail: SSTI markers
        hit_ssti = [m for m in _SSTI_MARKERS if m in lowered]
        if hit_ssti:
            out.append(Finding(
                "fail", "SSTI_MARKERS",
                "Chat template contains Jinja2 SSTI markers. On loaders that render "
                "templates unsandboxed this can execute arbitrary code (CVE-2024-34359 class).",
                {"markers": hit_ssti},
            ))

        # Fail: exec / file / network markers
        hit_exec = [m for m in _EXEC_MARKERS if m in template]
        if hit_exec:
            out.append(Finding(
                "fail", "EXEC_MARKERS",
                "Chat template contains code-execution, file, or network markers.",
                {"markers": hit_exec},
            ))

        # Fail: template catastrophically large
        tlen = len(template.encode("utf-8"))
        if tlen > _TEMPLATE_FAIL_BYTES:
            out.append(Finding(
                "fail", "TEMPLATE_TOO_LARGE",
                f"Chat template is {tlen} bytes (> {_TEMPLATE_FAIL_BYTES}); suspiciously large "
                f"and may hide injected logic.",
            ))
        elif tlen > _TEMPLATE_WARN_BYTES:
            out.append(Finding(
                "warn", "TEMPLATE_LARGE",
                f"Chat template is {tlen} bytes (> {_TEMPLATE_WARN_BYTES}); review manually.",
            ))

        # Warn: suspicious but common patterns
        for marker, sev in _TEMPLATE_SUSPICIOUS_PATTERNS:
            if marker in template and sev == "warn":
                out.append(Finding(
                    "warn", "TEMPLATE_SUSPICIOUS_PATTERN",
                    f"Chat template contains suspicious pattern: {marker!r}",
                    {"pattern": marker},
                ))

        # Info: template length (useful for review)
        out.append(Finding("info", "TEMPLATE_SCANNED",
                           f"Scanned chat template ({tlen} bytes)."))

        return out


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()