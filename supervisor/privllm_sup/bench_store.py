"""SQLite store for LIQE benchmark results."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Optional


class BenchmarkStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._conn() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS benchmarks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_id TEXT NOT NULL,
                    sha256 TEXT,
                    timestamp REAL NOT NULL,
                    load_time_s REAL,
                    ttft_s REAL,
                    gen_speed_tps REAL,
                    peak_ram_mb REAL,
                    stability TEXT,
                    verdict TEXT,
                    details TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_bench_model
                    ON benchmarks(model_id, timestamp DESC);

                CREATE TABLE IF NOT EXISTS quality_benchmarks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_id TEXT NOT NULL,
                    sha256 TEXT,
                    timestamp REAL NOT NULL,
                    coding_score REAL,
                    reasoning_score REAL,
                    overall_score REAL,
                    details TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_quality_bench_model
                    ON quality_benchmarks(model_id, timestamp DESC);

            """)

    def save_result(self, result: dict) -> int:
        import json
        with self._conn() as conn:
            cur = conn.execute(
                """INSERT INTO benchmarks
                   (model_id, sha256, timestamp, load_time_s, ttft_s,
                    gen_speed_tps, peak_ram_mb, stability, verdict, details)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    result["model_id"],
                    result.get("sha256"),
                    result.get("timestamp", time.time()),
                    result.get("load_time_s"),
                    result.get("ttft_s"),
                    result.get("gen_speed_tps"),
                    result.get("peak_ram_mb"),
                    result.get("stability"),
                    result.get("verdict"),
                    json.dumps(result.get("details", {})),
                ),
            )
            return cur.lastrowid

    def get_latest(self, model_id: str) -> Optional[dict]:
        import json
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM benchmarks WHERE model_id = ? "
                "ORDER BY timestamp DESC LIMIT 1",
                (model_id,),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            if d.get("details"):
                try:
                    d["details"] = json.loads(d["details"])
                except Exception:
                    pass
            return d

    def get_leaderboard(self) -> list[dict]:
        import json
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT b.* FROM benchmarks b
                INNER JOIN (
                    SELECT model_id, MAX(timestamp) AS maxts
                    FROM benchmarks
                    GROUP BY model_id
                ) latest ON b.model_id = latest.model_id
                            AND b.timestamp = latest.maxts
                ORDER BY
                    CASE b.verdict WHEN 'PASS' THEN 0 WHEN 'WARN' THEN 1 ELSE 2 END ASC,
                    b.gen_speed_tps DESC
            """).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                if d.get("details"):
                    try:
                        d["details"] = json.loads(d["details"])
                    except Exception:
                        pass
                out.append(d)
            return out

    def get_quality_leaderboard(self) -> list[dict]:
        import json
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT q.* FROM quality_benchmarks q
                INNER JOIN (
                    SELECT model_id, MAX(timestamp) AS maxts
                    FROM quality_benchmarks
                    GROUP BY model_id
                ) latest ON q.model_id = latest.model_id
                            AND q.timestamp = latest.maxts
                ORDER BY q.overall_score DESC
            """).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                if d.get("details"):
                    try:
                        d["details"] = json.loads(d["details"])
                    except Exception:
                        pass
                out.append(d)
            return out

    def delete_for_model(self, model_id: str) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                "DELETE FROM benchmarks WHERE model_id = ?", (model_id,)
            )
            return cur.rowcount

    def save_quality_result(self, result: dict) -> int:
        import json
        with self._conn() as conn:
            cur = conn.execute(
                """INSERT INTO quality_benchmarks
                   (model_id, sha256, timestamp, coding_score, reasoning_score,
                    overall_score, details)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    result["model_id"],
                    result.get("sha256"),
                    result.get("timestamp", time.time()),
                    result["coding"]["score"] if result.get("coding") else None,
                    result["reasoning"]["score"] if result.get("reasoning") else None,
                    result.get("overall_score"),
                    json.dumps({
                        "coding": result.get("coding"),
                        "reasoning": result.get("reasoning"),
                    }),
                ),
            )
            return cur.lastrowid

    def get_latest_quality(self, model_id: str) -> Optional[dict]:
        import json
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM quality_benchmarks WHERE model_id = ? "
                "ORDER BY timestamp DESC LIMIT 1",
                (model_id,),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            if d.get("details"):
                try:
                    d["details"] = json.loads(d["details"])
                except Exception:
                    pass
            return d