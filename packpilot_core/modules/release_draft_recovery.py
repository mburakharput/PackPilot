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



def matching_pending_drafts(config, app, remote_draft):
    """Find exact cached universal draft candidates, not publication authority.

    The preparation flow re-inspects the actual Setup and matches its target,
    digest and trust before presenting any publication action.
    """
    import re
    from pending_release import candidates, draft_key
    if not app or remote_draft.get('draft') is not True or type(remote_draft.get('id')) is not int:
        return []
    repo, tag, version = (remote_draft.get(k) for k in ('repository', 'tag', 'version'))
    if not all(isinstance(v, str) and v for v in (repo, tag, version)):
        return []
    links = config.get('release_draft_links', {})
    if not isinstance(links, dict):
        return []
    matches = []
    for item in candidates(config):
        digest = item['sha256']
        if item['app'] != app or not re.fullmatch(r'[0-9a-f]{64}', digest):
            continue
        link = links.get(draft_key(app, digest), links.get(app, {}))
        if not isinstance(link, dict) or (link.get('sha256'), link.get('repository'), link.get('tag')) != (digest, repo, tag):
            continue
        approval = link.get('approval_text')
        if not isinstance(approval, str) or not re.fullmatch(re.escape(f'PUBLISH {repo} {tag} ') + r'[0-9a-f]{64}', approval):
            continue
        matches.append({**item, 'automatic': False, 'selected_draft': {
            'repository': repo, 'tag': tag, 'version': version, 'approval_text': approval}})
    return matches
