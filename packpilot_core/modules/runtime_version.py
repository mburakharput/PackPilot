"""Observed installed runtime version (not an untrusted advertised version)."""
from pathlib import Path
import sys


def installed_runtime_version(root):
    """Only frozen bootstrap may set an externally signed code version."""
    if getattr(sys, 'frozen', False):
        verified = getattr(sys, '_packpilot_verified_code_version', None)
        if verified is not None:
            return verified
    base = Path(root)
    candidate = base / 'metadata' / 'VERSION.txt'
    return (candidate if candidate.is_file() else base / 'VERSION.txt').read_text(encoding='utf-8').strip()
