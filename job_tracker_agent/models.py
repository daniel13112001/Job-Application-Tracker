from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EmailRecord:
    message_uid: str
    account_name: str
    provider: str
    message_date: str
    sender: str
    subject: str
    body: str


@dataclass(frozen=True)
class JobEvent:
    message_uid: str
    account_name: str
    provider: str
    message_date: str
    sender: str
    subject: str
    company: str
    role: str
    status: str
    snippet: str
