"""Containment primitives — enforce that the inference child cannot reach the network.

The interface is OS-agnostic; the Windows implementation below uses
program-scoped outbound firewall rules. Linux (unshare -rn) and macOS
(sandbox-exec) will be added as additional subclasses later.
"""
from __future__ import annotations

import ctypes
import hashlib
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import psutil


# --------------------------------------------------------------------------
# Report types
# --------------------------------------------------------------------------

@dataclass
class ContainmentStatus:
    name: str
    active: bool
    rule_present: bool
    rule_correct: bool
    elevated: bool
    details: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "active": self.active,
            "rule_present": self.rule_present,
            "rule_correct": self.rule_correct,
            "elevated": self.elevated,
            "details": self.details,
            "errors": self.errors,
            "warnings": self.warnings,
        }


@dataclass
class OutboundCheck:
    pid: int
    connections: list[dict]
    non_loopback: list[dict]

    def to_dict(self) -> dict:
        return {
            "pid": self.pid,
            "connections": self.connections,
            "non_loopback": self.non_loopback,
            "loopback_only": len(self.non_loopback) == 0,
        }


# --------------------------------------------------------------------------
# Abstract interface
# --------------------------------------------------------------------------

class Containment(ABC):
    name: str = "abstract"

    @abstractmethod
    def is_elevated(self) -> bool: ...

    @abstractmethod
    def setup(self) -> ContainmentStatus: ...

    @abstractmethod
    def teardown(self) -> ContainmentStatus: ...

    @abstractmethod
    def verify(self) -> ContainmentStatus: ...

    @abstractmethod
    def check_outbound(self, pid: int) -> OutboundCheck: ...


# --------------------------------------------------------------------------
# Windows implementation
# --------------------------------------------------------------------------

class WindowsFirewallContainment(Containment):
    """Program-scoped outbound block rule for llama-server.exe."""

    name = "windows-firewall"

    def __init__(self, binary_path: Path) -> None:
        self.binary_path = Path(binary_path).resolve()
        if not self.binary_path.exists():
            raise FileNotFoundError(f"Containment target missing: {self.binary_path}")
        # Deterministic rule name derived from the binary path, so multiple
        # installations coexist without collision.
        h = hashlib.sha256(str(self.binary_path).encode("utf-8")).hexdigest()[:8]
        self.rule_name = f"PrivLLM-Block-llama-server-{h}"
        self.rule_description = (
            f"PrivLLM containment: block outbound from {self.binary_path}. "
            f"Loopback is permitted by Windows Firewall default policy."
        )

    # ---- elevation ----

    def is_elevated(self) -> bool:
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False

    # ---- powershell helper ----

    def _ps(self, script: str, timeout: float = 30.0) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=timeout,
        )

    # ---- rule lifecycle ----

    def _rule_exists(self) -> bool:
        ps = self._ps(
            f"Get-NetFirewallRule -DisplayName '{self.rule_name}' -ErrorAction SilentlyContinue "
            f"| Measure-Object | Select-Object -ExpandProperty Count"
        )
        if ps.returncode != 0:
            return False
        try:
            return int(ps.stdout.strip()) > 0
        except ValueError:
            return False

    def _rule_details(self) -> Optional[dict]:
        """Return rule config if it exists, with enums serialized as display strings.

        PowerShell's ConvertTo-Json emits enum values as their underlying integers
        (e.g. Direction=Outbound becomes 2). We force [string] casts so the JSON
        contains "Outbound" / "Block" / "True" instead.
        """
        ps = self._ps(
            f"$r = Get-NetFirewallRule -DisplayName '{self.rule_name}' -ErrorAction SilentlyContinue; "
            f"if (-not $r) {{ Write-Output 'NONE'; exit 0 }}; "
            f"[pscustomobject]@{{ "
            f"  DisplayName = [string]$r.DisplayName; "
            f"  Enabled = [string]$r.Enabled; "
            f"  Direction = [string]$r.Direction; "
            f"  Action = [string]$r.Action; "
            f"  Profile = [string]$r.Profile; "
            f"  Program = [string](($r | Get-NetFirewallApplicationFilter).Program); "
            f"  RemoteAddress = [string](($r | Get-NetFirewallAddressFilter).RemoteAddress) "
            f"}} | ConvertTo-Json -Compress"
        )
        if ps.returncode != 0:
            return None
        text = ps.stdout.strip()
        if not text or text == "NONE":
            return None
        return _safe_json(text)

    def _rule_is_correct(self, details: Optional[dict]) -> tuple[bool, list[str]]:
        if not details:
            return False, ["rule not found"]
        problems: list[str] = []
        if details.get("Direction") != "Outbound":
            problems.append(f"Direction is {details.get('Direction')!r}, expected 'Outbound'")
        if details.get("Action") != "Block":
            problems.append(f"Action is {details.get('Action')!r}, expected 'Block'")
        if details.get("Enabled") != "True":
            problems.append(f"Enabled is {details.get('Enabled')!r}, expected 'True'")
        prog = (details.get("Program") or "")
        expected = str(self.binary_path)
        if prog.casefold() != expected.casefold():
            problems.append(f"Program is {prog!r}, expected {expected!r}")
        return (len(problems) == 0, problems)

    def setup(self) -> ContainmentStatus:
        if not self.is_elevated():
            return ContainmentStatus(
                name=self.name, active=False,
                rule_present=self._rule_exists(), rule_correct=False,
                elevated=False,
                errors=["Firewall rule creation requires administrator privileges. "
                        "Restart the supervisor from an elevated PowerShell window."],
            )

        # Remove stale rule under this name, if any (idempotent)
        if self._rule_exists():
            self._ps(f"Remove-NetFirewallRule -DisplayName '{self.rule_name}' -ErrorAction SilentlyContinue")

        ps = self._ps(
            f"New-NetFirewallRule "
            f"-DisplayName '{self.rule_name}' "
            f"-Description '{self.rule_description}' "
            f"-Direction Outbound "
            f"-Program '{self.binary_path}' "
            f"-Action Block "
            f"-Profile Any "
            f"-Enabled True | Out-Null"
        )
        if ps.returncode != 0:
            return ContainmentStatus(
                name=self.name, active=False,
                rule_present=self._rule_exists(), rule_correct=False,
                elevated=True,
                errors=[f"New-NetFirewallRule failed: {ps.stderr.strip()}"],
            )
        return self.verify()

    def teardown(self) -> ContainmentStatus:
        if not self._rule_exists():
            return ContainmentStatus(
                name=self.name, active=False,
                rule_present=False, rule_correct=False,
                elevated=self.is_elevated(),
            )
        if not self.is_elevated():
            return ContainmentStatus(
                name=self.name, active=False,
                rule_present=True, rule_correct=True,
                elevated=False,
                errors=["Removing the rule requires administrator privileges."],
            )
        ps = self._ps(f"Remove-NetFirewallRule -DisplayName '{self.rule_name}' -ErrorAction SilentlyContinue")
        return ContainmentStatus(
            name=self.name,
            active=ps.returncode != 0,  # active=rule_present after teardown should be False
            rule_present=self._rule_exists(),
            rule_correct=False,
            elevated=True,
            details={"removed": ps.returncode == 0},
        )

    def verify(self) -> ContainmentStatus:
        present = self._rule_exists()
        details = self._rule_details() if present else None
        correct, problems = self._rule_is_correct(details)
        return ContainmentStatus(
            name=self.name,
            active=present and correct,
            rule_present=present,
            rule_correct=correct,
            elevated=self.is_elevated(),
            details=details or {},
            errors=problems if present and not correct else [],
            warnings=[] if present else [
                "No firewall rule found. Run POST /admin/isolation/setup "
                "(requires elevated supervisor) to create it."
            ],
        )

    # ---- per-PID network inspection ----

    def check_outbound(self, pid: int) -> OutboundCheck:
        conns: list[dict] = []
        non_loopback: list[dict] = []
        try:
            proc = psutil.Process(pid)
            for c in proc.net_connections(kind="inet"):
                entry = {
                    "fd": c.fd,
                    "family": "IPv4" if c.family.name == "AF_INET" else "IPv6",
                    "type": "TCP" if c.type.name == "SOCK_STREAM" else "UDP",
                    "laddr": f"{c.laddr.ip}:{c.laddr.port}" if c.laddr else None,
                    "raddr": f"{c.raddr.ip}:{c.raddr.port}" if c.raddr else None,
                    "status": c.status,
                }
                conns.append(entry)
                if c.raddr and not _is_loopback(c.raddr.ip):
                    non_loopback.append(entry)
        except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
            return OutboundCheck(pid=pid, connections=[], non_loopback=[],
                                 # surface error via a sentinel connection entry
                                 ) if False else OutboundCheck(
                pid=pid,
                connections=[{"error": str(e)}],
                non_loopback=[],
            )
        return OutboundCheck(pid=pid, connections=conns, non_loopback=non_loopback)


def _is_loopback(ip: str) -> bool:
    return ip.startswith("127.") or ip == "::1" or ip == "0.0.0.0" or ip == "::"


def _safe_json(s: str) -> Optional[dict]:
    import json
    s = s.strip()
    if not s:
        return None
    try:
        return json.loads(s)
    except Exception:
        return None