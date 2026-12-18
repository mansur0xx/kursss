#!/usr/bin/env python3
"""Сыртқы не жергілікті URL бойынша жүйені тек GET сұраныстарымен тексеретін smoke-скрипт."""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class Result:
    name: str
    ok: bool
    status: int | None
    ms: int
    detail: str = ""


def _get(url: str, timeout: float) -> tuple[int | None, bytes, int, str]:
    req = urllib.request.Request(
        url,
        method="GET",
        headers={"User-Agent": "quizai-smoke/1.0"},
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            ms = int((time.perf_counter() - started) * 1000)
            return resp.status, body, ms, ""
    except urllib.error.HTTPError as exc:
        body = exc.read()
        ms = int((time.perf_counter() - started) * 1000)
        return exc.code, body, ms, ""
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        ms = int((time.perf_counter() - started) * 1000)
        return None, b"", ms, str(exc)


def run(base: str, realm: str = "quizai", timeout: float = 15.0) -> list[Result]:
    """4 негізгі GET тексеруін орындайды және Result тізімін қайтарады."""
    root = base.rstrip("/")
    results: list[Result] = []

    # 1. Веб-интерфейс (Next.js)
    status, _, ms, err = _get(f"{root}/", timeout)
    results.append(
        Result(
            name="web /",
            ok=(status == 200),
            status=status,
            ms=ms,
            detail=err or ("" if status == 200 else f"expected 200, got {status}"),
        )
    )

    # 2. Backend API healthcheck
    status, _, ms, err = _get(f"{root}/api/health", timeout)
    results.append(
        Result(
            name="api /api/health",
            ok=(status == 200),
            status=status,
            ms=ms,
            detail=err or ("" if status == 200 else f"expected 200, got {status}"),
        )
    )

    # 3. Keycloak OIDC issuer (PUBLIC_URL-мен дәл сәйкес болуы тиіс)
    expected_issuer = f"{root}/auth/realms/{realm}"
    status, body, ms, err = _get(
        f"{expected_issuer}/.well-known/openid-configuration",
        timeout,
    )
    if status != 200:
        results.append(
            Result(
                name="keycloak issuer",
                ok=False,
                status=status,
                ms=ms,
                detail=err or f"expected 200, got {status}",
            )
        )
    else:
        try:
            payload = json.loads(body.decode("utf-8"))
            got_issuer = payload.get("issuer")
            if got_issuer == expected_issuer:
                results.append(
                    Result(
                        name="keycloak issuer",
                        ok=True,
                        status=status,
                        ms=ms,
                        detail=expected_issuer,
                    )
                )
            else:
                results.append(
                    Result(
                        name="keycloak issuer",
                        ok=False,
                        status=status,
                        ms=ms,
                        detail=f"issuer {got_issuer} ≠ {expected_issuer}",
                    )
                )
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            results.append(
                Result(
                    name="keycloak issuer",
                    ok=False,
                    status=status,
                    ms=ms,
                    detail="invalid JSON in openid-configuration",
                )
            )

    # 4. /.env сыртқа жабық болуы тиіс (200 емес, әдетте 404)
    status, _, ms, err = _get(f"{root}/.env", timeout)
    if status is None:
        results.append(
            Result(
                name="/.env жабық",
                ok=False,
                status=None,
                ms=ms,
                detail=err,
            )
        )
    else:
        closed = status != 200
        results.append(
            Result(
                name="/.env жабық",
                ok=closed,
                status=status,
                ms=ms,
                detail="" if closed else "/.env сыртқа ашық тұр!",
            )
        )

    return results


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="QuizAI smoke-тексеруі (тек GET, құпия кілтсіз)."
    )
    parser.add_argument(
        "base",
        help="Негізгі URL (мысалы: https://calm-river.trycloudflare.com немесе http://localhost:8080)",
    )
    parser.add_argument("--realm", default="quizai", help="Keycloak realm атауы (әдепкі: quizai)")
    parser.add_argument("--timeout", type=float, default=15.0, help="Сұраныс timeout (секунд)")
    args = parser.parse_args(argv)

    results = run(args.base, realm=args.realm, timeout=args.timeout)
    failed = 0
    for item in results:
        mark = "✓" if item.ok else "✗"
        code = str(item.status) if item.status is not None else "ERR"
        suffix = f"  ({item.detail})" if item.detail else ""
        print(f"{mark} {item.name:<18} {code:>4}  {item.ms:>4}ms{suffix}")
        if not item.ok:
            failed += 1

    if failed == 0:
        print("smoke: бәрі жасыл")
        return 0
    print(f"smoke: {failed} тексеру сәтсіз")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
