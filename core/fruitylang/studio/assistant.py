"""Natural language in the Studio: ask your local Claude Code session to change the FL project.

Runs ``claude -p`` (Claude Code, signed in as the user) with FruityLang's MCP server and only
FruityLang's tools allowed, so it can read and change the open FL project but nothing else.
No API key lives in FruityLang.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from fruitylang.paths import fruity_home

TIMEOUT = 240
SYSTEM = (
    "You are FruityLang's assistant inside FruityLang Studio. You change the FL Studio project "
    "that is open right now using only the fruitylang tools. Be decisive: make the change, then "
    "say in one or two short sentences what you did. Read state before editing it."
)


def claude_cli() -> str | None:
    return shutil.which("claude")


def mcp_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "mcp"]
    return [sys.executable, "-m", "fruitylang.launcher", "mcp"]


def mcp_config() -> Path:
    cmd = mcp_command()
    cfg = {"mcpServers": {"fruitylang": {"command": cmd[0], "args": cmd[1:]}}}
    path = fruity_home() / "run" / "mcp.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


def ask(prompt: str) -> dict[str, Any]:
    exe = claude_cli()
    if exe is None:
        raise FileNotFoundError(
            "Claude Code isn't installed (no `claude` on PATH). Install it from "
            "https://claude.com/claude-code and sign in, then try again."
        )
    cmd = [
        exe,
        "-p",
        prompt,
        "--mcp-config",
        str(mcp_config()),
        "--strict-mcp-config",
        "--allowedTools",
        "mcp__fruitylang",
        "--append-system-prompt",
        SYSTEM,
        "--output-format",
        "json",
    ]
    done = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=TIMEOUT,
        cwd=str(fruity_home()),
        check=False,
        creationflags=0x08000000 if sys.platform == "win32" else 0,  # CREATE_NO_WINDOW
    )
    try:
        out = json.loads(done.stdout)
    except ValueError:
        raise ValueError(
            (done.stderr or done.stdout or "Claude Code gave no answer").strip()[:400]
        ) from None
    if out.get("is_error"):
        raise ValueError(str(out.get("result") or "Claude Code reported an error")[:400])
    return {
        "reply": out.get("result", ""),
        "cost_usd": out.get("total_cost_usd"),
        "turns": out.get("num_turns"),
    }
