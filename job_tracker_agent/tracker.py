from __future__ import annotations

from datetime import date

from .config import AppConfig
from .db import TrackerDB
from .extract import build_event
from .imap_client import ImapMailbox


class JobTrackerAgent:
    def __init__(self, config: AppConfig, db: TrackerDB):
        self.config = config
        self.db = db

    def sync(self, year: int | None = None) -> dict[str, int]:
        if year is None:
            year = date.today().year
        since = date(year, 1, 1)

        scanned = 0
        matched = 0
        inserted = 0

        for account in self.config.accounts:
            mailbox = ImapMailbox(account)
            for record in mailbox.fetch_since(since):
                scanned += 1
                event = build_event(record)
                if not event:
                    continue

                matched += 1
                if self.db.ingest_event(event):
                    inserted += 1

        return {
            "scanned": scanned,
            "matched": matched,
            "inserted": inserted,
        }
