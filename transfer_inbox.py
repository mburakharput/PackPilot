"""Offline, fail-closed intake for an untrusted build handoff directory.

The inbox is copied to an independently controlled machine *outside* this
module. Neither its manifest nor its checksums establish trusted provenance.
"""
from __future__ import annotations

import os
from pathlib import Path

from github_sync import REPOSITORIES
from report_transfer import ReportTransferError, receive_transfer


class TransferInboxError(ReportTransferError):
    pass


def inspect_inbox(*, folder: str | Path, app: str, commit: str, run_id: int,
                  trusted_report_sha256: str, trusted_artifact_sha256: str,
                  min_tests: int = 1) -> dict:
    """Read an exactly-three-file inbox, without extracting or executing it.

    The trusted digests and expected identity must come through a separate,
    authenticated channel, not from any file inside ``folder``.
    """
    root = Path(folder)
    if root.is_symlink() or not root.is_dir():
        raise TransferInboxError('Aktarım klasörü geçersiz')
    if app not in REPOSITORIES or not isinstance(commit, str) or type(run_id) is not int:
        raise TransferInboxError('Beklenen derleme kimliği geçersiz')
    try:
        with os.scandir(root) as entries:
            members = list(entries)
    except OSError as exc:
        raise TransferInboxError('Aktarım klasörü okunamadı') from exc
    if len(members) != 3 or any(not m.is_file(follow_symlinks=False) for m in members):
        raise TransferInboxError('Aktarım klasöründe beklenmeyen dosya veya bağlantı var')
    names = {m.name for m in members}
    if len({n.casefold() for n in names}) != 3 or 'transfer.json' not in names:
        raise TransferInboxError('Aktarım dosyaları geçersiz')
    reports = [n for n in names if n.lower().endswith('.xml')]
    artifacts = [n for n in names if n.lower().endswith(('.zip', '.exe'))]
    if len(reports) != 1 or len(artifacts) != 1:
        raise TransferInboxError('Tek rapor ve tek paket gerekli')
    manifest = root / 'transfer.json'
    try:
        result = receive_transfer(manifest_path=manifest, report_path=root / reports[0],
                                  artifact_path=root / artifacts[0],
                                  trusted_report_sha256=trusted_report_sha256,
                                  trusted_artifact_sha256=trusted_artifact_sha256,
                                  min_tests=min_tests)
    except ReportTransferError as exc:
        raise TransferInboxError(str(exc)) from exc
    if (result['app'] != app or result['commit'] != commit
            or result['run_id'] != run_id):
        raise TransferInboxError('Beklenen GitHub işlemi ile aktarım eşleşmiyor')
    return {**result, 'inbox_inspected': True,
            'trusted_transport_verified': False,
            'attestation_issued': False}
