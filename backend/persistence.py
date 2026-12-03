"""Local SQLite preferences and application events."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path


class LocalStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                    "kind TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS merge_reviews (retain_id TEXT NOT NULL, dissolve_id TEXT NOT NULL, "
                    "reviewed INTEGER NOT NULL, notes TEXT NOT NULL, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                    "PRIMARY KEY (retain_id, dissolve_id))"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS matcher_reviews (incoming_key TEXT NOT NULL, candidate_id TEXT NOT NULL, "
                    "decision TEXT NOT NULL, notes TEXT NOT NULL, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                    "PRIMARY KEY (incoming_key, candidate_id))"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS health_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                    "started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, completed INTEGER NOT NULL, "
                    "start_date TEXT NOT NULL, end_date TEXT NOT NULL, source TEXT NOT NULL, result TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS health_reviews (account_id TEXT PRIMARY KEY, "
                    "reviewed INTEGER NOT NULL, notes TEXT NOT NULL, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS health_review_events (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                    "account_id TEXT NOT NULL, reviewed INTEGER NOT NULL, notes TEXT NOT NULL, "
                    "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS board_items (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                    "retain_id TEXT NOT NULL, dissolve_id TEXT NOT NULL, data TEXT NOT NULL, "
                    "notes TEXT NOT NULL DEFAULT '', retry_status TEXT NOT NULL, last_error TEXT NOT NULL DEFAULT '', "
                    "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                    "UNIQUE(retain_id, dissolve_id))"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS board_owner_emails (item_id INTEGER NOT NULL, owner_role TEXT NOT NULL, "
                    "email TEXT NOT NULL, PRIMARY KEY(item_id, owner_role))"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS board_attachments (item_id INTEGER NOT NULL, kind TEXT NOT NULL, "
                    "path TEXT NOT NULL, checksum TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                    "PRIMARY KEY(item_id, kind))"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS training_attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                    "scenario_id TEXT NOT NULL, tool TEXT NOT NULL, decision TEXT NOT NULL, "
                    "evidence_notes TEXT NOT NULL, correct INTEGER NOT NULL, "
                    "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_training_attempts_scenario ON training_attempts (scenario_id)"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS training_reveals (scenario_id TEXT PRIMARY KEY, "
                    "revealed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
                )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def get_preference(self, key: str, default: str = "") -> str:
        with closing(self._connect()) as connection:
            row = connection.execute("SELECT value FROM preferences WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def set_preference(self, key: str, value: str) -> None:
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    "INSERT INTO preferences (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value)
                )

    def log_event(self, kind: str, detail: dict) -> None:
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    "INSERT INTO events (kind, detail) VALUES (?, ?)", (kind, json.dumps(detail))
                )

    def recent_events(self, limit: int = 30) -> list[dict]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT kind, detail, created_at FROM events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(kind=kind, detail=json.loads(detail), created_at=created_at)
                for kind, detail, created_at in rows]

    def save_merge_review(self, retain_id: str, dissolve_id: str, reviewed: bool, notes: str) -> None:
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    "INSERT INTO merge_reviews (retain_id, dissolve_id, reviewed, notes) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(retain_id, dissolve_id) DO UPDATE SET reviewed = excluded.reviewed, "
                    "notes = excluded.notes, updated_at = CURRENT_TIMESTAMP",
                    (retain_id, dissolve_id, int(reviewed), notes),
                )

    def get_merge_review(self, retain_id: str, dissolve_id: str) -> dict:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT reviewed, notes, updated_at FROM merge_reviews WHERE retain_id = ? AND dissolve_id = ?",
                (retain_id, dissolve_id),
            ).fetchone()
        return {"reviewed": bool(row[0]), "notes": row[1], "updated_at": row[2]} if row else {
            "reviewed": False, "notes": "", "updated_at": ""}

    def save_matcher_review(self, incoming_key: str, candidate_id: str, decision: str, notes: str) -> None:
        if decision not in {"Confirm match", "Not a match", "Skip"}:
            raise ValueError("Unknown matcher review decision")
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    "INSERT INTO matcher_reviews (incoming_key, candidate_id, decision, notes) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(incoming_key, candidate_id) DO UPDATE SET decision = excluded.decision, "
                    "notes = excluded.notes, updated_at = CURRENT_TIMESTAMP",
                    (incoming_key, candidate_id, decision, notes),
                )

    def get_matcher_review(self, incoming_key: str, candidate_id: str) -> dict:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT decision, notes, updated_at FROM matcher_reviews WHERE incoming_key = ? AND candidate_id = ?",
                (incoming_key, candidate_id),
            ).fetchone()
        return {"decision": row[0], "notes": row[1], "updated_at": row[2]} if row else {
            "decision": "", "notes": "", "updated_at": ""}

    def all_matcher_reviews(self) -> list[dict]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT incoming_key, candidate_id, decision, notes FROM matcher_reviews"
            ).fetchall()
        return [dict(incoming_key=row[0], candidate_id=row[1], decision=row[2], notes=row[3]) for row in rows]

    def save_health_run(self, result: dict, source: str) -> int:
        with closing(self._connect()) as connection:
            with connection:
                cursor = connection.execute(
                    "INSERT INTO health_runs (completed, start_date, end_date, source, result) VALUES (?, ?, ?, ?, ?)",
                    (int(result["completed"]), result["start"], result["end"], source, json.dumps(result)))
                return int(cursor.lastrowid)

    def health_history(self, limit: int = 20) -> list[dict]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT id, started_at, completed, start_date, end_date, source, result FROM health_runs "
                "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(id=row[0], started_at=row[1], completed=bool(row[2]), start=row[3], end=row[4],
                     source=row[5], summary=json.loads(row[6])["summary"]) for row in rows]

    def health_run(self, run_id: int) -> dict:
        with closing(self._connect()) as connection:
            row = connection.execute("SELECT result FROM health_runs WHERE id = ?", (run_id,)).fetchone()
        if not row:
            raise ValueError("Health Check run not found")
        return json.loads(row[0])

    def previous_health_end(self) -> str:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT end_date FROM health_runs WHERE completed = 1 ORDER BY id DESC LIMIT 1").fetchone()
        return row[0] if row else ""

    def save_health_review(self, account_id: str, reviewed: bool, notes: str) -> dict:
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    "INSERT INTO health_reviews (account_id, reviewed, notes) VALUES (?, ?, ?) "
                    "ON CONFLICT(account_id) DO UPDATE SET reviewed=excluded.reviewed, "
                    "notes=excluded.notes, updated_at=CURRENT_TIMESTAMP", (account_id, int(reviewed), notes))
                connection.execute(
                    "INSERT INTO health_review_events (account_id, reviewed, notes) VALUES (?, ?, ?)",
                    (account_id, int(reviewed), notes))
        return self.get_health_review(account_id)

    def get_health_review(self, account_id: str) -> dict:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT reviewed, notes, updated_at FROM health_reviews WHERE account_id = ?", (account_id,)).fetchone()
        with closing(self._connect()) as connection:
            history = connection.execute(
                "SELECT reviewed, notes, created_at FROM health_review_events WHERE account_id = ? "
                "ORDER BY id DESC LIMIT 20", (account_id,)).fetchall()
        return dict(reviewed=bool(row[0]) if row else False, notes=row[1] if row else "",
                    updated_at=row[2] if row else "", history=[dict(reviewed=bool(item[0]), notes=item[1],
                                                                  created_at=item[2]) for item in history])

    def create_board_item(self, retain_id: str, dissolve_id: str, data: dict, notes: str,
                          owner_emails: dict[str, str]) -> tuple[int, bool]:
        with closing(self._connect()) as connection:
            with connection:
                existing = connection.execute(
                    "SELECT id FROM board_items WHERE retain_id = ? AND dissolve_id = ?",
                    (retain_id, dissolve_id)).fetchone()
                if existing:
                    return int(existing[0]), False
                cursor = connection.execute(
                    "INSERT INTO board_items (retain_id, dissolve_id, data, notes, retry_status) VALUES (?, ?, ?, ?, ?)",
                    (retain_id, dissolve_id, json.dumps(data), notes, "Needs attention"))
                item_id = int(cursor.lastrowid)
                for role, email in owner_emails.items():
                    if email:
                        connection.execute(
                            "INSERT INTO board_owner_emails (item_id, owner_role, email) VALUES (?, ?, ?)",
                            (item_id, role, email))
                return item_id, True

    def board_item(self, item_id: int) -> dict:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT id, retain_id, dissolve_id, data, notes, retry_status, last_error, created_at, updated_at "
                "FROM board_items WHERE id = ?", (item_id,)).fetchone()
            if not row:
                raise ValueError("Review item not found")
            emails = connection.execute(
                "SELECT owner_role, email FROM board_owner_emails WHERE item_id = ?", (item_id,)).fetchall()
            attachments = connection.execute(
                "SELECT kind, path, checksum, created_at FROM board_attachments WHERE item_id = ? ORDER BY kind",
                (item_id,)).fetchall()
        result = dict(id=row[0], retain_id=row[1], dissolve_id=row[2], **json.loads(row[3]),
                      notes=row[4], retry_status=row[5], last_error=row[6], created_at=row[7], updated_at=row[8])
        result["owner_emails"] = {role: email for role, email in emails}
        result["attachments"] = [dict(kind=kind, path=path, checksum=checksum, created_at=created_at)
                                 for kind, path, checksum, created_at in attachments]
        return result

    def board_items(self, limit: int = 500) -> list[dict]:
        with closing(self._connect()) as connection:
            ids = [row[0] for row in connection.execute(
                "SELECT id FROM board_items ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
        return [self.board_item(item_id) for item_id in ids]

    def find_board_pair(self, retain_id: str, dissolve_id: str) -> dict | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT id FROM board_items WHERE retain_id = ? AND dissolve_id = ?",
                (retain_id, dissolve_id)).fetchone()
        return self.board_item(int(row[0])) if row else None

    def update_board_item(self, item_id: int, data: dict | None = None,
                          retry_status: str | None = None, last_error: str | None = None,
                          notes: str | None = None) -> dict:
        current = self.board_item(item_id)
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    "UPDATE board_items SET data = ?, retry_status = ?, last_error = ?, notes = ?, "
                    "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (json.dumps(data if data is not None else {key: current[key] for key in current
                     if key not in {"id", "retain_id", "dissolve_id", "notes", "retry_status", "last_error",
                                    "created_at", "updated_at", "owner_emails", "attachments"}}),
                     retry_status if retry_status is not None else current["retry_status"],
                     last_error if last_error is not None else current["last_error"],
                     notes if notes is not None else current["notes"], item_id))
        return self.board_item(item_id)

    def add_board_attachment(self, item_id: int, kind: str, path: str, checksum: str) -> None:
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    "INSERT INTO board_attachments (item_id, kind, path, checksum) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(item_id, kind) DO UPDATE SET path=excluded.path, checksum=excluded.checksum",
                    (item_id, kind, path, checksum))

    def add_training_attempt(self, scenario_id: str, tool: str, decision: str,
                             evidence_notes: str, correct: bool) -> dict:
        with closing(self._connect()) as connection:
            with connection:
                cursor = connection.execute(
                    "INSERT INTO training_attempts (scenario_id, tool, decision, evidence_notes, correct) "
                    "VALUES (?, ?, ?, ?, ?)", (scenario_id, tool, decision, evidence_notes, int(correct)))
                attempt_id = int(cursor.lastrowid)
        return self.training_attempt(attempt_id)

    def training_attempt(self, attempt_id: int) -> dict:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT id, scenario_id, tool, decision, evidence_notes, correct, created_at "
                "FROM training_attempts WHERE id = ?", (attempt_id,)).fetchone()
        if not row:
            raise ValueError("Training attempt not found")
        return dict(id=row[0], scenario_id=row[1], tool=row[2], decision=row[3],
                    evidence_notes=row[4], correct=bool(row[5]), created_at=row[6])

    def training_attempts(self, limit: int = 5000) -> list[dict]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT id, scenario_id, tool, decision, evidence_notes, correct, created_at "
                "FROM training_attempts ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(id=row[0], scenario_id=row[1], tool=row[2], decision=row[3],
                     evidence_notes=row[4], correct=bool(row[5]), created_at=row[6]) for row in rows]

    def has_training_attempt(self, scenario_id: str) -> bool:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT 1 FROM training_attempts WHERE scenario_id = ? LIMIT 1", (scenario_id,)).fetchone()
        return bool(row)

    def mark_training_revealed(self, scenario_id: str) -> None:
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    "INSERT OR IGNORE INTO training_reveals (scenario_id) VALUES (?)", (scenario_id,))

    def training_reveals(self) -> set[str]:
        with closing(self._connect()) as connection:
            rows = connection.execute("SELECT scenario_id FROM training_reveals").fetchall()
        return {row[0] for row in rows}

    def reset_training_state(self, reset_progress: bool) -> None:
        tables = ["events", "merge_reviews", "matcher_reviews", "health_runs", "health_reviews",
                  "health_review_events", "board_items", "board_owner_emails", "board_attachments"]
        if reset_progress:
            tables += ["training_attempts", "training_reveals"]
        with closing(self._connect()) as connection:
            with connection:
                for table in tables:
                    connection.execute(f'DELETE FROM "{table}"')
                connection.execute(
                    "INSERT INTO preferences (key, value) VALUES ('source', 'api') "
                    "ON CONFLICT(key) DO UPDATE SET value = 'api'")

