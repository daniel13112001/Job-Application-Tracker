from __future__ import annotations

import re
from email.utils import parseaddr

from .models import EmailRecord, JobEvent


STATUS_PATTERNS = {
    "denied": [
        r"unfortunately",
        r"regret to inform",
        r"not moving forward",
        r"rejected",
        r"decline[dr]?",
        r"not selected",
    ],
    "offer": [
        r"offer",
        r"pleased to extend",
        r"welcome aboard",
    ],
    "interview": [
        r"interview",
        r"phone screen",
        r"onsite",
        r"technical screen",
        r"meet with",
        r"availability",
        r"calendar",
    ],
    "in_progress": [
        r"assessment",
        r"take[- ]home",
        r"next step",
        r"moving forward",
        r"under review",
        r"review your application",
        r"recruiter",
    ],
    "applied": [
        r"application received",
        r"thanks for applying",
        r"thank you for applying",
        r"we have received your application",
        r"submitted your application",
    ],
}

JOB_HINTS = [
    "application",
    "applied",
    "interview",
    "recruiter",
    "talent",
    "candidate",
    "job",
    "position",
    "role",
    "hiring",
    "career",
]

ROLE_PATTERNS = [
    r"for the ([A-Za-z0-9 /&+\\-]{3,80}) position",
    r"for ([A-Za-z0-9 /&+\\-]{3,80}) role",
    r"application for ([A-Za-z0-9 /&+\\-]{3,80})",
    r"applied to ([A-Za-z0-9 /&+\\-]{3,80})",
]

STOP_COMPANY_WORDS = {
    "careers",
    "jobs",
    "recruiting",
    "talent",
    "team",
    "notifications",
    "noreply",
    "no-reply",
}


def _normalize_space(text: str) -> str:
    return re.sub(r"\\s+", " ", text).strip()


def _clean_token(token: str) -> str:
    token = re.sub(r"[^A-Za-z0-9 .&+-]", "", token).strip(" .")
    return _normalize_space(token)


def infer_status(subject: str, body: str) -> str:
    hay = f"{subject}\n{body}".lower()

    for status in ("denied", "offer", "interview", "in_progress", "applied"):
        for pattern in STATUS_PATTERNS[status]:
            if re.search(pattern, hay):
                return status
    return "unknown"


def looks_like_job_email(subject: str, sender: str, body: str) -> bool:
    hay = f"{subject}\n{sender}\n{body[:2000]}".lower()
    return any(hint in hay for hint in JOB_HINTS)


def infer_company(sender: str, subject: str) -> str:
    name, email = parseaddr(sender)
    if name:
        cleaned = _clean_token(name)
        lower = cleaned.lower()
        if cleaned and lower not in STOP_COMPANY_WORDS and len(cleaned) > 2:
            return cleaned

    if "@" in email:
        domain = email.split("@", 1)[1].lower()
        root = domain.split(".")[0]
        root = root.replace("mail", "").replace("jobs", "").strip("-_")
        root = _clean_token(root)
        if root and root.lower() not in STOP_COMPANY_WORDS:
            return root.title()

    m = re.search(r"at ([A-Za-z0-9 .&+\\-]{2,80})", subject, flags=re.IGNORECASE)
    if m:
        return _clean_token(m.group(1))

    return "Unknown"


def infer_role(subject: str, body: str) -> str:
    src = f"{subject}\n{body[:3000]}"
    for pattern in ROLE_PATTERNS:
        m = re.search(pattern, src, flags=re.IGNORECASE)
        if m:
            role = _clean_token(m.group(1))
            if role:
                return role

    # Fallback: subject before separators often contains role
    fallback = re.split(r"[-|:]", subject)[0]
    fallback = _clean_token(fallback)
    if len(fallback) >= 4 and len(fallback) <= 80:
        return fallback

    return ""


def build_event(record: EmailRecord) -> JobEvent | None:
    if not looks_like_job_email(record.subject, record.sender, record.body):
        return None

    status = infer_status(record.subject, record.body)
    company = infer_company(record.sender, record.subject)
    role = infer_role(record.subject, record.body)
    snippet = _normalize_space(record.body[:280])

    return JobEvent(
        message_uid=record.message_uid,
        account_name=record.account_name,
        provider=record.provider,
        message_date=record.message_date,
        sender=record.sender,
        subject=record.subject,
        company=company,
        role=role,
        status=status,
        snippet=snippet,
    )
