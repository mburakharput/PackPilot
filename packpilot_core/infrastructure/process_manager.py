"""Typed infrastructure facade over process_tree and windows_file_locks."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from process_tree import run_owned_command, run_owned_command_streaming


def run_tracked_command(
    command: list[str],
    *,
    cwd: str | Path,
    env: dict[str, str] | None = None,
    timeout: int = 3600,
    cancelled=None,
    on_line=None,
    check: bool = True,
) -> Any:
    """Execute a command inside PackPilot's tracked process tree."""
    if on_line is not None:
        return run_owned_command_streaming(
            command, cwd=cwd, env=env, timeout=timeout,
            cancelled=cancelled, on_line=on_line, check=check,
        )
    return run_owned_command(
        command, cwd=cwd, env=env, timeout=timeout,
        cancelled=cancelled, check=check,
    )
