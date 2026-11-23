"""Read-only, source-independent discovery of resumable GitHub drafts.

A remote draft is never authorization to publish. Its owned local job is
rechecked by the release handler after an explicit user confirmation.
"""
from pathlib import Path


def matching_remote_releases(version, remote_records):
    """Find published and draft releases for the exact requested version."""
    if not version:
        return []
    return [record for record in remote_records if record.get('version') == version]


def resumable_drafts(app, version, remote_records, jobs_dir, *, read_state=None):
    """Filter to unique drafts for the selected app/version and recorded job."""
    from release_center_jobs import list_managed_jobs
    from release_draft_recovery import matching_jobs
    from common_job_workspace import state
    if not app or not version:
        return []
    jobs = list_managed_jobs(jobs_dir, app)
    results = []
    for item in remote_records:
        if not item.get('draft') or item.get('version') != version:
            continue
        matches = matching_jobs(jobs, item, read_state or state)
        results.append((item, matches))
    return results


try:
    from PySide6.QtCore import QThread, Signal
except ImportError:  # Permit pure helper tests on non-Qt systems.
    QThread = object
    Signal = None


if Signal is not None:
    class DraftResumeWorker(QThread):
        completed = Signal(str, str, object, object, str)

        def __init__(self, app, version, root, parent=None):
            super().__init__(parent)
            self.app, self.version, self.root = app, version, Path(root)

        def run(self):
            try:
                from release_center_versions import list_versions
                records = list_versions(self.app)
                candidates = resumable_drafts(self.app, self.version, records,
                                               self.root / 'Jobs')
                releases = matching_remote_releases(self.version, records)
                self.completed.emit(self.app, self.version, releases, candidates, '')
            except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
                self.completed.emit(self.app, self.version, [], [], str(exc)[:450])
