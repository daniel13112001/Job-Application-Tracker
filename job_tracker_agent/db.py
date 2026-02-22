from __future__ import annotations

import csv
import sqlite3
from datetime import date
from pathlib import Path

from .models import JobEvent


STATUS_PRIORITY = {
    "unknown": 0,
    "applied": 1,
    "in_progress": 2,
    "interview": 3,
    "offer": 4,
    "denied": 5,
}


class TrackerDB:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row

    def close(self) -> None:
        self.conn.close()

    def init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_uid TEXT NOT NULL UNIQUE,
                account_name TEXT NOT NULL,
                provider TEXT NOT NULL,
                message_date TEXT,
                sender TEXT,
                subject TEXT,
                company TEXT,
                role TEXT,
                status TEXT NOT NULL,
                snippet TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL,
                first_seen_date TEXT,
                last_update_date TEXT,
                source_accounts TEXT NOT NULL DEFAULT '',
                latest_sender TEXT,
                latest_subject TEXT,
                notes TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(company, role)
            );
            """
        )
        self.conn.commit()

    def ingest_event(self, event: JobEvent) -> bool:
        cur = self.conn.execute(
            """
            INSERT OR IGNORE INTO events (
                message_uid, account_name, provider, message_date,
                sender, subject, company, role, status, snippet
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event.message_uid,
                event.account_name,
                event.provider,
                event.message_date,
                event.sender,
                event.subject,
                event.company,
                event.role,
                event.status,
                event.snippet,
            ),
        )
        inserted = cur.rowcount > 0
        if inserted:
            self._upsert_application(event)
            self.conn.commit()
        return inserted

    def _upsert_application(self, event: JobEvent) -> None:
        key_company = (event.company or "Unknown").strip() or "Unknown"
        key_role = (event.role or "").strip()

        row = self.conn.execute(
            "SELECT * FROM applications WHERE company = ? AND role = ?",
            (key_company, key_role),
        ).fetchone()

        if not row:
            self.conn.execute(
                """
                INSERT INTO applications (
                    company, role, status, first_seen_date, last_update_date,
                    source_accounts, latest_sender, latest_subject
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    key_company,
                    key_role,
                    event.status,
                    event.message_date,
                    event.message_date,
                    event.account_name,
                    event.sender,
                    event.subject,
                ),
            )
            return

        first_seen = _min_date(row["first_seen_date"], event.message_date)
        last_update = row["last_update_date"] or ""

        should_replace_status = False
        if event.message_date and last_update:
            if event.message_date > last_update:
                should_replace_status = True
            elif event.message_date == last_update:
                should_replace_status = STATUS_PRIORITY.get(event.status, 0) >= STATUS_PRIORITY.get(
                    row["status"], 0
                )
        elif event.message_date and not last_update:
            should_replace_status = True

        status = row["status"]
        latest_sender = row["latest_sender"]
        latest_subject = row["latest_subject"]
        updated_last = last_update
        if should_replace_status:
            status = event.status
            latest_sender = event.sender
            latest_subject = event.subject
            updated_last = event.message_date

        existing_accounts = {
            x.strip() for x in (row["source_accounts"] or "").split(",") if x.strip()
        }
        existing_accounts.add(event.account_name)
        source_accounts = ", ".join(sorted(existing_accounts))

        self.conn.execute(
            """
            UPDATE applications
               SET status = ?,
                   first_seen_date = ?,
                   last_update_date = ?,
                   source_accounts = ?,
                   latest_sender = ?,
                   latest_subject = ?,
                   updated_at = CURRENT_TIMESTAMP
             WHERE id = ?
            """,
            (
                status,
                first_seen,
                updated_last,
                source_accounts,
                latest_sender,
                latest_subject,
                row["id"],
            ),
        )

    def export_csv(self, output_path: str | Path) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        rows = self.get_application_rows()

        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                [
                    "company",
                    "role",
                    "status",
                    "first_seen_date",
                    "last_update_date",
                    "source_accounts",
                    "latest_sender",
                    "latest_subject",
                    "notes",
                ]
            )
            for row in rows:
                writer.writerow([row[col] for col in row.keys()])

        return path

    def get_application_rows(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            """
            SELECT company, role, status, first_seen_date, last_update_date,
                   source_accounts, latest_sender, latest_subject, notes
              FROM applications
             ORDER BY
                CASE status
                    WHEN 'interview' THEN 1
                    WHEN 'offer' THEN 2
                    WHEN 'in_progress' THEN 3
                    WHEN 'applied' THEN 4
                    WHEN 'denied' THEN 5
                    ELSE 6
                END,
                COALESCE(last_update_date, '') DESC,
                company ASC
            """
        ).fetchall()

    def status_summary(self) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT status, COUNT(*) AS c FROM applications GROUP BY status ORDER BY c DESC"
        ).fetchall()
        return {row["status"]: int(row["c"]) for row in rows}


def _min_date(a: str | None, b: str | None) -> str:
    if a and b:
        return a if a <= b else b
    return a or b or date.today().isoformat()
