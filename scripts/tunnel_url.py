#!/usr/bin/env python3
"""Cloudflare Quick Tunnel адресін cloudflared логынан оқып, .env-тегі PUBLIC_URL-ді жаңартады."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import Callable, Sequence

# api.trycloudflare.com — cloudflared ішкі қызмет адресі, туннель емес
URL_RE = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")


def find_url(log: str) -> str | None:
    """Логтан ең соңғы trycloudflare.com туннель адресін табады."""
    found = URL_RE.findall(log)
    return found[-1] if found else None


def set_env_value(text: str, key: str, value: str) -> str:
    """ENV мәтініндегі KEY= мәнін жаңартады немесе жоқ болса соңына қосады.

    Түсініктемелер мен басқа барлық жолдар өзгеріссіз сақталады.
    """
    pattern = re.compile(rf"^{re.escape(key)}=.*$", re.MULTILINE)
    new_line = f"{key}={value}"
    if pattern.search(text):
        return pattern.sub(lambda _: new_line, text, count=1)
    if text and not text.endswith("\n"):
        text += "\n"
    return f"{text}{new_line}\n"


def _read_cloudflared_logs() -> str:
    proc = subprocess.run(
        ["docker", "compose", "--profile", "tunnel", "logs", "cloudflared"],
        capture_output=True,
        text=True,
        check=False,
    )
    return f"{proc.stdout}\n{proc.stderr}"


def main(
    argv: Sequence[str] | None = None,
    *,
    log_source: str | Callable[[], str] | None = None,
    env_path: Path = Path(".env"),
) -> int:
    _ = argv
    if callable(log_source):
        log = log_source()
    elif isinstance(log_source, str):
        log = log_source
    else:
        log = _read_cloudflared_logs()

    url = find_url(log)
    if not url:
        print(
            "✗ cloudflared логынан trycloudflare.com адресі табылмады.\n"
            "  Алдымен іске қосыңыз: docker compose --profile tunnel up -d cloudflared",
            file=sys.stderr,
        )
        return 1

    existing = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
    updated = set_env_value(existing, "PUBLIC_URL", url)
    env_path.write_text(updated, encoding="utf-8")

    print(f"✓ PUBLIC_URL={url}")
    print("Келесі қадамдар:")
    print("  1. docker compose --profile tunnel up -d --build")
    print(f"  2. Keycloak (quizai-web): Valid redirect URIs -> {url}/*")
    print(f"     Keycloak (quizai-web): Web origins         -> {url}")
    print(f"  3. python scripts/smoke.py {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
