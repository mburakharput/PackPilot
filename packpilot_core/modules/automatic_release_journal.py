"""Pure, presentation-only continuity for automatic build → draft → publish.

This module does not authorize, launch, or verify release operations.  A
completed step can only be retained from a previously completed journal; a
waiting confirmation is never a completed step.
"""


def completed_prefix(stages):
    """Keep only trustworthy, finished stages of the successful prior job."""
    return tuple(str(stage['title']) for stage in stages
                 if stage.get('status') == 'Tamamlandı'
                 and isinstance(stage.get('title'), str) and stage['title'])


def compose(current, prefix=(), *, waiting=None):
    """Render earlier completed steps alongside this job's actual live stages."""
    rows = [{'number': i, 'title': title, 'status': 'Tamamlandı'}
            for i, title in enumerate(prefix, 1)]
    for stage in current:
        rows.append({'number': len(rows) + 1,
                     'title': stage['title'], 'status': stage['status']})
    if waiting is not None:
        title, status = waiting
        rows.append({'number': len(rows) + 1, 'title': title, 'status': status})
    return rows


from core_workflow_evidence import matching_release_receipt as matching_universal_receipt


def verified_universal_stage(messages, *, app, version, draft, target=None, require_target=False):
    return matching_universal_receipt(messages, app=app, version=version,
                                      draft=draft, target=target,
                                      require_target=require_target) is not None
