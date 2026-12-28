"""Small, read-only Agent Reach adapter for SkachatQr's /search command."""

from __future__ import annotations

import concurrent.futures
import json
import os
import shutil
import subprocess
from typing import Any

CHANNELS = ("web", "youtube", "github")
COMMAND_TIMEOUT = 32


def _search_channel(channel: str, query: str) -> tuple[list[dict[str, Any]], str | None]:
    executable = shutil.which("agent-reach")
    if not executable:
        return [], "not_installed"

    try:
        completed = subprocess.run(
            [
                executable, channel, "search", query,
                "--limit", "2", "--timeout", "25",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=COMMAND_TIMEOUT,
            check=False,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
    except subprocess.TimeoutExpired:
        return [], "timeout"
    except OSError:
        return [], "unavailable"

    try:
        payload = json.loads(completed.stdout.strip())
    except (json.JSONDecodeError, TypeError):
        return [], "invalid_response"

    if not payload.get("ok"):
        error = payload.get("error") or {}
        return [], str(error.get("code") or "search_failed")

    items = payload.get("items")
    if not isinstance(items, list):
        return [], "invalid_response"

    results: list[dict[str, Any]] = []
    for item in items[:2]:
        if not isinstance(item, dict):
            continue
        url = item.get("url")
        if not isinstance(url, str) or not url.startswith(("https://", "http://")):
            url = None
        results.append({
            "source": channel,
            "title": str(item.get("title") or channel.title())[:180],
            "url": url,
            "text": str(item.get("text") or item.get("author") or "")[:260],
        })
    return results, None


def search_agent_reach(query: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Search only public web, YouTube and GitHub sources; never performs write actions."""
    query = " ".join(str(query).split())[:250]
    if not query:
        return [], ["empty_query"]

    results: list[dict[str, Any]] = []
    errors: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(CHANNELS)) as pool:
        futures = {
            pool.submit(_search_channel, channel, query): channel
            for channel in CHANNELS
        }
        for future in concurrent.futures.as_completed(futures):
            channel = futures[future]
            try:
                items, error = future.result()
            except Exception:
                items, error = [], "search_failed"
            results.extend(items)
            if error:
                errors.append(channel)

    # Keep the response compact and deterministic by source order.
    order = {name: index for index, name in enumerate(CHANNELS)}
    results.sort(key=lambda item: order.get(item["source"], len(order)))
    return results[:6], errors
