"""Copy a checked handoff into a fresh, private quarantine directory.

This is a local file-boundary helper, NOT authenticated transport or approval.
The input directory and expected digests are considered separately supplied.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import stat
import tempfile

from transfer_inbox import inspect_inbox, TransferInboxError

MAX_ARTIFACT_BYTES = 2 * 1024 * 1024 * 1024
MAX_REPORT_BYTES = 4 * 1024 * 1024
MAX_MANIFEST_BYTES = 16 * 1024


class TransferQuarantineError(ValueError):
    pass


def _copy_regular(src: Path, dst: Path, limit: int) -> str:
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    fd = os.open(src, flags)
    digest = hashlib.sha256()
    try:
        with os.fdopen(fd, 'rb') as reader:
            fd = -1
            mode = os.fstat(reader.fileno()).st_mode
            if not stat.S_ISREG(mode):
                raise TransferQuarantineError('Kaynak normal dosya değil')
            with dst.open('xb') as writer:
                copied = 0
                while True:
                    chunk = reader.read(min(1024 * 1024, limit + 1 - copied))
                    if not chunk:
                        break
                    copied += len(chunk)
                    if copied > limit:
                        raise TransferQuarantineError('Aktarım boyut sınırı aşıldı')
                    digest.update(chunk)
                    writer.write(chunk)
                writer.flush()
                os.fsync(writer.fileno())
    finally:
        if fd >= 0:
            os.close(fd)
    return digest.hexdigest()


def quarantine_transfer(*, inbox: str | Path, quarantine_parent: str | Path,
                        app: str, commit: str, run_id: int,
                        trusted_report_sha256: str,
                        trusted_artifact_sha256: str, min_tests: int = 1) -> dict:
    """Copy to an exclusive directory, then re-check copied bytes.

    The destination must be a pre-existing, non-symlink directory controlled
    by the receiver; never place it under the untrusted inbox.
    """
    source, parent = Path(inbox), Path(quarantine_parent)
    try:
        if (parent.is_symlink() or not parent.is_dir() or source.is_symlink()
                or not source.is_dir()):
            raise TransferQuarantineError('Kaynak veya hedef klasör geçersiz')
        if parent.resolve() == source.resolve() or source.resolve() in parent.resolve().parents or parent.resolve() in source.resolve().parents:
            raise TransferQuarantineError('Karantina kaynaktan ayrı olmalı')
        inspect_inbox(folder=source, app=app, commit=commit, run_id=run_id,
                      trusted_report_sha256=trusted_report_sha256,
                      trusted_artifact_sha256=trusted_artifact_sha256,
                      min_tests=min_tests)
        with os.scandir(source) as items:
            names = [item.name for item in items]
        report = next(name for name in names if name.lower().endswith('.xml'))
        artifact = next(name for name in names if name.lower().endswith(('.exe', '.zip')))
        staging = Path(tempfile.mkdtemp(prefix='pm-quarantine-', dir=parent))
        try:
            os.chmod(staging, 0o700)
            for name, limit, expected in (
                ('transfer.json', MAX_MANIFEST_BYTES, None),
                (report, MAX_REPORT_BYTES, trusted_report_sha256),
                (artifact, MAX_ARTIFACT_BYTES, trusted_artifact_sha256),
            ):
                actual = _copy_regular(source / name, staging / name, limit)
                if expected is not None and actual != expected:
                    raise TransferQuarantineError('Kopyalanan dosyanın özeti uyuşmuyor')
                os.chmod(staging / name, 0o600)
            result = inspect_inbox(folder=staging, app=app, commit=commit,
                                  run_id=run_id,
                                  trusted_report_sha256=trusted_report_sha256,
                                  trusted_artifact_sha256=trusted_artifact_sha256,
                                  min_tests=min_tests)
            return {**result, 'quarantine_folder': str(staging),
                    'quarantined': True, 'trusted_transport_verified': False,
                    'signing_allowed': False, 'release_eligible': False}
        except Exception:
            shutil.rmtree(staging)
            raise
    except (OSError, TransferInboxError) as exc:
        raise TransferQuarantineError('Aktarım güvenli karantinaya alınamadı') from exc
