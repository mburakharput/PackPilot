"""Pure local preference persistence helpers for the desktop launcher.

The calling UI retains ownership of its configuration path and error messages.
Secrets, signing keys and GitHub credentials are not stored here.
"""
import json
from pathlib import Path

from recovery_storage import write


def read_preferences(path):
    """Return a dictionary, or empty preferences for missing/malformed files."""
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_preferences(path, preferences):
    """Atomically save preferences using the established recovery storage."""
    write(path, preferences)
