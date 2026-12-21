"""Qt-free Expert source profile snapshots and editable field composition.

Read-only inspected facts remain separate from user-approved package identity.
This module does not grant build, test, signing, or release evidence.
"""

from expert_project_profile import FIELD_NAMES, merge_edits
from rich_project_identity import normalize_preview


def pending_profile(edits):
    """Show saved editable hints while asynchronously inspecting a new source.

    Never reuse a saved release target as a source version.
    """
    return merge_edits({key: '' for key in FIELD_NAMES},
                       {key: value for key, value in edits.items() if key != 'version'})


def inspected_profile(detected, context, edits, saved_identity):
    """Return (normalized read-only source facts, visible configuration values).

    Only name/publisher may be rehydrated from approved package preferences;
    they must not override explicit edits. Source version always comes from
    inspection, never from edits or the selected package target.
    """
    detected = normalize_preview(detected, context[0], context[1], context[2])
    edits = {key: value for key, value in edits.items() if key != 'version'}
    values = merge_edits(detected, edits)
    values['version'] = detected.get('version', '')
    if isinstance(saved_identity, dict):
        for identity_key in ('name', 'publisher'):
            value = saved_identity.get(identity_key)
            if identity_key not in edits and isinstance(value, str) and value.strip():
                values[identity_key] = value.strip()
    return detected, values
