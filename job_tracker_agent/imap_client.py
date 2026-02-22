from __future__ import annotations

import imaplib
import os
import re
from datetime import date
from email import message_from_bytes
from email.header import decode_header, make_header
from email.message import Message
from email.utils import parsedate_to_datetime
from typing import Iterable

from .config import AccountConfig
from .models import EmailRecord


def _decode_header(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value))).strip()
    except Exception:
        return value.strip()


def _to_text(payload: bytes, charset: str | None) -> str:
    charset = (charset or "utf-8").strip().lower()
    try:
        return payload.decode(charset, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def _html_to_text(html: str) -> str:
    html = re.sub(r"<script[\\s\\S]*?</script>", " ", html, flags=re.IGNORECASE)
    html = re.sub(r"<style[\\s\\S]*?</style>", " ", html, flags=re.IGNORECASE)
    html = re.sub(r"<[^>]+>", " ", html)
    html = re.sub(r"\\s+", " ", html)
    return html.strip()


def _extract_text(msg: Message) -> str:
    text_parts: list[str] = []
    html_parts: list[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            content_disposition = (part.get("Content-Disposition") or "").lower()
            if "attachment" in content_disposition:
                continue
            content_type = (part.get_content_type() or "").lower()
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset()
            decoded = _to_text(payload, charset)
            if content_type == "text/plain":
                text_parts.append(decoded)
            elif content_type == "text/html":
                html_parts.append(decoded)
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            decoded = _to_text(payload, msg.get_content_charset())
            if (msg.get_content_type() or "").lower() == "text/html":
                html_parts.append(decoded)
            else:
                text_parts.append(decoded)

    if text_parts:
        combined = "\n".join(text_parts)
    elif html_parts:
        combined = "\n".join(_html_to_text(x) for x in html_parts)
    else:
        combined = ""

    return re.sub(r"\\s+", " ", combined).strip()


def _normalize_date(raw_date: str | None) -> str:
    if not raw_date:
        return ""
    try:
        dt = parsedate_to_datetime(raw_date)
        return dt.date().isoformat()
    except Exception:
        return ""


class ImapMailbox:
    def __init__(self, account: AccountConfig):
        self.account = account

    def _connect(self) -> imaplib.IMAP4_SSL:
        host = self.account.resolved_host()
        password = os.getenv(self.account.password_env, "")
        if not password:
            raise RuntimeError(
                f"Missing password env var '{self.account.password_env}' for account '{self.account.name}'"
            )

        client = imaplib.IMAP4_SSL(host=host, port=self.account.imap_port)
        client.login(self.account.resolved_username(), password)
        return client

    def fetch_since(self, since: date) -> Iterable[EmailRecord]:
        since_imap = since.strftime("%d-%b-%Y")

        client = self._connect()
        try:
            for folder in self.account.folders:
                status, _ = client.select(folder, readonly=True)
                if status != "OK":
                    continue

                status, data = client.uid("search", None, "SINCE", since_imap)
                if status != "OK" or not data or not data[0]:
                    continue

                uids = data[0].split()
                for uid in uids:
                    status, fetched = client.uid("fetch", uid, "(RFC822)")
                    if status != "OK" or not fetched:
                        continue

                    raw_message = None
                    for part in fetched:
                        if isinstance(part, tuple) and len(part) > 1:
                            raw_message = part[1]
                            break
                    if not raw_message:
                        continue

                    msg = message_from_bytes(raw_message)
                    subject = _decode_header(msg.get("Subject"))
                    sender = _decode_header(msg.get("From"))
                    body = _extract_text(msg)
                    message_date = _normalize_date(msg.get("Date"))

                    uid_text = uid.decode("utf-8", errors="replace")
                    message_uid = f"{self.account.name}:{folder}:{uid_text}"

                    yield EmailRecord(
                        message_uid=message_uid,
                        account_name=self.account.name,
                        provider=self.account.provider,
                        message_date=message_date,
                        sender=sender,
                        subject=subject,
                        body=body,
                    )
        finally:
            try:
                client.logout()
            except Exception:
                pass
