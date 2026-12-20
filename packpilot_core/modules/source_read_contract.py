"""Source-neutral read states for file-backed application profiles.

These states describe evidence availability, *not* whether a product is valid.
An absent, unread, inaccessible or conflicting declaration must never become an
empty decoded manifest. The same status model applies to folder, ZIP, RAR,
and GitHub transports. Only the transport controls how bytes are obtained.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import PurePosixPath


class ReadStatus(str, Enum):
    AVAILABLE = 'available'
    NOT_FOUND = 'not_found'
    NOT_READ = 'not_read'
    READ_ERROR = 'read_error'
    CONFLICT = 'conflict'


class DeferredReadError(KeyError):
    """A known file was not read due to budget/scheduling limits."""


@dataclass(frozen=True)
class FileEvidence:
    path: str
    status: ReadStatus
    reason: str = ''


class TrackedManifestReader:
    """Record provenance without altering the existing pure manifest parsers.

    Existing readers may legitimately raise KeyError for absent files, or
    DeferredReadError for a known but deferred file. Consumers can continue
    using their ordinary read(path) API; no source type is exposed to parsers.
    """

    def __init__(self, paths, read):
        self.paths = frozenset(paths)
        self._read = read
        self.states = {}

    def __call__(self, path):
        if not isinstance(path, str) or PurePosixPath(path).is_absolute() or '..' in PurePosixPath(path).parts:
            raise ValueError('Unsafe evidence path')
        if path not in self.paths:
            self.states[path] = FileEvidence(path, ReadStatus.NOT_FOUND)
            raise KeyError(path)
        try:
            value = self._read(path)
        except DeferredReadError as exc:
            self.states[path] = FileEvidence(path, ReadStatus.NOT_READ, str(exc)[:160])
            raise
        except (KeyError, OSError, ValueError, UnicodeError, TypeError) as exc:
            self.states[path] = FileEvidence(path, ReadStatus.READ_ERROR, type(exc).__name__)
            raise
        self.states[path] = FileEvidence(path, ReadStatus.AVAILABLE)
        return value

    def summary(self):
        return {path: {'status': item.status.value, 'reason': item.reason}
                for path, item in sorted(self.states.items())}


def evidence_for_fields(profile):
    """Preserve existing resolver provenance in a consistent field-oriented map.

    Absence of a provenance path is reported as unknown rather than inventing
    which manifest supplied the value. Never label a guess 'verified'.
    """
    provenance = profile.get('_profile_provenance') or {}
    fields = ('name', 'version', 'publisher', 'app_id', 'icon', 'technology')
    result = {}
    for field in fields:
        value = profile.get(field)
        record = provenance.get(field) if isinstance(provenance, dict) else None
        source = ''
        if isinstance(record, str):
            source = record
        elif isinstance(record, dict):
            source = str(record.get('path') or record.get('source') or '')
        result[field] = {'value': value or '', 'path': source,
                         'status': ('resolved' if value else 'unknown'),
                         'verified': False}
    return result
