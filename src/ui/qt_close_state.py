"""Read-only inventory of work that prevents PackPilot's Qt window from closing.

Shared by the production close path and Qt teardown tests. No Qt imports, no
cancellation, no waiting: an inspection never changes a running operation.
"""

_WINDOW_WORKERS = ('login_thread', 'github_check_thread', '_settings_release_worker',
                   '_engineering_task_worker')
_RELEASE_WORKERS = (
    '_repository_worker', '_preview_worker', '_version_worker', '_artifact_worker',
    '_source_profile_worker', '_private_repo_check_worker', '_source_pr_list_worker',
    '_security_audit_worker',
)


def active_close_blockers(window, *, include_operation=True, include_inspections=True):
    """Report active background work using exactly the closeEvent worker roots."""
    blockers = []
    lock = getattr(window, '_inspection_threads_lock', None)
    inspections = getattr(window, '_inspection_threads', ())
    if lock is not None:
        with lock:
            running_inspections = sum(1 for worker in tuple(inspections) if worker.is_alive())
    else:
        running_inspections = sum(1 for worker in tuple(inspections) if worker.is_alive())
    if include_inspections and running_inspections:
        blockers.append(f'source-inspection({running_inspections})')

    roots = (
        ('window', window, _WINDOW_WORKERS),
        ('release', getattr(window, 'release_center_panel', None), _RELEASE_WORKERS),
        ('update', getattr(window, 'app_update_panel', None), ('worker',)),
        ('recovery', getattr(window, 'recovery_panel', None), ('_github_worker',)),
        ('queue', getattr(window, '_queue_dialog', None), ('_thread',)),
        ('windows-test', getattr(window, '_windows_test_dialog', None), ('worker',)),
    )
    for label, root, names in roots:
        if root is None:
            continue
        for name in names:
            worker = getattr(root, name, None)
            try:
                if worker is not None and worker.isRunning():
                    blockers.append(f'{label}.{name}')
            except RuntimeError:
                # A Qt wrapper can outlive its deleted C++ object.
                continue

    recovery = getattr(window, 'recovery_panel', None)
    for worker_group in ('_logo_workers', '_source_workers'):
        for idx, worker in enumerate(getattr(recovery, worker_group, ()) if recovery else ()):
            try:
                if worker is not None and worker.isRunning():
                    blockers.append(f'recovery.{worker_group}[{idx}]')
            except RuntimeError:
                continue

    if include_operation:
        worker = getattr(window, 'thread', None)
        try:
            if worker is not None and worker.isRunning():
                blockers.append('window.thread')
        except RuntimeError:
            pass
    return blockers
