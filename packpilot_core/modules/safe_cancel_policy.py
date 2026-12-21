"""Fail-closed cancellation policy for diagnostic-only child commands.

Builds, GitHub sync, installs, signing, artifact writes and releases must never
be interrupted through the generic Stop button.
"""
from pathlib import Path
from path_safety import resolve_existing

SAFE_SCRIPTS = frozenset({
    'tool_check.py',
    'runner_status.py',
    'runner_preflight.py',
    'runner_workflow_check.py',
    'runner_workflow_policy.py',
})


def can_cancel(command, root):
    """Only known Python diagnostic scripts within the app source directory."""
    if not isinstance(command, (list, tuple)) or len(command) < 2:
        return False
    try:
        executable = Path(str(command[0])).name.lower()
        raw_script = Path(str(command[1]))
        if any(p.is_symlink() or p.is_junction() for p in (raw_script, *raw_script.parents)):
            return False
        script = resolve_existing(raw_script)
        base = resolve_existing(root)
    except (OSError, ValueError, TypeError):
        return False
    if executable not in {'python.exe', 'pythonw.exe', 'python', 'python3', 'python3.exe'}:
        return False
    allowed_parents = {base, base / 'src' / 'packaging', base / 'src' / 'runner'}
    return script.parent in allowed_parents and script.name in SAFE_SCRIPTS
