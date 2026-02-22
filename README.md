# Job Application Email Tracker Agent

This agent scans multiple Gmail + Outlook inboxes (via IMAP), detects job-application messages from this year, infers their status, and builds a tracker in SQLite/CSV/Google Sheets.

## What it tracks

- `applied`
- `in_progress`
- `interview`
- `offer`
- `denied`
- `unknown`

## Project layout

- `job_tracker_agent/` - core code
- `config/accounts.example.yaml` - multi-account config template
- `data/job_tracker.db` - SQLite tracker (created at runtime)
- `data/job_tracker.csv` - CSV export (created at runtime)

## 1) Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 2) Configure accounts

Copy and edit the example:

```bash
cp config/accounts.example.yaml config/accounts.yaml
```

Each account entry requires:

- `name`: unique label
- `provider`: `gmail` or `outlook`
- `email`
- `password_env`: environment variable name storing IMAP app password
- optional `imap_host`, `imap_port`, `folders`

## 3) Set environment variables for app passwords

```bash
export GMAIL_PERSONAL_APP_PASSWORD='your_app_password'
export GMAIL_WORK_APP_PASSWORD='your_app_password'
export OUTLOOK_PERSONAL_APP_PASSWORD='your_app_password'
```

Notes:

- Gmail typically requires 2FA + App Passwords.
- Outlook/Hotmail/Live usually supports IMAP with app passwords; Microsoft 365 may require org policy support and `outlook.office365.com`.

## 4) Run sync for this year

```bash
python -m job_tracker_agent sync --config config/accounts.yaml --year 2026
```

If `--year` is omitted, it defaults to the current year.

## 5) Export tracker CSV

```bash
python -m job_tracker_agent export --db data/job_tracker.db --output data/job_tracker.csv
```

## 6) View summary

```bash
python -m job_tracker_agent summary --db data/job_tracker.db
```

## 7) Sync tracker to Google Sheets

1. Create or use a Google Cloud project.
2. Enable the Google Sheets API.
3. Create a service account and download its JSON key file.
4. Share your target Google Sheet with the service account email (Editor access).
5. Set credentials env var or pass the file path directly.

```bash
export GOOGLE_SHEETS_CREDENTIALS_FILE='/absolute/path/to/service-account.json'
python -m job_tracker_agent sheets-sync \
  --db data/job_tracker.db \
  --spreadsheet-id 'YOUR_SPREADSHEET_ID' \
  --sheet 'JobTracker'
```

Alternative:

```bash
python -m job_tracker_agent sheets-sync \
  --db data/job_tracker.db \
  --spreadsheet-id 'YOUR_SPREADSHEET_ID' \
  --sheet 'JobTracker' \
  --credentials-file '/absolute/path/to/service-account.json'
```

## How matching works

- Pulls emails since Jan 1 of selected year.
- Keeps likely job-related emails by keyword hints.
- Classifies status with pattern matching.
- Groups into applications by `(company, role)` and keeps latest known status.

## Caveats

- This is heuristic matching (not perfect). Some emails may be misclassified.
- If you want higher accuracy, add an LLM-based classifier as a second pass.
- IMAP access must be enabled for each mailbox.

## Quick improvement ideas

- Add vendor-specific filters (Greenhouse, Lever, Workday, Ashby).
- Add a manual review queue for `unknown` status.
- Add Google Sheets/Notion sync output.
