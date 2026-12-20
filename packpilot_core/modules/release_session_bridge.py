"""Safely hand a validated managed job to release controls (no publishing side effects)."""
from pathlib import Path
from common_job_workspace import validate


def adopt_job(session, candidate, app):
    """Return a new session for an owned job of the selected application.

    A different job or application invalidates previously chosen signing trust.
    """
    path, _ = validate(candidate, app=app)
    normalized = str(path)
    if session.get('app') == app and session.get('job') == normalized:
        return dict(session)
    return {'app': app, 'job': normalized, 'trusted_key': None}


def job_from_worker_line(line):
    prefix = 'JOB_CREATED='
    return line[len(prefix):].strip() if line.startswith(prefix) else None
