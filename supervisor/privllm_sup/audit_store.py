"""Persistent audit report store keyed by SHA-256 of the model file."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Optional

from .auditor import AuditReport


class AuditStore:
    """JSON-backed audit store. Atomic writes via tmp-rename.

    Reports are keyed by SHA-256. A cached report is reused only if the
    stored sha256 matches the file's current sha256 — so a tampered file
    re-triggers a fresh audit automatically.
    """

    def __init__(self, store_path: Path) -> None:
        self.path = Path(store_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._data = raw
        except Exception:
            # Corrupt store — start clean rather than crash
            self._data = {}

    def _save(self) -> None:
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def get(self, sha256: str) -> Optional[AuditReport]:
        raw = self._data.get(sha256)
        if raw is None:
            return None
        try:
            return AuditReport.from_dict(raw)
        except Exception:
            return None

    def put(self, report: AuditReport) -> None:
        self._data[report.sha256] = report.to_dict()
        self._save()

    def all(self) -> list[AuditReport]:
        out = []
        for raw in self._data.values():
            try:
                out.append(AuditReport.from_dict(raw))
            except Exception:
                continue
        return out