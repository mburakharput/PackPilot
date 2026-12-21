"""Pure preparation of PackPilot worker child-process launch arguments.

This module intentionally owns no Qt objects, subprocess lifetime, cancellation,
or publication decisions. The PackageWorker remains the sole owner of its process.
"""
import os
import subprocess
from pathlib import Path

from frozen_cli import adapt_child_command
from process_tree import popen_group_options


def prepare_worker_launch(command, extra_env, *, root, frozen, executable):
    """Return (command, environment, Popen group options) without starting anything.

    Preserve the exact launch contract formerly embedded in main.PackageWorker:
    the worker uses UTF-8 unbuffered output and an owned child process group.
    """
    environment = {**os.environ, **(extra_env or {})}
    environment['PYTHONIOENCODING'] = 'utf-8'
    environment['PYTHONUTF8'] = '1'
    environment['PYTHONUNBUFFERED'] = '1'
    options = popen_group_options()
    if os.name == 'nt':
        options['creationflags'] = options.get('creationflags', 0) | subprocess.CREATE_NO_WINDOW
    child_command = adapt_child_command(
        command, frozen=frozen, executable=executable, root=Path(root))
    return child_command, environment, options
