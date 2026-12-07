"""Regression suite for PrivLLM supervisor.

Covers:
  - GGUF parser structure
  - Audit gate (pass/warn/fail)
  - Auditor detection of SSTI markers
  - Audit store keying by SHA-256
  - Containment rule lifecycle (skipped if not elevated)
  - Job object limits (Windows only)

Run from C:\\Dev\\privllm\\supervisor with:
    .\\.venv\\Scripts\\Activate.ps1
    pytest tests/ -v
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

# Make privllm_sup importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from privllm_sup.auditor import (
    AuditReport, Finding, GGUFStaticAuditor, _sha256,
)
from privllm_sup.audit_store import AuditStore
from privllm_sup.gguf_reader import (
    GGUFParseError, read_gguf_metadata,
)


# ---------- fixtures ----------

@pytest.fixture
def good_gguf(tmp_path: Path) -> Path:
    """A minimally-valid GGUF with benign template."""
    out = tmp_path / "good.gguf"
    kv = {
        "general.architecture": "qwen2",
        "general.name": "test-good",
        "tokenizer.chat_template": "{{ messages }}",
        "tokenizer.ggml.tokens": ["<pad>", "<s>", "</s>"],
    }
    _write_gguf(out, kv)
    return out


@pytest.fixture
def bad_ssti_gguf(tmp_path: Path) -> Path:
    """GGUF with SSTI markers in template."""
    out = tmp_path / "bad.gguf"
    kv = {
        "general.architecture": "qwen2",
        "general.name": "test-bad",
        "tokenizer.chat_template": "{{ ''.__class__.__mro__ }}",
        "tokenizer.ggml.tokens": ["<pad>", "<s>", "</s>"],
    }
    _write_gguf(out, kv)
    return out


@pytest.fixture
def audit_store(tmp_path: Path) -> AuditStore:
    return AuditStore(tmp_path / "audits.json")


def _write_gguf(path: Path, kv: dict) -> None:
    def s(x: str) -> bytes:
        b = x.encode("utf-8")
        return struct.pack("<Q", len(b)) + b

    buf = bytearray(b"GGUF")
    buf += struct.pack("<I", 3)
    buf += struct.pack("<Q", 0)
    buf += struct.pack("<Q", len(kv))
    for k, v in kv.items():
        buf += s(k)
        if isinstance(v, str):
            buf += struct.pack("<I", 8) + s(v)
        elif isinstance(v, list):
            buf += struct.pack("<I", 9)
            buf += struct.pack("<I", 8)
            buf += struct.pack("<Q", len(v))
            for item in v:
                buf += s(item)
    path.write_bytes(buf)


# ---------- GGUF reader ----------

def test_gguf_reader_rejects_non_gguf(tmp_path: Path):
    p = tmp_path / "not.gguf"
    p.write_bytes(b"NOPE" + b"\x00" * 20)
    with pytest.raises(GGUFParseError):
        read_gguf_metadata(p)


def test_gguf_reader_parses_header(good_gguf: Path):
    md = read_gguf_metadata(good_gguf)
    assert md.version == 3
    assert md.tensor_count == 0
    assert md.get("general.architecture") == "qwen2"
    assert md.get("general.name") == "test-good"


# ---------- auditor ----------

def test_auditor_passes_good_model(good_gguf: Path):
    a = GGUFStaticAuditor()
    r = a.audit("good", good_gguf)
    assert r.status in ("pass", "warn")
    assert not any(f.severity == "fail" for f in r.findings)


def test_auditor_fails_ssti_model(bad_ssti_gguf: Path):
    a = GGUFStaticAuditor()
    r = a.audit("bad", bad_ssti_gguf)
    assert r.status == "fail"
    ssti = [f for f in r.findings if f.code == "SSTI_MARKERS"]
    assert len(ssti) == 1
    assert "__class__" in ssti[0].details["markers"]


def test_auditor_hashes_match(good_gguf: Path):
    a = GGUFStaticAuditor()
    r = a.audit("good", good_gguf)
    assert r.sha256 == _sha256(good_gguf)
    assert r.size_bytes == good_gguf.stat().st_size


# ---------- audit store ----------

def test_audit_store_roundtrip(audit_store: AuditStore, good_gguf: Path):
    a = GGUFStaticAuditor()
    report = a.audit("good", good_gguf)
    audit_store.put(report)
    retrieved = audit_store.get(report.sha256)
    assert retrieved is not None
    assert retrieved.status == report.status
    assert retrieved.sha256 == report.sha256


def test_audit_store_miss_returns_none(audit_store: AuditStore):
    assert audit_store.get("00" * 32) is None


# ---------- containment (Windows-only) ----------

@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only")
def test_containment_reports_elevation():
    from privllm_sup.containment import WindowsFirewallContainment
    import ctypes
    # Use a path that exists (the test harness executable)
    target = Path(sys.executable)
    c = WindowsFirewallContainment(target)
    # Just check the method works — actual admin depends on how pytest is launched
    assert isinstance(c.is_elevated(), bool)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only")
def test_containment_rule_naming_is_deterministic():
    from privllm_sup.containment import WindowsFirewallContainment
    target = Path(sys.executable)
    c1 = WindowsFirewallContainment(target)
    c2 = WindowsFirewallContainment(target)
    assert c1.rule_name == c2.rule_name


# ---------- job object (Windows-only) ----------

@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only")
def test_job_object_create_close():
    from privllm_sup.job_object import JobObject
    j = JobObject(max_processes=1, kill_on_close=True)
    assert j.active_process_count() == 0
    j.close()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only")
def test_job_object_assigns_child():
    """Assignment succeeds when the job has no process cap (max=0 = unlimited).

    We deliberately use max_processes=0 here so this test isolates the
    assignment behavior. The cap behavior is tested separately below.
    ping.exe is a direct single process — no children, no shell wrapper,
    no ambiguity about what gets assigned.
    """
    import subprocess, time
    from privllm_sup.job_object import JobObject
    j = JobObject(max_processes=0, kill_on_close=True)
    proc = subprocess.Popen(
        ["ping", "-n", "30", "127.0.0.1"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        j.assign(proc)
        time.sleep(0.5)
        count = j.active_process_count()
        assert count >= 1, f"expected at least 1 job member, got {count}"
    finally:
        j.terminate(0)
        j.close()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only")
def test_job_object_cap_blocks_child_spawn():
    """A max=1 job blocks cmd.exe from spawning its child, forcing it to exit.

    This test encodes the *intent* of the cap: block subprocess spawning.
    It does NOT check count values — the process may exit by the time we look.
    """
    import subprocess, time
    from privllm_sup.job_object import JobObject
    j = JobObject(max_processes=1, kill_on_close=True)
    proc = subprocess.Popen(
        ["cmd.exe", "/c", "ping -n 30 127.0.0.1 > nul"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        j.assign(proc)
        # cmd.exe should fail to spawn ping and exit quickly
        # Give it up to 3 seconds; it should exit much faster if capped correctly
        exit_observed = False
        deadline = time.time() + 3.0
        while time.time() < deadline:
            if proc.poll() is not None:
                exit_observed = True
                break
            time.sleep(0.1)
        assert exit_observed, (
            "Expected cmd.exe to exit within 3s because the job cap (max=1) "
            "blocks its ping subprocess. If this fails, the cap is not working "
            "as intended — investigate before proceeding."
        )
    finally:
        j.terminate(0)
        j.close()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)