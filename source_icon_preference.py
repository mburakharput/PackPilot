"""Persist only a user selected source-relative icon path, never image bytes or trust.

The path is rechecked against a fresh source inventory before each use.
"""
import hashlib
import json
from pathlib import PurePosixPath

KEY = 'source_icon_preferences'


def preference_key(context, component):
    if not isinstance(context, (tuple, list)) or len(context) != 3:
        raise ValueError('Kaynak kimliği eksik.')
    data = json.dumps([*context, component], ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def chosen_icon(config, context, component, snapshot, session_selection=None):
    from source_logo_selection import reconcile_icon_choice
    key = (context, component)
    if (session_selection and session_selection[0] == key
            and reconcile_icon_choice(snapshot, session_selection[1])):
        return session_selection[1]
    prefs = config.get(KEY, {}) if isinstance(config, dict) else {}
    value = prefs.get(preference_key(context, component)) if isinstance(prefs, dict) else None
    return reconcile_icon_choice(snapshot, value)


def save_icon(config, context, component, snapshot, candidate):
    from source_logo_selection import reconcile_icon_choice
    if candidate is not None and reconcile_icon_choice(snapshot, candidate) != candidate:
        raise ValueError('Simge güncel kaynak envanterinde doğrulanamadı.')
    if not isinstance(config, dict):
        raise ValueError('Uygulama ayarları geçersiz.')
    prefs = config.get(KEY)
    prefs = dict(prefs) if isinstance(prefs, dict) else {}
    key = preference_key(context, component)
    if candidate is None:
        prefs.pop(key, None)
    else:
        prefs[key] = candidate
    # Bounded preferences, no repository asset or trusted signature is stored.
    if len(prefs) > 100:
        prefs = dict(list(prefs.items())[-100:])
    config[KEY] = prefs


def build_icon_path(config, context, component, snapshot, session_selection):
    """Return only a path to a currently inventoried build-compatible asset."""
    icon = chosen_icon(config, context, component, snapshot, session_selection)
    if icon is None:
        return None
    if PurePosixPath(icon).suffix.lower() not in {'.ico', '.png', '.svg'}:
        raise ValueError('Seçilen simge Windows EXE için ICO, PNG veya SVG olmalı.')
    return icon
