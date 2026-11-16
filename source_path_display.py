"""Presentation-only formatting for user-selected local source paths.

Never use this display string as an input to validation/build routines: it
contains both a friendly name and a full path by design.
"""
from pathlib import Path

SOURCE_PLACEHOLDER = 'Kaynak dosyası seç…'


def format_source_selection(path: str | Path | None) -> str:
    """Show source name and absolute location, or the empty placeholder state."""
    if not path:
        return ''
    raw = str(path)
    selected = Path(raw)
    name = selected.name or raw
    return f'{name} — {raw}'
