from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tunnel_url  # noqa: E402


def test_finds_tunnel_url() -> None:
    log = (
        "INF +--------------------------------------------------------------------------------------------+\n"
        "INF |  Your quick Tunnel has been created! Visit it at (it may take some time to be reachable):  |\n"
        "INF |  https://calm-river-demo-42.trycloudflare.com                                              |\n"
        "INF +--------------------------------------------------------------------------------------------+\n"
    )
    assert tunnel_url.find_url(log) == "https://calm-river-demo-42.trycloudflare.com"


def test_service_address_is_not_the_tunnel() -> None:
    log = (
        "INF Requesting new quick Tunnel on trycloudflare.com...\n"
        "DBG POST https://api.trycloudflare.com/tunnel\n"
    )
    assert tunnel_url.find_url(log) is None


def test_after_restart_latest_url_wins() -> None:
    log = (
        "INF | https://old-first-tunnel.trycloudflare.com |\n"
        "INF Restarting cloudflared...\n"
        "DBG POST https://api.trycloudflare.com/tunnel\n"
        "INF | https://new-second-tunnel.trycloudflare.com |\n"
    )
    assert tunnel_url.find_url(log) == "https://new-second-tunnel.trycloudflare.com"


def test_set_env_value_replaces_and_keeps_comments() -> None:
    original = (
        "# Nginx порты\n"
        "HTTP_PORT=8080\n"
        "# Сыртқы адрес\n"
        "PUBLIC_URL=https://old-tunnel.trycloudflare.com\n"
        "POSTGRES_PASSWORD=supersecret\n"
    )
    updated = tunnel_url.set_env_value(
        original,
        "PUBLIC_URL",
        "https://fresh-tunnel.trycloudflare.com",
    )
    assert "# Nginx порты\n" in updated
    assert "# Сыртқы адрес\n" in updated
    assert "PUBLIC_URL=https://fresh-tunnel.trycloudflare.com\n" in updated
    assert "old-tunnel" not in updated
    assert "POSTGRES_PASSWORD=supersecret\n" in updated


def test_set_env_value_appends_when_missing() -> None:
    original = "HTTP_PORT=8080\nPOSTGRES_DB=quizai"
    updated = tunnel_url.set_env_value(
        original,
        "PUBLIC_URL",
        "https://added-tunnel.trycloudflare.com",
    )
    assert updated == (
        "HTTP_PORT=8080\n"
        "POSTGRES_DB=quizai\n"
        "PUBLIC_URL=https://added-tunnel.trycloudflare.com\n"
    )


def test_main_writes_env_and_leaves_other_values(tmp_path: Path, capsys) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# Баптау\n"
        "HTTP_PORT=8080\n"
        "PUBLIC_URL=\n"
        "POSTGRES_PASSWORD=do-not-leak-me\n",
        encoding="utf-8",
    )
    log = "INF | https://live-demo-99.trycloudflare.com |\n"

    rc = tunnel_url.main(log_source=log, env_path=env_file)
    captured = capsys.readouterr()

    assert rc == 0
    content = env_file.read_text(encoding="utf-8")
    assert "PUBLIC_URL=https://live-demo-99.trycloudflare.com" in content
    assert "POSTGRES_PASSWORD=do-not-leak-me" in content
    assert "HTTP_PORT=8080" in content
    assert "✓ PUBLIC_URL=https://live-demo-99.trycloudflare.com" in captured.out
    assert "do-not-leak-me" not in captured.out
    assert "do-not-leak-me" not in captured.err


def test_main_without_url_fails(tmp_path: Path, capsys) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("PUBLIC_URL=\n", encoding="utf-8")

    rc = tunnel_url.main(
        log_source="INF starting cloudflared https://api.trycloudflare.com",
        env_path=env_file,
    )
    captured = capsys.readouterr()

    assert rc == 1
    assert env_file.read_text(encoding="utf-8") == "PUBLIC_URL=\n"
    assert "табылмады" in captured.err
