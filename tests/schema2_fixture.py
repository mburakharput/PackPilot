"""Synthetic unsigned schema=2 receipt for offline managed-job tests.

Never used in production and never grants signing or publication authority.
"""
from build_receipt import sha256
from receipt_store import store


def store_windows_candidate(artifact, app, version, *, commit=None):
    name = artifact.name
    marker = f'-{version}-Setup-'
    if marker not in name:
        raise ValueError('Synthetic package identity does not match its version')
    display, architecture_ext = name.split(marker, 1)
    architecture = architecture_ext.removesuffix('.exe')
    if architecture not in ('x86', 'x64', 'arm64', 'any') or not name.endswith('.exe'):
        raise ValueError('Synthetic package architecture invalid')
    data = {'schema': 2, 'artifact': name, 'sha256': sha256(artifact),
            'version': version, 'delivery': {'app_id': app, 'name': display,
                        'version': version, 'format': 'setup',
                        'architecture': architecture}}
    if commit is not None:
        data['source_commit'] = commit
    store(artifact, data)
    return data
