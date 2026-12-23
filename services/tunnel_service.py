"""Automatic Cloudflare Quick Tunnel manager for local/dev Mini App HTTPS."""
from __future__ import annotations

import asyncio
import logging
import re
import shutil
from pathlib import Path
from typing import Optional

from config import BASE_DIR

logger = logging.getLogger(__name__)

EPHEMERAL_DOMAINS = (
    "trycloudflare.com",
    "lhr.life",
    "serveousercontent.com",
    "ngrok-free.app",
    "ngrok.io",
)

TRYCLOUDFLARE_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def is_ephemeral_or_empty_url(url: str) -> bool:
    cleaned = (url or "").strip().lower()
    if not cleaned:
        return True
    return any(domain in cleaned for domain in EPHEMERAL_DOMAINS)


def find_cloudflared_binary() -> Optional[str]:
    local_bin = BASE_DIR / ".venv" / "Scripts" / "cloudflared.exe"
    if local_bin.exists():
        return str(local_bin)
    return shutil.which("cloudflared")


def update_env_mini_app_url(new_url: str, env_path: Optional[Path] = None) -> None:
    target = env_path or (BASE_DIR / ".env")
    if not target.exists():
        return
    lines = target.read_text(encoding="utf-8").splitlines()
    replaced = False
    out: list[str] = []
    for line in lines:
        if line.startswith("MINI_APP_URL="):
            out.append(f"MINI_APP_URL={new_url}")
            replaced = True
        else:
            out.append(line)
    if not replaced:
        out.append(f"MINI_APP_URL={new_url}")
    target.write_text("\n".join(out) + "\n", encoding="utf-8")


async def start_auto_tunnel(port: int, timeout_seconds: float = 20.0) -> tuple[Optional[asyncio.subprocess.Process], Optional[str]]:
    """
    Start cloudflared quick tunnel for local port and return (process, https_miniapp_url).
    Returns (None, None) if cloudflared is not installed or fails to allocate a URL.
    """
    binary = find_cloudflared_binary()
    if not binary:
        logger.info("cloudflared topilmadi; MINI_APP_URL .env dan olinadi.")
        return None, None

    proc = await asyncio.create_subprocess_exec(
        binary,
        "tunnel",
        "--url",
        f"http://127.0.0.1:{port}",
        "--no-autoupdate",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )

    found_url: Optional[str] = None
    deadline = asyncio.get_event_loop().time() + timeout_seconds

    while asyncio.get_event_loop().time() < deadline:
        if proc.returncode is not None:
            break
        remaining = max(0.1, deadline - asyncio.get_event_loop().time())
        try:
            line_bytes = await asyncio.wait_for(proc.stdout.readline(), timeout=remaining)
        except asyncio.TimeoutError:
            break
        if not line_bytes:
            break
        line = line_bytes.decode("utf-8", errors="ignore")
        match = TRYCLOUDFLARE_RE.search(line)
        if match:
            found_url = f"{match.group(0)}/miniapp/"
            break

    if found_url:
        update_env_mini_app_url(found_url)
        logger.info("Auto HTTPS tunnel tayyor: %s", found_url)
        return proc, found_url

    logger.warning("cloudflared URL olishga ulgurmadi; tunnel to'xtatilmoqda.")
    try:
        proc.terminate()
    except ProcessLookupError:
        pass
    return None, None
