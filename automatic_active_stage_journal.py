"""Five-row live automatic-mode view over the shared eight-stage event model.

This module never executes operations, establishes success, or grants permission
for publishing. It only projects actual worker events into a compact viewport.
"""

from workflow_substep_journal import ACTIVITIES, ROUTES, TITLES

MAX_VISIBLE_SUBSTEPS = 5


def initial_route(description='', kind='', pending=None):
    """Best-effort display heading until a real backend lifecycle event arrives."""
    phase = pending.get('phase') if isinstance(pending, dict) else None
    if phase == 'test':
        return 'expert-test'
    if phase == 'build':
        return 'expert-build'
    import unicodedata
    text = (str(description) + ' ' + str(kind)).casefold()
    text = ''.join(ch for ch in unicodedata.normalize('NFKD', text)
                   if not unicodedata.combining(ch))
    if any(t in text for t in ('yayin', 'publish', 'release', 'tasla', 'draft')):
        return 'expert-release'
    if any(t in text for t in ('imza', 'sign', 'ed25519')):
        return 'expert-sign'
    if any(t in text for t in ('paketle', 'package')):
        return 'expert-package'
    if any(t in text for t in ('derle', 'build', 'installer', 'setup')):
        return 'expert-build'
    if any(t in text for t in ('test', 'pytest')):
        return 'expert-test'
    if any(t in text for t in ('proje', 'teknoloji', 'yapılandır')):
        return 'expert-config'
    return 'expert-source'


def choose_event_route(previous, routes):
    """Focus on the latest real work event, without inventing completion."""
    options = [route for route in routes if route in ROUTES]
    if not options:
        return previous
    # Shared FINAL_OUTPUT_VERIFIED updates both build and package. The later
    # packaging activity takes precedence for this single lifecycle event.
    return max(options, key=ROUTES.index)


def compact_snapshot(ledger, active_route, *, key_ready=False, source_kind=None):
    """Return only the current stage's substeps, capped at five visible rows.

    No implicit success: unfinished work is waiting, independent of whether the
    surrounding stage was opened or an older job was successfully completed.
    """
    route = active_route if active_route in ROUTES else ROUTES[0]
    rows = []
    for key, title in ACTIVITIES[route]:
        status, detail = ledger.events.get((route, key), ('Bekliyor', '')) if ledger is not None else ('Bekliyor', '')
        if route == 'expert-sign' and key == 'key' and key_ready and status == 'Bekliyor':
            continue  # Existing key: show signing, not an invented key-preparation step.
        if route == 'expert-source' and key == 'inspect':
            if source_kind == 'github':
                title = 'GitHub depo ve commit bütünlüğünü doğrula'
            elif source_kind == 'local':
                title = 'Yerel klasör ve kaynak içeriğini doğrula'
        if route == 'expert-release' and key in ('mode', 'approval') and status == 'Bekliyor':
            status = 'İşlem bekleniyor'
            detail = ('İlk yayın/güncelleme seçimi gerekli' if key == 'mode' else 'Son yayın onayı gerekli')
        if route == 'expert-sign' and key == 'key' and not key_ready and status == 'Bekliyor':
            status, detail = 'İşlem bekleniyor', 'İmza anahtarı gerekli'
        rows.append({'key': key, 'title': title, 'status': status, 'detail': detail})
    # During build, show previously skipped tests ONLY when a real skip/defer
    # event is recorded and no subsequent verified test result exists.
    # A successful/reused test never reappears in the active build list.
    if route in ('expert-build', 'expert-package') and ledger is not None:
        test_run = ledger.events.get(('expert-test', 'run'), ('', ''))[0]
        test_receipt = ledger.events.get(('expert-test', 'receipt'), ('', ''))[0]
        if test_run == 'Atlandı' and test_receipt != 'Tamamlandı':
            rows.insert(0, {'key': 'unverified-test',
                            'title': 'Testler yapılmadı — doğrulama gerekiyor',
                            'status': 'İşlem bekleniyor',
                            'detail': 'Testler ertelendi veya çalıştırılmadı; derleme başarısı test kanıtı değildir'})
    # A bounded viewport: if an operation eventually adds more than five
    # activities, preserve the full history in the ledger, not in this view.
    rows = rows[-MAX_VISIBLE_SUBSTEPS:]
    return {'route': route, 'stage_number': ROUTES.index(route) + 1,
            'stage_title': TITLES[ROUTES.index(route)], 'rows': rows}


def automatic_footer(ledger, snapshot):
    """Use the identical evidence-based footer as Expert Mode, for this stage.

    Only the live route's rows may supply the footer. A skipped-test warning
    stays in the visible list, but does not impersonate an active build step.
    """
    from workflow_substep_journal import current_substep_footer
    if ledger is None or not isinstance(snapshot, dict):
        return None
    route = snapshot.get('route')
    if route not in ROUTES:
        return None
    rows = [item for item in snapshot.get('rows', ())
            if item.get('key') in dict(ACTIVITIES[route])]
    return current_substep_footer(ledger, route, rows) if rows else None
