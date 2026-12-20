"""Offline-first application catalog refresh policy.

Saved applications appear immediately. A successful asynchronous discovery may
update them; a network failure or window shutdown must not empty that catalog.
"""

def should_apply_discovery(*, error='', shutting_down=False):
    return not shutting_down and not error


def changed_project_ids(before, after):
    """Compare visible registered identities, not the remote repository count."""
    return set(before) != set(after)


def changed_project_catalog(before, after):
    """Kind/name changes must refresh all shared menus, even if IDs are unchanged."""
    def signature(records):
        return {(p['id'], p.get('kind'), p.get('name'), p.get('enabled'))
                for p in records if p.get('enabled')}
    return signature(before) != signature(after)
