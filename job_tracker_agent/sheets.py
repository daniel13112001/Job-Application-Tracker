from __future__ import annotations

import os
from pathlib import Path

from .db import TrackerDB

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
HEADERS = [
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


class GoogleSheetsSync:
    def __init__(self, credentials_file: str | Path):
        try:
            from google.oauth2.service_account import Credentials
            from googleapiclient.discovery import build
        except ImportError as exc:
            raise RuntimeError(
                "Google Sheets dependencies missing. Run: pip install -r requirements.txt"
            ) from exc

        creds_path = Path(credentials_file)
        if not creds_path.exists():
            raise FileNotFoundError(f"Google service account JSON not found: {creds_path}")

        creds = Credentials.from_service_account_file(str(creds_path), scopes=SCOPES)
        self.service = build("sheets", "v4", credentials=creds)

    @staticmethod
    def resolve_credentials_file(cli_value: str | None) -> str:
        if cli_value:
            return cli_value

        env_value = os.getenv("GOOGLE_SHEETS_CREDENTIALS_FILE") or os.getenv(
            "GOOGLE_APPLICATION_CREDENTIALS"
        )
        if env_value:
            return env_value

        raise ValueError(
            "Missing Google credentials file. Set --credentials-file or "
            "GOOGLE_SHEETS_CREDENTIALS_FILE (or GOOGLE_APPLICATION_CREDENTIALS)."
        )

    def sync_tracker(
        self,
        db: TrackerDB,
        spreadsheet_id: str,
        sheet_name: str,
    ) -> dict[str, int]:
        self._ensure_sheet_exists(spreadsheet_id, sheet_name)

        rows = db.get_application_rows()
        values: list[list[str]] = [HEADERS]
        for row in rows:
            values.append([str(row[col] or "") for col in HEADERS])

        a1_sheet = _quote_sheet_name(sheet_name)

        self.service.spreadsheets().values().clear(
            spreadsheetId=spreadsheet_id,
            range=f"{a1_sheet}!A:Z",
            body={},
        ).execute()

        self.service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id,
            range=f"{a1_sheet}!A1",
            valueInputOption="RAW",
            body={"values": values},
        ).execute()

        return {
            "rows_written": len(values),
            "applications": len(rows),
        }

    def _ensure_sheet_exists(self, spreadsheet_id: str, sheet_name: str) -> None:
        meta = self.service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
        sheets = meta.get("sheets", [])
        titles = {
            (item.get("properties") or {}).get("title", "")
            for item in sheets
            if isinstance(item, dict)
        }

        if sheet_name in titles:
            return

        self.service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={
                "requests": [
                    {
                        "addSheet": {
                            "properties": {
                                "title": sheet_name,
                            }
                        }
                    }
                ]
            },
        ).execute()


def _quote_sheet_name(sheet_name: str) -> str:
    escaped = sheet_name.replace("'", "''")
    return f"'{escaped}'"
