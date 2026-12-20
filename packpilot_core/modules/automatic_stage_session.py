"""Bind automatic and expert presentation to the same source-scoped stage ledger.

This is NOT a build receipt or a permission to skip work. The GUI may restore
past rows, but every operation is still subject to independent validation.
"""
from workflow_substep_journal import (SubstepLedger, ensure_host_journal,
                                      source_bound_identity)


def begin_automatic_session(host, description, operation_kind='', pending=None):
    """Preserve stage events between test -> build -> package -> release.

    A different source, component, version or pinned commit creates a different
    view. Source identities without verified revisions can be used in-memory
    but cannot be persisted by the durable journal implementation.
    """
    from automatic_active_stage_journal import initial_route
    route = initial_route(description, operation_kind, pending)
    source_kind = None
    ledger = None
    try:
        context = host._expert_profile_context()
        source_kind = 'github' if context[1] == 'github' else 'local' if context[1] in ('computer', 'local') else None
        if source_kind:
            version = host.version.text().strip()
            identity = source_bound_identity(
                context, commit=getattr(host, '_expert_source_commit', ''),
                local_receipt=getattr(host, '_local_source_receipt', None),
                version=version,
                component=str(getattr(host, '_expert_selected_component', '') or ''))
            ledger = ensure_host_journal(host, identity)
    except (AttributeError, TypeError, ValueError, KeyError, OSError):
        pass
    if ledger is None:
        ledger = SubstepLedger()
        # A missing source identity must never inherit the prior job's events.
        host._expert_substep_ledger = ledger
    host._automatic_live_ledger = ledger
    host._automatic_live_source_kind = source_kind
    host._automatic_live_route = route
    return ledger


def record_automatic_event(host, message):
    """Update the shared ledger once and refresh the five-row live viewport."""
    from automatic_active_stage_journal import choose_event_route
    from workflow_substep_journal import observe_all_stage_events, store_host_journal
    ledger = getattr(host, '_automatic_live_ledger', None)
    if ledger is None:
        return ()
    changed = observe_all_stage_events(ledger, message)
    # The actual release worker reports numbered [n] events, whereas the
    # ledger observes explicit release markers. Translate only exact known
    # worker stages for this operation (never arbitrary test output).
    if (getattr(host, 'operation_kind', None) == 'universal_release_review'
            and str(message).lstrip().startswith('[')):
        from universal_release import DRAFT_STAGES, PUBLISH_STAGES
        import re
        match = re.fullmatch(r'\[(\d+)\] (.+)', str(message).strip())
        if match:
            number, label = int(match[1]), match[2]
            action = ('draft' if 1 <= number <= len(DRAFT_STAGES)
                      and label == DRAFT_STAGES[number - 1]
                      else 'publish' if 1 <= number <= len(PUBLISH_STAGES)
                      and label == PUBLISH_STAGES[number - 1] else None)
            if action:
                release_changed = observe_all_stage_events(
                    ledger, f'EXPERT_RELEASE_STAGE={action}:{number}')
                changed = tuple(dict.fromkeys((*changed, *release_changed)))
    if changed:
        trail = getattr(host, '_automatic_audit_trail', None)
        if trail is not None and trail.observe(ledger, changed):
            button = getattr(host, 'automatic_audit_review_button', None)
            if button is not None:
                button.setEnabled(True)
        host._automatic_live_route = choose_event_route(
            getattr(host, '_automatic_live_route', None), changed)
        store_host_journal(host)
        host._refresh_stage_journal()
    return changed


def mark_decision(host, key, state, detail=''):
    """Record an actual user decision; NEVER perform publication or approval."""
    from workflow_substep_journal import store_host_journal
    ledger = getattr(host, '_automatic_live_ledger', None)
    if ledger is None:
        return False
    ledger.set('expert-release', key, state, detail)
    host._automatic_live_route = 'expert-release'
    store_host_journal(host)
    host._refresh_stage_journal()
    return True


def end_automatic_session(host, result):
    """End unfinished activity rows honestly; do not infer success from exit=0.

    The actual worker evidence (e.g. verified output or signature) must have
    already completed each corresponding row. This only finalizes lingering
    in-progress rows. It cannot authorize resume or publication.
    """
    from workflow_substep_journal import store_host_journal
    ledger = getattr(host, '_automatic_live_ledger', None)
    if ledger is None:
        return False
    changed = False
    from core_workflow_evidence import normalize_exit_code
    result = normalize_exit_code(result)
    state = 'Durduruldu' if result == 130 else 'Başarısız' if result else 'Bekliyor'
    detail = ('İşlem iptal edildi' if result == 130 else
              'İşlem başarısız tamamlandı' if result else
              'Komut sonlandı; doğrulanmış alt işlem kanıtı bulunamadı')
    for (route, key), (previous, _) in list(ledger.events.items()):
        if previous == 'Çalışıyor':
            ledger.set(route, key, state, detail)
            changed = True
    if changed:
        store_host_journal(host)
        host._refresh_stage_journal()
    return changed
