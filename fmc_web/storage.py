"""SQLite persistence for FMC Coach practice sessions and aggregate stats."""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB_PATH = Path.home() / ".fmc_coach" / "sessions.db"
MAX_COMMENT_LENGTH = 2000

_VALID_MODES = frozenset({"workbench", "mock", "eo", "dr", "dr_finish", "leave_slice", "double_slice", "htr_reduction", "htr_recognition", "htr"})

_ROLLING_AVERAGE_SPECS: tuple[tuple[str, int, int], ...] = (
    ("mo3", 3, 0),
    ("ao5", 5, 1),
    ("ao12", 12, 1),
    ("ao25", 25, 2),
    ("ao50", 50, 3),
    ("ao100", 100, 5),
)


def _extract_mode_metric(mode: str, row: sqlite3.Row) -> int | None:
    if mode == "eo":
        return int(row["canceled_htm"]) if json.loads(row["eo_axes"]) else None
    if mode == "dr":
        return int(row["canceled_htm"]) if json.loads(row["dr_axes"]) else None
    if mode == "htr_reduction":
        return int(row["canceled_htm"]) if row["is_htr"] else None
    if mode == "htr_recognition":
        return int(row["elapsed_seconds"]) if "(Correct)" in (row["comment"] or "") else None
    return int(row["canceled_htm"]) if row["is_solved"] else None


def _window_average(window: list[int | None], trim: int) -> float | str:
    finite = sorted(v for v in window if v is not None)
    dnf_count = len(window) - len(finite)
    if dnf_count > trim:
        return "DNF"
    kept = finite[trim : len(window) - trim]
    return round(sum(kept) / len(kept), 2)


def compute_rolling_averages(values: list[int | None], unit: str = "htm") -> dict:
    """Compute best and current single, mo3, ao5, ao12, ao25, ao50, and ao100 (oldest -> newest)."""
    if not values:
        single: dict[str, int | float | str | None] = {"best": None, "current": None}
    else:
        current_single: int | str = values[-1] if values[-1] is not None else "DNF"
        finite_singles = [v for v in values if v is not None]
        best_single: int | str = min(finite_singles) if finite_singles else "DNF"
        single = {"best": best_single, "current": current_single}

    result: dict = {
        "unit": unit,
        "count": len(values),
        "single": single,
    }
    for key, size, trim in _ROLLING_AVERAGE_SPECS:
        if len(values) < size:
            result[key] = {"best": None, "current": None}
            continue
        windows = [
            _window_average(values[i : i + size], trim)
            for i in range(len(values) - size + 1)
        ]
        current_avg = windows[-1]
        finite_avgs = [r for r in windows if isinstance(r, (int, float))]
        best_avg: float | str = min(finite_avgs) if finite_avgs else "DNF"
        result[key] = {"best": best_avg, "current": current_avg}
    return result


def _normalize_comment(comment: str) -> str:
    if not isinstance(comment, str):
        raise ValueError("'comment' must be a string.")
    clean = comment.strip()
    if len(clean) > MAX_COMMENT_LENGTH:
        raise ValueError(f"Comment exceeds maximum length of {MAX_COMMENT_LENGTH} characters.")
    return clean


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "mode": row["mode"],
        "scramble": row["scramble"],
        "niss": row["niss"],
        "linear_moves": row["linear_moves"],
        "canceled_htm": row["canceled_htm"],
        "is_solved": bool(row["is_solved"]),
        "eo_axes": json.loads(row["eo_axes"]),
        "dr_axes": json.loads(row["dr_axes"]),
        "is_htr": bool(row["is_htr"]),
        "skeleton_label": row["skeleton_label"],
        "elapsed_seconds": row["elapsed_seconds"],
        "remaining_seconds": row["remaining_seconds"],
        "comment": row["comment"] or "",
    }


class SessionStore:
    """Thread-safe SQLite store for saved FMC attempts."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    scramble TEXT NOT NULL,
                    niss TEXT NOT NULL,
                    linear_moves TEXT NOT NULL,
                    canceled_htm INTEGER NOT NULL,
                    is_solved INTEGER NOT NULL,
                    eo_axes TEXT NOT NULL,
                    dr_axes TEXT NOT NULL,
                    is_htr INTEGER NOT NULL,
                    skeleton_label TEXT NOT NULL,
                    elapsed_seconds INTEGER NOT NULL DEFAULT 0,
                    remaining_seconds INTEGER,
                    comment TEXT NOT NULL DEFAULT ''
                )
                """
            )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(sessions)").fetchall()}
            if "remaining_seconds" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN remaining_seconds INTEGER")
            if "comment" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN comment TEXT NOT NULL DEFAULT ''")
            conn.commit()

    def add_session(
        self,
        mode: str,
        scramble: str,
        niss: str,
        analysis: dict,
        elapsed_seconds: int = 0,
        remaining_seconds: int | None = None,
        comment: str = "",
    ) -> dict:
        clean_mode = (mode or "workbench").strip().lower()
        if clean_mode not in _VALID_MODES:
            raise ValueError(
                f"Invalid mode {mode!r}. Expected one of {sorted(_VALID_MODES)}."
            )
        clean_comment = _normalize_comment(comment)
        elapsed = max(0, int(elapsed_seconds))
        if remaining_seconds is None:
            remaining: int | None = None
        elif isinstance(remaining_seconds, bool):
            raise ValueError("'remaining_seconds' must be an integer.")
        else:
            remaining = max(0, int(remaining_seconds))
        created_at = datetime.now(timezone.utc).isoformat()
        sol = analysis["solution"]
        eo_axes = analysis["eo"]["solved_axes"]
        dr_axes = analysis["dr"]["solved_axes"]
        is_htr = 1 if analysis["htr"]["is_htr"] else 0
        is_solved = 1 if analysis["is_solved"] else 0
        skeleton_label = analysis["skeleton"]["label"]

        with self._lock, closing(self._connect()) as conn:
            cur = conn.execute(
                """
                INSERT INTO sessions (
                    created_at, mode, scramble, niss, linear_moves,
                    canceled_htm, is_solved, eo_axes, dr_axes,
                    is_htr, skeleton_label, elapsed_seconds, remaining_seconds, comment
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    created_at,
                    clean_mode,
                    analysis["scramble"],
                    niss,
                    sol["linear_moves"],
                    int(sol["canceled_htm"]),
                    is_solved,
                    json.dumps(eo_axes),
                    json.dumps(dr_axes),
                    is_htr,
                    skeleton_label,
                    elapsed,
                    remaining,
                    clean_comment,
                ),
            )
            session_id = cur.lastrowid
            row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            conn.commit()
        assert row is not None
        return _row_to_dict(row)

    def get_session(self, session_id: int) -> dict | None:
        with self._lock, closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (int(session_id),)
            ).fetchone()
        return _row_to_dict(row) if row is not None else None

    def list_sessions(self, limit: int = 50, mode: str | None = None) -> dict:
        safe_limit = max(1, min(500, int(limit)))
        clean_mode: str | None = None
        if mode is not None and mode.strip() and mode.strip().lower() != "all":
            candidate = mode.strip().lower()
            if candidate not in _VALID_MODES:
                raise ValueError(
                    f"Invalid mode {mode!r}. Expected 'all' or one of {sorted(_VALID_MODES)}."
                )
            clean_mode = candidate
        with self._lock, closing(self._connect()) as conn:
            if clean_mode is None:
                rows = conn.execute(
                    "SELECT * FROM sessions ORDER BY id DESC LIMIT ?", (safe_limit,)
                ).fetchall()
                stats_row = conn.execute(
                    """
                    SELECT
                        COUNT(*) AS total_attempts,
                        COALESCE(SUM(is_solved), 0) AS solved_count,
                        MIN(CASE WHEN is_solved = 1 THEN canceled_htm END) AS best_htm,
                        AVG(CASE WHEN is_solved = 1 THEN canceled_htm END) AS avg_solved_htm
                    FROM sessions
                    """
                ).fetchone()
            else:
                rows = conn.execute(
                    "SELECT * FROM sessions WHERE mode = ? ORDER BY id DESC LIMIT ?",
                    (clean_mode, safe_limit),
                ).fetchall()
                stats_row = conn.execute(
                    """
                    SELECT
                        COUNT(*) AS total_attempts,
                        COALESCE(SUM(is_solved), 0) AS solved_count,
                        MIN(CASE WHEN is_solved = 1 THEN canceled_htm END) AS best_htm,
                        AVG(CASE WHEN is_solved = 1 THEN canceled_htm END) AS avg_solved_htm
                    FROM sessions
                    WHERE mode = ?
                    """,
                    (clean_mode,),
                ).fetchone()
                metric_rows = conn.execute(
                    """
                    SELECT canceled_htm, is_solved, eo_axes, dr_axes, is_htr, elapsed_seconds, comment
                    FROM sessions
                    WHERE mode = ?
                    ORDER BY id ASC
                    """,
                    (clean_mode,),
                ).fetchall()
            count_rows = conn.execute(
                "SELECT mode, COUNT(*) AS cnt FROM sessions GROUP BY mode"
            ).fetchall()
        mode_counts = {r["mode"]: int(r["cnt"]) for r in count_rows}
        avg_val = stats_row["avg_solved_htm"] if stats_row else None
        if clean_mode is None:
            averages = None
        else:
            values = [_extract_mode_metric(clean_mode, r) for r in metric_rows]
            unit = "seconds" if clean_mode == "htr_recognition" else "htm"
            averages = compute_rolling_averages(values, unit=unit)
        return {
            "sessions": [_row_to_dict(r) for r in rows],
            "stats": {
                "total_attempts": int(stats_row["total_attempts"]) if stats_row else 0,
                "solved_count": int(stats_row["solved_count"]) if stats_row else 0,
                "best_htm": int(stats_row["best_htm"]) if stats_row and stats_row["best_htm"] is not None else None,
                "avg_solved_htm": round(float(avg_val), 2) if avg_val is not None else None,
                "averages": averages,
            },
            "mode_counts": mode_counts,
        }

    def update_session(
        self,
        session_id: int,
        scramble: str,
        niss: str,
        analysis: dict,
        elapsed_seconds: int = 0,
        remaining_seconds: int | None = None,
        comment: str | None = None,
    ) -> dict | None:
        elapsed = max(0, int(elapsed_seconds))
        if remaining_seconds is None:
            remaining: int | None = None
        elif isinstance(remaining_seconds, bool):
            raise ValueError("'remaining_seconds' must be an integer.")
        else:
            remaining = max(0, int(remaining_seconds))
        sol = analysis["solution"]
        eo_axes = analysis["eo"]["solved_axes"]
        dr_axes = analysis["dr"]["solved_axes"]
        is_htr = 1 if analysis["htr"]["is_htr"] else 0
        is_solved = 1 if analysis["is_solved"] else 0
        skeleton_label = analysis["skeleton"]["label"]

        with self._lock, closing(self._connect()) as conn:
            if comment is not None:
                clean_comment = _normalize_comment(comment)
                cur = conn.execute(
                    """
                    UPDATE sessions SET
                        scramble = ?, niss = ?, linear_moves = ?,
                        canceled_htm = ?, is_solved = ?, eo_axes = ?,
                        dr_axes = ?, is_htr = ?, skeleton_label = ?,
                        elapsed_seconds = ?, remaining_seconds = ?, comment = ?
                    WHERE id = ?
                    """,
                    (
                        analysis["scramble"],
                        niss,
                        sol["linear_moves"],
                        int(sol["canceled_htm"]),
                        is_solved,
                        json.dumps(eo_axes),
                        json.dumps(dr_axes),
                        is_htr,
                        skeleton_label,
                        elapsed,
                        remaining,
                        clean_comment,
                        int(session_id),
                    ),
                )
            else:
                cur = conn.execute(
                    """
                    UPDATE sessions SET
                        scramble = ?, niss = ?, linear_moves = ?,
                        canceled_htm = ?, is_solved = ?, eo_axes = ?,
                        dr_axes = ?, is_htr = ?, skeleton_label = ?,
                        elapsed_seconds = ?, remaining_seconds = ?
                    WHERE id = ?
                    """,
                    (
                        analysis["scramble"],
                        niss,
                        sol["linear_moves"],
                        int(sol["canceled_htm"]),
                        is_solved,
                        json.dumps(eo_axes),
                        json.dumps(dr_axes),
                        is_htr,
                        skeleton_label,
                        elapsed,
                        remaining,
                        int(session_id),
                    ),
                )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (int(session_id),)
            ).fetchone()
            conn.commit()
        assert row is not None
        return _row_to_dict(row)

    def update_session_comment(self, session_id: int, comment: str) -> dict | None:
        clean_comment = _normalize_comment(comment)
        with self._lock, closing(self._connect()) as conn:
            cur = conn.execute(
                "UPDATE sessions SET comment = ? WHERE id = ?",
                (clean_comment, int(session_id)),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (int(session_id),)
            ).fetchone()
            conn.commit()
        assert row is not None
        return _row_to_dict(row)

    def delete_session(self, session_id: int) -> bool:
        with self._lock, closing(self._connect()) as conn:
            cur = conn.execute("DELETE FROM sessions WHERE id = ?", (int(session_id),))
            conn.commit()
            return cur.rowcount > 0
