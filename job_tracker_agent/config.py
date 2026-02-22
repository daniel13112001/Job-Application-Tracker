from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


DEFAULT_HOSTS = {
    "gmail": "imap.gmail.com",
    "outlook": "imap-mail.outlook.com",
}


@dataclass(frozen=True)
class AccountConfig:
    name: str
    provider: str
    email: str
    password_env: str
    username: str | None = None
    imap_host: str | None = None
    imap_port: int = 993
    folders: tuple[str, ...] = ("INBOX",)

    def resolved_host(self) -> str:
        host = self.imap_host or DEFAULT_HOSTS.get(self.provider.lower())
        if not host:
            raise ValueError(
                f"Unknown provider '{self.provider}' for account '{self.name}'. "
                "Set imap_host explicitly in config."
            )
        return host

    def resolved_username(self) -> str:
        return self.username or self.email


@dataclass(frozen=True)
class AppConfig:
    accounts: tuple[AccountConfig, ...] = field(default_factory=tuple)


class ConfigError(ValueError):
    pass


def _as_tuple_strings(value: Any, fallback: tuple[str, ...]) -> tuple[str, ...]:
    if value is None:
        return fallback
    if not isinstance(value, list):
        raise ConfigError("'folders' must be a list of folder names")
    items = [str(x).strip() for x in value if str(x).strip()]
    return tuple(items) if items else fallback


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path)
    if not config_path.exists():
        raise ConfigError(f"Config file not found: {config_path}")

    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ConfigError("Config must be a YAML object")

    accounts_raw = raw.get("accounts")
    if not isinstance(accounts_raw, list) or not accounts_raw:
        raise ConfigError("Config must include a non-empty 'accounts' list")

    accounts: list[AccountConfig] = []
    seen_names: set[str] = set()

    for idx, item in enumerate(accounts_raw, start=1):
        if not isinstance(item, dict):
            raise ConfigError(f"Account #{idx} must be an object")

        try:
            name = str(item["name"]).strip()
            provider = str(item["provider"]).strip().lower()
            email = str(item["email"]).strip()
            password_env = str(item["password_env"]).strip()
        except KeyError as exc:
            raise ConfigError(
                f"Account #{idx} is missing required key: {exc.args[0]}"
            ) from exc

        if not name:
            raise ConfigError(f"Account #{idx} has an empty name")
        if name in seen_names:
            raise ConfigError(f"Duplicate account name: {name}")
        seen_names.add(name)

        account = AccountConfig(
            name=name,
            provider=provider,
            email=email,
            password_env=password_env,
            username=(str(item.get("username") or "").strip() or None),
            imap_host=(str(item.get("imap_host") or "").strip() or None),
            imap_port=int(item.get("imap_port", 993)),
            folders=_as_tuple_strings(item.get("folders"), ("INBOX",)),
        )
        accounts.append(account)

    return AppConfig(accounts=tuple(accounts))
