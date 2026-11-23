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


def verified_universal_stage(messages, *, app, version, draft, target=None):
    """Only a matching backend success receipt may extend the finished prefix."""
    import json
    for line in reversed(messages):
        if not line.startswith('UNIVERSAL_RELEASE_VERIFIED='):
            continue
        try:
            receipt = json.loads(line.split('=', 1)[1])
        except (TypeError, ValueError):
            return False
        return (isinstance(receipt, dict) and receipt.get('verified') is True
                and receipt.get('draft') is draft
                and (receipt.get('app'), receipt.get('version')) == (app, version)
                and (target is None or
                     (receipt.get('repository'), receipt.get('tag')) == tuple(target)))
    return False
