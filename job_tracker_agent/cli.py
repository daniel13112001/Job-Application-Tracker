from __future__ import annotations

import argparse

from .config import ConfigError, load_config
from .db import TrackerDB
from .sheets import GoogleSheetsSync
from .tracker import JobTrackerAgent


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="job-tracker-agent",
        description="Collects job-application updates from Gmail/Outlook via IMAP and builds a tracker.",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    sync = sub.add_parser("sync", help="Fetch emails and update tracker database")
    sync.add_argument("--config", required=True, help="Path to YAML config file")
    sync.add_argument(
        "--db",
        default="data/job_tracker.db",
        help="Path to SQLite database (default: data/job_tracker.db)",
    )
    sync.add_argument(
        "--year",
        type=int,
        default=None,
        help="Only consider emails since Jan 1 of this year (default: current year)",
    )

    export = sub.add_parser("export", help="Export current tracker to CSV")
    export.add_argument(
        "--db",
        default="data/job_tracker.db",
        help="Path to SQLite database (default: data/job_tracker.db)",
    )
    export.add_argument(
        "--output",
        default="data/job_tracker.csv",
        help="CSV output path (default: data/job_tracker.csv)",
    )

    summary = sub.add_parser("summary", help="Print current status counts")
    summary.add_argument(
        "--db",
        default="data/job_tracker.db",
        help="Path to SQLite database (default: data/job_tracker.db)",
    )

    sheets = sub.add_parser(
        "sheets-sync",
        help="Sync tracker rows into a Google Sheet tab",
    )
    sheets.add_argument(
        "--db",
        default="data/job_tracker.db",
        help="Path to SQLite database (default: data/job_tracker.db)",
    )
    sheets.add_argument(
        "--spreadsheet-id",
        required=True,
        help="Target Google Spreadsheet ID",
    )
    sheets.add_argument(
        "--sheet",
        default="JobTracker",
        help="Sheet/tab name to write into (default: JobTracker)",
    )
    sheets.add_argument(
        "--credentials-file",
        default=None,
        help=(
            "Path to Google service-account JSON. "
            "Defaults to GOOGLE_SHEETS_CREDENTIALS_FILE or GOOGLE_APPLICATION_CREDENTIALS."
        ),
    )

    return parser


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()

    if args.command == "sync":
        try:
            cfg = load_config(args.config)
        except ConfigError as exc:
            parser.error(str(exc))

        db = TrackerDB(args.db)
        try:
            db.init_schema()
            agent = JobTrackerAgent(cfg, db)
            stats = agent.sync(year=args.year)
            print(
                "sync complete: "
                f"scanned={stats['scanned']} matched={stats['matched']} inserted={stats['inserted']}"
            )
        finally:
            db.close()
        return 0

    if args.command == "export":
        db = TrackerDB(args.db)
        try:
            db.init_schema()
            out = db.export_csv(args.output)
            print(f"tracker exported to {out}")
        finally:
            db.close()
        return 0

    if args.command == "summary":
        db = TrackerDB(args.db)
        try:
            db.init_schema()
            summary = db.status_summary()
            if not summary:
                print("no applications found")
            else:
                for status, count in summary.items():
                    print(f"{status}: {count}")
        finally:
            db.close()
        return 0

    if args.command == "sheets-sync":
        db = TrackerDB(args.db)
        try:
            db.init_schema()
            try:
                creds_file = GoogleSheetsSync.resolve_credentials_file(args.credentials_file)
                syncer = GoogleSheetsSync(creds_file)
                stats = syncer.sync_tracker(
                    db=db,
                    spreadsheet_id=args.spreadsheet_id,
                    sheet_name=args.sheet,
                )
                print(
                    "sheet sync complete: "
                    f"applications={stats['applications']} rows_written={stats['rows_written']}"
                )
            except (ValueError, FileNotFoundError, RuntimeError) as exc:
                parser.error(str(exc))
        finally:
            db.close()
        return 0

    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
