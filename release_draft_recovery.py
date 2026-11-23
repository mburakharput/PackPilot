"""Strictly match a selected remote draft to an existing local managed release job.

A GitHub listing is never proof that release artifacts are safe to publish.
"""


def matching_jobs(jobs, remote_draft, read_state):
    """Return candidate paths with matching, recorded draft plans (no side effects)."""
    if not remote_draft.get('draft') or type(remote_draft.get('id')) is not int:
        return []
    matches = []
    for job in jobs:
        if job.get('version') != remote_draft.get('version'):
            continue
        try:
            saved = read_state(job['path'])['steps'].get('draft')
            if not isinstance(saved, dict):
                continue
            plan = saved.get('plan')
            if not isinstance(plan, dict):
                continue
            if (plan.get('app') != job.get('app') or
                    plan.get('repository') != remote_draft.get('repository') or
                    plan.get('tag') != remote_draft.get('tag')):
                continue
            verification = saved.get('verification')
            if not isinstance(verification, dict):
                continue
            # Local receipt and remote assets will be reverified by the release
            # handler; this filter only determines which job may be proposed.
            matches.append(job['path'])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return matches
