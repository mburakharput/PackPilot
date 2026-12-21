"""Pure state transitions for PackPilot's automatic packaging workflow.

No Qt, filesystem, subprocess or publication side effects. The GUI retains
ownership of source validation, approval, command execution and job receipts.
"""


from core_workflow_evidence import TestState, bound_test_state

def new_automatic_plan(context, *, release, target_version='', setup=False,
                       reuse_test=False, remembered_target=None):
    """Create the current source-bound workflow plan, without authorizing it."""
    plan = {
        'context': context, 'phase': 'source', 'release': release,
        'version': target_version, 'setup': setup, 'reuse_test': reuse_test,
    }
    if not target_version and remembered_target and remembered_target[0] == context:
        plan['version'] = remembered_target[1]
    return plan


def saved_automatic_plan(pending):
    """Produce the backwards-compatible user preference record."""
    saved = {key: pending[key] for key in ('version', 'release', 'setup')}
    saved['context'] = list(pending['context'])
    return saved


def pending_source_matches(saved, context):
    """A stored plan can resume only for the presently selected source."""
    return isinstance(saved, dict) and saved.get('context') == list(context)


def source_phase_matches(pending, context):
    """Ignore stale source inspection completions from previous selections."""
    return (isinstance(pending, dict) and pending.get('phase') == 'source'
            and pending.get('context') == context)


def matching_test_evidence(pending, context, commit, last_test):
    """Only a test receipt for this exact source and commit permits a build.

    A compiled-test-required marker is accepted only as the previous GUI
    contract intended; actual backend evidence gates still run independently.
    """
    return (isinstance(pending, dict) and pending.get('context') == context
            and bound_test_state(last_test, context, commit) in
            (TestState.PASSED, TestState.DEFERRED))


def can_reuse_verified_test(pending, context, commit, last_test, *,
                            local_fingerprint_now=None, local_fingerprint_verified=None):
    """Reuse only explicitly requested, already verified test evidence.

    GitHub proof is bound to the exact inspected commit. Local proof requires
    the current bounded source fingerprint to still match the inspected tree.
    This only controls a test retry, not build/sign/publication authorisation.
    """
    if not isinstance(pending, dict) or not pending.get('reuse_test'):
        return False
    if not matching_test_evidence(pending, context, commit, last_test):
        return False
    # A deferred compiled-test marker is NOT a successful test receipt.
    if bound_test_state(last_test, context, commit) is not TestState.PASSED:
        return False
    if len(context) < 3:
        return False
    if context[1] == 'github':
        import re
        return bool(isinstance(commit, str) and re.fullmatch(r'[0-9a-f]{40}', commit))
    if context[1] == 'computer':
        return (isinstance(local_fingerprint_now, str) and bool(local_fingerprint_now) and
                local_fingerprint_verified == (context, local_fingerprint_now))
    return False


def can_continue_automatic_build(pending, context, commit, last_test, *,
                                 version, active_plan=None, busy=False):
    """Reject stale queued callbacks, changed target or missing test evidence.

    A deferred compiled test may enter the backend preflight, but is never
    a verified test reuse or permission to skip required backend checks.
    """
    if (busy or not isinstance(pending, dict) or pending.get('phase') != 'test'
            or (active_plan is not None and active_plan is not pending)
            or not isinstance(version, str) or not version.strip()
            or pending.get('version') != version):
        return False
    return matching_test_evidence(pending, context, commit, last_test)
