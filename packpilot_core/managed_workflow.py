"""Pure managed-job stage policies. Local observations grant no execution rights."""

STAGES = ('source', 'test', 'build', 'sign', 'draft', 'publish', 'remote_verify')
LOCAL_STAGES = ('source', 'test', 'build', 'sign')


def validate_steps(steps):
    if (not isinstance(steps, dict) or any(stage not in STAGES
            or not isinstance(evidence, dict) or not evidence
            for stage, evidence in steps.items())):
        raise ValueError('İş aşama kaydı geçersiz')
    return steps


def invalidate_from(steps, stage):
    validate_steps(steps)
    if stage not in STAGES:
        raise ValueError('İş aşaması geçersiz')
    return {key: steps[key] for key in STAGES[:STAGES.index(stage)] if key in steps}


def recovery_plan(report, *, locked=False):
    """Suggest only a next review, from independently rechecked evidence.

    A gap in the verified prefix is not filled by later records. Remote state
    must be reconciled before retry, even if local checks fail.
    """
    if not isinstance(report, dict):
        raise ValueError('İş inceleme raporu geçersiz')
    recorded = report.get('recorded_steps', ())
    verified = report.get('verified_steps', ())
    for sequence in (recorded, verified):
        if (not isinstance(sequence, (list, tuple)) or
                any(not isinstance(s, str) or s not in STAGES for s in sequence)
                or len(set(sequence)) != len(sequence)):
            raise ValueError('İş inceleme aşamaları geçersiz')
    if not set(verified).issubset(recorded):
        raise ValueError('Doğrulanmış aşama iş kaydında bulunamadı')
    prefix = []
    for stage in LOCAL_STAGES:
        if stage not in verified:
            break
        prefix.append(stage)
    remote = (report.get('remote_verification_required') is True or
              any(stage in recorded for stage in STAGES[4:]))
    if locked:
        next_action = 'operation-review'
    elif remote:
        next_action = 'remote-review'
    elif report.get('app') == 'generic-project' and len(prefix) >= 3:
        next_action = 'candidate-review'
    elif len(prefix) < len(LOCAL_STAGES):
        next_action = LOCAL_STAGES[len(prefix)]
    else:
        next_action = 'draft-review'
    stages = {}
    gap = False
    for stage in LOCAL_STAGES:
        if stage in prefix and not gap:
            stages[stage] = 'verified'
        else:
            gap = True
            stages[stage] = 'stale' if stage in recorded else 'missing'
    for stage in STAGES[4:]:
        if stage in recorded:
            stages[stage] = 'remote-review-required'
    rerun_from = next((s for s in LOCAL_STAGES if stages[s] != 'verified'), None)
    return {'verified_prefix': prefix, 'next_action': next_action,
            'stages': stages, 'reusable_stages': list(prefix), 'rerun_from': rerun_from,
            'stale_stages': [s for s, v in stages.items() if v == 'stale'],
            'remote_review_required': remote, 'operation_review_required': bool(locked),
            'execution_authorized': False, 'publication_authorized': False}
