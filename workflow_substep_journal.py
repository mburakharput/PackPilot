"""Evidence-driven, per-expert-stage journal.

Display events are NOT security receipts. A substep can become successful only
through an actual verified stage gate or an explicit authenticated backend event.
Never mark a future action as done simply because the user visited its page.
"""
from dataclasses import dataclass, field

from core_workflow_evidence import ROUTES, TITLES
# These are activity labels, NOT promises that the operation ran.
ACTIVITIES = {
    'expert-source': (('select', 'Kaynağı ve uygulamayı seç'), ('inspect', 'Kaynak bütünlüğünü kontrol et'),
                      ('component', 'Bağımsız uygulama hedefini belirle')),
    'expert-config': (('technology', 'Teknoloji ve giriş noktalarını değerlendir'),
                      ('recipe', 'Derleme ve test tarifini doğrula'), ('identity', 'Uygulama kimliğini doğrula')),
    'expert-customize': (('version', 'Sürüm ve yayıncı bilgisini doğrula'),
                         ('icon', 'Gerçek uygulama simgesini ve paketi seç'),
                         ('output', 'Çıktı hedefini ve ayarları doğrula')),
    'expert-test': (('run', 'Proje testlerini başlat'), ('results', 'Test sonuçlarını topla'),
                    ('receipt', 'Kaynak/commit ile test kanıtını eşleştir')),
    'expert-build': (('run', 'Derleme ve paketlemeyi başlat'), ('output', 'Derleme çıktısını bul'),
                     ('receipt', 'Derleme makbuzunu ve sürümü doğrula')),
    'expert-package': (('method', 'Çıktı biçimini doğrula'), ('produce', 'Paket çıktısını doğrula'),
                       ('integrity', 'Dosya bütünlüğü ve SHA-256 kontrolü')),
    'expert-sign': (('key', 'Güvenilir imza anahtarı gerekli'), ('sign', 'Doğrulanmış paketi imzala'),
                    ('verify', 'İmzayı ve paket özetini yeniden doğrula')),
    'expert-release': (('target', 'GitHub depo ve sürüm hedefini kontrol et'),
                       ('draft', 'İmzalı taslağı oluştur ve uzaktan doğrula'),
                       ('mode', 'İlk yayın veya güncelleme seçimi'),
                       ('approval', 'Son yayın için açık onay'),
                       ('verify', 'Yayımlanan dosyaları uzaktan doğrula')),
}
# Source selection determines which operations can be reported. These are
# presentation labels; actual completion still requires source-bound events.
SOURCE_ACTIVITY_TITLES = {
    'github': {
        'select': 'GitHub deposunu ve uygulamayı seç',
        'inspect': 'GitHub commit ve depo bütünlüğünü doğrula',
        'component': 'Depodaki uygulama hedefini belirle',
    },
    'local': {
        'select': 'Yerel dosya/klasörü ve uygulamayı seç',
        'inspect': 'Yerel kaynak kopyasını ve SHA-256 bütünlüğünü doğrula',
        'component': 'Yerel giriş dosyasını veya uygulama hedefini belirle',
    },
}


def source_activity_rows(rows, source_kind):
    """Give only grounded, source-specific labels; never synthesize success."""
    kind = 'github' if source_kind == 'github' else 'local' if source_kind in ('computer', 'local') else None
    if kind is None:
        return []  # No source selected: no pretend operation plan.
    titles = SOURCE_ACTIVITY_TITLES[kind]
    return [{**item, 'title': titles[item['key']]} for item in rows]


STATES = frozenset(('Bekliyor', 'Çalışıyor', 'İşlem bekleniyor', 'Tamamlandı',
                   'Başarısız', 'Durduruldu', 'Atlandı'))


@dataclass
class SubstepLedger:
    """Memory-only presentation cache bound to source/commit/version identity."""
    identity: tuple = ()
    events: dict = field(default_factory=dict)
    active_contract_job: str = ''

    def bind(self, identity):
        identity = tuple(identity)
        if identity != self.identity:
            self.identity = identity
            self.events.clear()
            self.active_contract_job = ''

    def set(self, route, key, state, detail=''):
        if route not in ROUTES or key not in dict(ACTIVITIES[route]):
            raise ValueError('Bilinmeyen aşama veya alt işlem')
        if state not in STATES:
            raise ValueError('Geçersiz durum')
        if state == 'Tamamlandı' and self.events.get((route, key), ('',))[0] == 'Başarısız':
            # A failed check requires a new explicit start, never just an approval click.
            raise ValueError('Başarısız adımı tekrar başlatmadan tamamlayamazsınız')
        # The most recently observed *real* event owns the live footer.
        # A dict assignment to an existing key does not update its order.
        # Move it to the end so an older failure/prompt cannot mask new work.
        if route == 'expert-release' and state in ('Çalışıyor', 'İşlem bekleniyor'):
            for event, (prior, _) in tuple(self.events.items()):
                if event[0] == route and event[1] != key and prior in ('Çalışıyor', 'İşlem bekleniyor'):
                    del self.events[event]
        self.events.pop((route, key), None)
        self.events[(route, key)] = (state, str(detail)[:200])

    def advance(self, route, key, state, detail=''):
        """A real event can resume a failed step; a bare success cannot.

        The caller must explicitly report a new start after failure.
        """
        self.set(route, key, state, detail)

    def record_gate(self, route):
        """A verified stage receipt completes its mandatory non-interactive checks.

        An unresolved user decision is never completed by visiting a page.
        """
        if route not in ROUTES:
            raise ValueError('Bilinmeyen uzman aşaması')
        for key, _ in ACTIVITIES[route]:
            old = self.events.get((route, key), ('Bekliyor', ''))[0]
            if old in ('Başarısız', 'Durduruldu', 'İşlem bekleniyor', 'Atlandı'):
                continue
            if route == 'expert-release' or (route == 'expert-sign' and key == 'key') or (route == 'expert-source' and key == 'component'):
                continue
            self.events[(route, key)] = ('Tamamlandı', 'Doğrulanmış aşama kanıtı')

    def rows(self, route, verified=False, key_ready=False):
        if route not in ROUTES:
            raise ValueError('Bilinmeyen uzman aşaması')
        rows = []
        for key, title in ACTIVITIES[route]:
            if route == 'expert-sign' and key == 'key' and key_ready:
                # Existing keys don't trigger a fake search/provisioning step.
                continue
            status, detail = self.events.get((route, key), ('Bekliyor', ''))
            if route == 'expert-sign' and key == 'key' and not key_ready and status == 'Bekliyor':
                status, detail = 'İşlem bekleniyor', 'İmzalama anahtarı tanımlanmalı'
            # Never auto-complete pending decisions from a stage-wide flag:
            # only explicit events or a recorded, validated gate may do that.
            rows.append({'key': key, 'title': title, 'status': status, 'detail': detail})
        return rows




# The 26 fixed journal rows never change. Only the explanatory footer varies
# with the actual observed state of a row; no timer implies completion.
SUBSTEP_FOOTER_TEXT = {
    'expert-source': {
        'select': ('Kaynak ve uygulama seçimi bekleniyor.', 'Seçilen kaynak ve uygulama bilgileri değerlendiriliyor.', 'Kaynak ve uygulama seçimi tamamlandı.'),
        'inspect': ('Kaynak bütünlüğü kontrolü bekleniyor.', 'Kaynak dosyaları ve SHA-256 değerleri doğrulanıyor.', 'Kaynak bütünlüğü doğrulandı.'),
        'component': ('Uygulama hedefi belirlenmeyi bekliyor.', 'Kaynak içindeki uygulama hedefi ve giriş noktaları belirleniyor.', 'Uygulama hedefi belirlendi.'),
    },
    'expert-config': {
        'technology': ('Teknoloji analizi bekleniyor.', 'Proje teknolojisi ve çalıştırma giriş noktaları inceleniyor.', 'Teknoloji ve giriş noktaları belirlendi.'),
        'recipe': ('Test ve derleme tarifleri kontrol edilmeyi bekliyor.', 'Test komutları, bağımlılıklar ve derleme yöntemleri doğrulanıyor.', 'Test ve derleme tarifleri doğrulandı.'),
        'identity': ('Uygulama kimliği kontrolü bekleniyor.', 'Uygulama adı, kimliği ve proje bilgileri karşılaştırılıyor.', 'Uygulama kimliği doğrulandı.'),
    },
    'expert-customize': {
        'version': ('Sürüm ve yayıncı bilgileri bekleniyor.', 'Hedef sürüm ve yayıncı bilgileri kontrol ediliyor.', 'Sürüm ve yayıncı bilgileri doğrulandı.'),
        'icon': ('Simge ve paket seçimi bekleniyor.', 'Projedeki geçerli simge ve paket seçenekleri değerlendiriliyor.', 'Simge ve paket seçimi tamamlandı.'),
        'output': ('Çıktı ayarları kontrol edilmeyi bekliyor.', 'Paket hedefi ve oluşturma ayarları doğrulanıyor.', 'Çıktı hedefi ve ayarlar doğrulandı.'),
    },
    'expert-test': {
        'run': ('Proje testleri başlatılmayı bekliyor.', 'Seçilen testler çalıştırılıyor; sonuçlar izleniyor.', 'Proje testleri çalıştırıldı.'),
        'results': ('Test sonuçları toplanmayı bekliyor.', 'Başarılı, başarısız ve atlanan testlerin sonuçları işleniyor.', 'Test sonuçları toplandı.'),
        'receipt': ('Test kanıtı doğrulaması bekleniyor.', 'Test sonuçlarının seçilen kaynak ve commit ile eşleşmesi kontrol ediliyor.', 'Test kanıtları kaynakla eşleştirildi.'),
    },
    'expert-build': {
        'run': ('Derleme işlemi başlatılmayı bekliyor.', 'Uygulama seçilen yapılandırmayla derleniyor.', 'Derleme işlemi başarıyla tamamlandı.'),
        'output': ('Derleme çıktısı bekleniyor.', 'Oluşturulan uygulama dosyaları ve çıktı konumu kontrol ediliyor.', 'Derleme çıktısı bulundu.'),
        'receipt': ('Derleme kaydı doğrulanmayı bekliyor.', 'Derleme makbuzu, kaynak ve hedef sürüm bilgileri karşılaştırılıyor.', 'Derleme makbuzu ve sürüm doğrulandı.'),
    },
    'expert-package': {
        'method': ('Kurulum paketinin biçimi bekleniyor.', 'Proje için uygun kurulum biçimi değerlendiriliyor.', 'Kurulum paketi biçimi belirlendi.'),
        'produce': ('Kurulum paketi oluşturulmayı bekliyor.', 'Kurulum paketi ve gerekli uygulama dosyaları hazırlanıyor.', 'Kurulum paketi oluşturuldu.'),
        'integrity': ('Paket bütünlüğü doğrulaması bekleniyor.', 'Paket dosyalarının boyutları ve SHA-256 değerleri kontrol ediliyor.', 'Paket dosyalarının bütünlüğü doğrulandı.'),
    },
    'expert-sign': {
        'key': ('İmza anahtarı kontrolü bekleniyor.', 'Güvenilir imza anahtarı ve uygulama eşleşmesi denetleniyor.', 'İmza anahtarı doğrulandı.'),
        'sign': ('Paket imzalanmayı bekliyor.', 'Doğrulanmış paket için imza oluşturuluyor.', 'Paket başarıyla imzalandı.'),
        'verify': ('İmza doğrulaması bekleniyor.', 'İmza, dosya özeti ve uygulama kimliği yeniden kontrol ediliyor.', 'Paket imzası ve bütünlüğü doğrulandı.'),
    },
    'expert-release': {
        'target': ('Yayın hedefi kontrol edilmeyi bekliyor.', 'GitHub deposu, yayın etiketi ve hedef sürüm doğrulanıyor.', 'Yayın deposu ve sürüm hedefi doğrulandı.'),
        'mode': ('Yayın türü belirlenmeyi bekliyor.', 'Yeni yayın veya mevcut sürüm güncelleme koşulları değerlendiriliyor.', 'Yayın türü belirlendi.'),
        'draft': ('İmzalı yayın taslağı hazırlanmayı bekliyor.', 'İmzalı dosyalar GitHub taslağına aktarılıyor ve doğrulanıyor.', 'İmzalı yayın taslağı doğrulandı.'),
        'approval': ('Son yayın için kullanıcı onayı bekleniyor.', 'Yayın onayı kontrol ediliyor.', 'Yayın onayı doğrulandı.'),
        'verify': ('Yayımlanan dosyaların doğrulanması bekleniyor.', "GitHub'daki yayın dosyaları ve özetleri karşılaştırılıyor.", 'Sürüm yayımlandı ve doğrulandı.'),
    },
}


def substep_footer_message(route, item):
    """Return the description for ONE real row state, without inventing work.

    Failure/interruption details come from the event; success uses the text
    below only after the ledger has actually recorded completion.
    """
    status = item['status']
    detail = str(item.get('detail') or '').strip()
    texts = SUBSTEP_FOOTER_TEXT.get(route, {}).get(item['key'])
    if status == 'Başarısız':
        return detail or f"{item['title']}: işlem başarısız."
    if status == 'Durduruldu':
        return detail or f"{item['title']}: işlem durduruldu."
    if status == 'Atlandı':
        return detail or f"{item['title']}: işlem atlandı."
    if status == 'İşlem bekleniyor':
        return detail or (texts[0] if texts else 'Kullanıcı işlemi bekleniyor.')
    if texts is None:
        return detail or item['title']
    return texts[2 if status == 'Tamamlandı' else 1 if status == 'Çalışıyor' else 0]


def current_substep_footer(ledger, route, rows):
    """Choose the real live row; never auto-advance a verified stage.

    Most recently changed active/blocked row wins over an untouched plan.
    If the stage is fully finished, its last verified row is shown. Otherwise
    the first unresolved item is the prospective waiting description.
    """
    if not rows:
        return None
    actual = {key: i for i, (key, _) in enumerate(ACTIVITIES[route])}
    by_key = {item['key']: item for item in rows}
    # A fresh active event has priority over a stale terminal error or
    # previously requested approval. Event recency, not severity, selects the
    # live footer. A failed step stays red in the fixed rows until retried.
    for (event_route, key), (event_status, _) in reversed(list(ledger.events.items())):
        if event_route == route and key in by_key and event_status in (
                'Başarısız', 'Durduruldu', 'Çalışıyor', 'İşlem bekleniyor'):
            return substep_footer_message(route, by_key[key])
    # Pending decisions are row-derived, not necessarily in the event log.
    # A verified final release receipt supersedes an implicit old mode prompt.
    if (route == 'expert-release' and by_key.get('verify', {}).get('status') == 'Tamamlandı'
            and ledger.events.get(('expert-release', 'verify'), ('',))[0] == 'Tamamlandı'):
        return substep_footer_message(route, by_key['verify'])
    for status in ('Çalışıyor', 'Başarısız', 'Durduruldu', 'İşlem bekleniyor'):
        matching = [item for item in rows if item['status'] == status]
        if matching:
            return substep_footer_message(route, matching[0])
    if all(item['status'] in ('Tamamlandı', 'Atlandı') for item in rows):
        verified = next((item for item in reversed(rows) if item['status'] == 'Tamamlandı'), rows[-1])
        return substep_footer_message(route, verified)
    for item in rows:
        if item['status'] == 'Bekliyor':
            return substep_footer_message(route, item)
    return substep_footer_message(route, rows[-1])


# Durable journal snapshots are a display-only history, NEVER a security receipt.
# Do not infer authorization to skip builds, signatures, or publication from them.
PERSISTED_SCHEMA = 1


def _verified_journal_identity(identity):
    """Only exact pinned GitHub commits or content-bound local receipts persist."""
    import re
    if not isinstance(identity, (tuple, list)) or len(identity) < 6:
        return False
    if identity[1] == 'github':
        return bool(re.fullmatch(r'[a-f0-9]{40}|[a-f0-9]{64}', str(identity[3])))
    if identity[1] == 'local':
        return bool(re.fullmatch(r'[a-f0-9]{64}', str(identity[3])))
    return False


def _journal_path(root, identity):
    import hashlib
    import json
    from pathlib import Path
    if not _verified_journal_identity(identity):
        return None
    key = json.dumps(list(identity), ensure_ascii=False, separators=(',', ':'))
    return Path(root) / (hashlib.sha256(key.encode('utf-8')).hexdigest() + '.json')


def persist_presentation(ledger, root):
    """Atomically store a bounded display snapshot, with no publication authority."""
    import json
    import os
    import tempfile
    from pathlib import Path
    path = _journal_path(root, ledger.identity)
    if path is None:
        return False
    directory = path.parent
    if directory.is_symlink():
        raise ValueError('Günlük dizini bağlantı olamaz')
    directory.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.is_symlink():
        raise ValueError('Günlük dosyası bağlantı olamaz')
    events = [{'route': route, 'key': key, 'state': state, 'detail': detail}
              for (route, key), (state, detail) in sorted(ledger.events.items())
              if route in ROUTES and key in dict(ACTIVITIES[route]) and state in STATES]
    payload = {'schema': PERSISTED_SCHEMA, 'identity': list(ledger.identity),
               'authority': 'display-only', 'events': events[:100]}
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode('utf-8')
    if len(raw) > 32768:
        raise ValueError('Günlük boyutu sınırı aşıldı')
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', dir=directory, prefix='.journal-',
                                         suffix='.tmp', delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return True


def restore_presentation(ledger, root, identity):
    """Restore status *for display only*; interrupted jobs cannot appear running."""
    import json
    path = _journal_path(root, identity)
    ledger.bind(identity)
    if path is None or not path.is_file() or path.is_symlink() or path.parent.is_symlink():
        return False
    try:
        if path.stat().st_size > 32768:
            return False
        record = json.loads(path.read_text(encoding='utf-8'))
        if (record.get('schema') != PERSISTED_SCHEMA or record.get('authority') != 'display-only'
                or record.get('identity') != list(identity)
                or not isinstance(record.get('events'), list)
                or len(record['events']) > 100):
            return False
        rebuilt = {}
        for event in record['events']:
            route, key, state, detail = (event[k] for k in ('route', 'key', 'state', 'detail'))
            if (route not in ROUTES or key not in dict(ACTIVITIES[route])
                    or state not in STATES or not isinstance(detail, str)
                    or len(detail) > 200 or (route, key) in rebuilt):
                return False
            if state == 'Çalışıyor':
                state, detail = 'Durduruldu', 'Önceki oturum kesildi; yeniden doğrulama gerekli'
            # Success is a historical presentation only, never a live gate.
            elif state == 'Tamamlandı':
                detail = ('Önceki oturum: ' + detail)[:200]
            rebuilt[(route, key)] = (state, detail)
        ledger.events.update(rebuilt)
        return True
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        return False


def ensure_host_journal(host, identity):
    """Bind a GUI ledger once per source identity and rehydrate its display history."""
    from pathlib import Path
    ledger = getattr(host, '_expert_substep_ledger', None)
    if ledger is None:
        ledger = SubstepLedger()
        host._expert_substep_ledger = ledger
    if tuple(identity) != ledger.identity:
        root = Path.home() / '.packpilot' / 'journal-history'
        restore_presentation(ledger, root, identity)
    return ledger


def store_host_journal(host):
    """Best effort logging only: I/O errors never block build or UI work."""
    from pathlib import Path
    ledger = getattr(host, '_expert_substep_ledger', None)
    if ledger is None:
        return False
    try:
        return persist_presentation(ledger, Path.home() / '.packpilot' / 'journal-history')
    except (OSError, ValueError):
        return False

def record_verification_failure(host, route, keys, detail, *, cancelled=False):
    """Revoke stale green UI rows after a terminal verification check fails.

    Only the failed check's own rows change; previous unrelated evidence is
    neither deleted nor promoted. This helper never affects backend receipts.
    """
    ledger = getattr(host, '_automatic_live_ledger' if getattr(host, 'usage_mode', '') == 'automatic'
                     else '_expert_substep_ledger', None)
    if ledger is None:
        return False
    state = 'Durduruldu' if cancelled else 'Başarısız'
    for key in keys:
        ledger.set(route, key, state, detail)
    store_host_journal(host)
    return True


def source_bound_identity(context, *, commit='', local_receipt=None, version='', component=''):
    """Distinct read-only journal identities for GitHub and local sources.

    The resulting identity is a *presentation key*, never proof that the
    source can be safely compiled or published. GitHub requires a pinned SHA;
    local receipts use a content-bound digest when one is present.
    """
    import hashlib
    import json
    if not isinstance(context, (tuple, list)) or len(context) < 3:
        raise ValueError('Kaynak bağlamı bulunamadı')
    app, kind, source = (str(x or '').strip() for x in context[:3])
    if kind == 'github':
        # An unverified/unknown revision must not share a verified journal.
        revision = str(commit or '').strip().lower()
        if not revision:
            revision = 'unverified'
        source_key = ('github', source.casefold(), revision)
    elif kind in ('computer', 'local'):
        receipt = local_receipt if isinstance(local_receipt, dict) else {}
        if receipt.get('source_type') == 'local':
            safe = {key: receipt.get(key) for key in (
                'source_sha256', 'tree_sha256', 'source_digest', 'source_hash',
                'source_path', 'application_name', 'verified_files') if key in receipt}
            stamp = hashlib.sha256(json.dumps(safe, sort_keys=True,
                ensure_ascii=False, default=str).encode('utf-8')).hexdigest() if safe else 'unverified'
        else:
            stamp = 'unverified'
        source_key = ('local', source, stamp)
    else:
        raise ValueError('Bilinmeyen kaynak türü')
    return (app, *source_key, str(component or ''), str(version or ''))


def observation_routes(message):
    """Only route explicit backend lifecycle messages to their owner stages."""
    line = str(message).strip()
    if line.startswith(('LOCAL_SOURCE_RECEIPT=', 'LOCAL_SOURCE_VERIFIED=',
                        'PROJECT_INPUT_REQUIRED=', 'PROJECT_INPUT_RESUMED=',
                        'SOURCE_INSPECTED=', 'SOURCE_GIT_SNAPSHOT=')):
        return ('expert-source',)
    if line.startswith(('PROJECT_TECHNOLOGY=', 'PACKAGING_TECHNOLOGY=',
                        'SOURCE_RECIPE_DISCOVERED=', 'SOURCE_RECIPE_IDENTITY_BOUND=')):
        return ('expert-config',)
    if line.startswith(('PROJECT_TESTS_', 'PROJECT_TEST_EVIDENCE',
                        'PROJECT_TEST_TIMEOUT_LIMIT=')):
        return ('expert-test',)
    if line.startswith(('SOURCE_RECIPE_VERSION_BOUND=', 'SOURCE_RESOURCE_AUDIT=',
                        'SOURCE_RECIPE_SETUP_VERIFIED=')):
        return ('expert-customize',)
    if line.startswith(('BUILD_STARTED=', 'PYINSTALLER_STARTED=',
                        'BUILD_WORK_STEP=', 'BUILD_FAILED=')):
        return ('expert-build',)
    if line.startswith('FINAL_OUTPUT_VERIFIED='):
        return ('expert-build', 'expert-package')
    if line.startswith(('PACKAGE_REVIEW_STAGE=', 'PACKAGE_REVIEW_FAILED=',
                        'SOURCE_RECIPE_SETUP_BUILT=', 'CANDIDATE_INTEGRITY_VERIFIED=')):
        return ('expert-package',)
    if line.startswith(('SIGNING_STAGE=', 'AUTO_SIGNING_EVIDENCE=',
                        'EXPERT_LOCAL_SIGNATURE=', 'UZMAN_IMZA_DOGRULANDI=',
                        'İmzalama kanıtı geçersiz:', 'İmza başarısız;')):
        return ('expert-sign',)
    if line.startswith(('CANDIDATE_DRAFT_VERIFIED=', 'UNIVERSAL_RELEASE_VERIFIED=',
                        'CLEAN_RELEASE_VERIFIED=', 'EXPERT_RELEASE_STAGE=', 'EXPERT_RELEASE_CHECK=')):
        return ('expert-release',)
    return ()


def observe_all_stage_events(ledger, message):
    """A real worker event updates its stage even when another page is open."""
    return tuple(route for route in observation_routes(message)
                 if observe_backend_line(ledger, route, message))


def verified_stage_rows(ledger, route, *, identity, evidence, key_ready=False):
    ledger.bind(identity)
    if evidence.get(route) is True:
        ledger.record_gate(route)
        # The source is a single target: no explicit component decision was
        # needed. Represent the non-operation as skipped, not completed.
        if route == 'expert-source' and ('expert-source', 'component') not in ledger.events:
            ledger.set(route, 'component', 'Atlandı', 'Bağımsız bileşen seçimi gerekmedi')
    return ledger.rows(route, evidence.get(route) is True, key_ready)


def observe_backend_line(ledger, route, message):
    """Reflect actual backend lifecycle events, never inferred future success.

    A line is UI status evidence only; release/security gates still validate
    the underlying receipts independently.
    """
    line = str(message).strip()
    if route not in ROUTES or not line:
        return False
    updates = ()
    if route == 'expert-source':
        if line.startswith('SOURCE_INSPECTED='):
            updates = (('inspect', 'Çalışıyor', 'Kaynak inceleme sonucu değerlendiriliyor'),)
        elif line.startswith('SOURCE_GIT_SNAPSHOT='):
            updates = (('inspect', 'Çalışıyor', 'GitHub kaynağı doğrulanıyor'),)
        elif line.startswith(('LOCAL_SOURCE_RECEIPT=', 'LOCAL_SOURCE_VERIFIED=')):
            updates = (('inspect', 'Tamamlandı', 'Yerel kaynak kopyası doğrulandı'),)
        elif line.startswith('PROJECT_INPUT_REQUIRED='):
            updates = (('inspect', 'İşlem bekleniyor', 'Eksik kaynak girdisi kullanıcıdan bekleniyor'),)
    elif route == 'expert-config':
        if line.startswith(('PROJECT_TECHNOLOGY=', 'PACKAGING_TECHNOLOGY=')):
            updates = (('technology', 'Tamamlandı', 'Teknoloji tanındı'),)
        elif line.startswith('SOURCE_RECIPE_DISCOVERED='):
            updates = (('recipe', 'Çalışıyor', 'Keşfedilen Windows tarifi değerlendiriliyor'),)
        elif line.startswith('SOURCE_RECIPE_IDENTITY_BOUND='):
            updates = (('identity', 'Çalışıyor', 'Uygulama kimliği tarife bağlanıyor'),)
    elif route == 'expert-customize':
        if line.startswith('SOURCE_RECIPE_VERSION_BOUND='):
            updates = (('version', 'Tamamlandı', 'Hedef sürüm kaynak tarifine bağlandı'),)
        elif line.startswith('SOURCE_RESOURCE_AUDIT='):
            updates = (('icon', 'Çalışıyor', 'Kaynak simgesi ve kaynak dosyaları değerlendiriliyor'),)
        elif line.startswith('SOURCE_RECIPE_SETUP_VERIFIED='):
            updates = (('output', 'Çalışıyor', 'Hedef çıktı ve Setup ayarları doğrulanıyor'),)
    elif route == 'expert-test':
        if line.startswith(('PROJECT_TESTS_STARTED=', 'PROJECT_TESTS_RUNNING=')):
            updates = (('run', 'Çalışıyor', 'Testler çalıştırılıyor'),)
        elif line.startswith(('PROJECT_TESTS_REUSED=', 'PROJECT_TEST_EVIDENCE_REUSED=')):
            updates = (('run', 'Atlandı', 'Geçerli test kanıtı yeniden kullanıldı'),
                       ('results', 'Tamamlandı', 'Önceki test sonucu doğrulandı'),
                       ('receipt', 'Tamamlandı', 'Test kanıtı eşleştirildi'))
        elif line.startswith(('PROJECT_TESTS_DEFERRED=', 'PROJECT_TESTS_SKIPPED=')):
            updates = (('run', 'Atlandı', 'Test derleme sonrasına ertelendi veya tarifi bulunamadı'),)
        elif line.startswith(('PROJECT_TESTS_PASSED=', 'PROJECT_TESTS_VERIFIED=')):
            updates = (('run', 'Tamamlandı', ''), ('results', 'Tamamlandı', 'Test sonucu alındı'),
                       ('receipt', 'Tamamlandı', 'Test kanıtı kaydedildi'))
        elif line.startswith(('PROJECT_TESTS_FAILED=', 'PROJECT_TESTS_TIMEOUT=')):
            updates = (('run', 'Başarısız', 'Test komutu başarısız veya zaman aşımına uğradı'),
                       ('results', 'Başarısız', 'Proje testleri doğrulanamadı'))
    elif route == 'expert-build':
        if line.startswith(('PYINSTALLER_STARTED=', 'BUILD_STARTED=', 'BUILD_WORK_STEP=')):
            updates = (('run', 'Çalışıyor', 'Derleme adımları sürüyor'),)
        elif line.startswith('FINAL_OUTPUT_VERIFIED='):
            updates = (('run', 'Tamamlandı', ''), ('output', 'Tamamlandı', 'Çıktı doğrulandı'),
                       ('receipt', 'Tamamlandı', 'Çıktı kanıtı kaydedildi'))
    elif route == 'expert-package':
        if line.startswith('SOURCE_RECIPE_SETUP_BUILT='):
            updates = (('produce', 'Çalışıyor', 'Windows Setup çıktısı hazırlanıyor'),)
        elif line.startswith('CANDIDATE_INTEGRITY_VERIFIED='):
            updates = (('integrity', 'Çalışıyor', 'Paket bütünlük kanıtı denetleniyor'),)
        elif line.startswith('FINAL_OUTPUT_VERIFIED='):
            updates = (('integrity', 'Tamamlandı', 'SHA-256 karşılaştırıldı'),)
        elif line == 'PACKAGE_REVIEW_STAGE=integrity':
            updates = (('integrity', 'Çalışıyor', 'Dosya bütünlüğü doğrulanıyor'),)
        elif line.startswith('PACKAGE_REVIEW_STAGE=integrity-verified'):
            updates = (('integrity', 'Tamamlandı', 'Dosya bütünlüğü doğrulandı'),)
        elif line.startswith('PACKAGE_REVIEW_STAGE=found'):
            updates = (('produce', 'Çalışıyor', 'Mevcut paket bulundu; henüz doğrulanmadı'),)
        elif line.startswith('PACKAGE_REVIEW_STAGE=signature'):
            updates = (('integrity', 'Çalışıyor', 'Paketin imza kanıtı inceleniyor'),)
    elif route == 'expert-sign':
        if line == 'SIGNING_STAGE=signing':
            updates = (('sign', 'Çalışıyor', 'Paket imzalanıyor'),)
        elif line == 'SIGNING_STAGE=integrity-check':
            updates = (('verify', 'Çalışıyor', 'İmza ve SHA-256 karşılaştırılıyor'),)
        elif line.startswith('SIGNING_STAGE=key-verified:'):
            updates = (('key', 'Tamamlandı', 'Mevcut anahtar doğrulandı'),)
        elif line.startswith('EXPERT_LOCAL_SIGNATURE='):
            updates = (('sign', 'Çalışıyor', 'İmza çıktısı doğrulanıyor'),)
        elif line.startswith('UZMAN_IMZA_DOGRULANDI='):
            updates = (('sign', 'Tamamlandı', 'Paket imzalandı'),
                       ('verify', 'Tamamlandı', 'İmza doğrulandı'))
        elif line == 'SIGNING_STAGE=verified':
            updates = (('sign', 'Tamamlandı', 'İmzalı aday üretildi'),
                       ('verify', 'Tamamlandı', 'İmza ve manifest doğrulandı'))
        elif line.startswith('İmza başarısız;'):
            updates = (('sign', 'Başarısız', 'İmzalama veya doğrulama başarısız'),
                       ('verify', 'Başarısız', 'Yayın için geçerli imza kanıtı yok'))
        elif line.startswith('İmzalama kanıtı geçersiz:'):
            updates = (('verify', 'Başarısız', line),)
    elif route == 'expert-release':
        if line.startswith('EXPERT_RELEASE_STAGE='):
            # Generated by the actual universal-release subprocess stage line.
            # A stage start is NEVER proof that publishing completed.
            try:
                action, index = line.split('=', 1)[1].split(':', 1)
                number = int(index)
            except (ValueError, IndexError):
                action, number = '', 0
            mapping = {
                'draft': ('target', 'target', 'draft', 'draft', 'draft'),
                'publish': ('target', 'approval', 'draft', 'verify', 'verify'),
            }
            keys = mapping.get(action, ())
            if 1 <= number <= len(keys):
                key = keys[number - 1]
                # A final publication rechecks earlier evidence, but must not
                # downgrade a verified draft/target or an accepted decision.
                previous = ledger.events.get((route, key), ('', ''))[0]
                if action == 'publish' and key != 'verify' and previous == 'Tamamlandı':
                    return False
                updates = ((key, 'Çalışıyor', f'{"Yayın taslağı" if action == "draft" else "Son yayın"} · {number}/5. adım yürütülüyor'),)
        elif line == 'EXPERT_RELEASE_CHECK=target':
            updates = (('target', 'Tamamlandı', 'Depo ve hedef etiketi yayın güven profiliyle doğrulandı.'),)
        elif line in ('EXPERT_RELEASE_CHECK=mode:first', 'EXPERT_RELEASE_CHECK=mode:update'):
            updates = (('mode', 'Tamamlandı', 'İlk yayın' if line.endswith(':first') else 'Güncelleme'),)
        elif line == 'EXPERT_RELEASE_CHECK=draft':
            updates = (('draft', 'Tamamlandı', 'Mevcut GitHub taslağı yeniden doğrulandı.'),)
        elif line == 'EXPERT_RELEASE_CHECK=approval':
            updates = (('approval', 'Tamamlandı', 'Paket ve GitHub hedefi için son yayın onayı doğrulandı.'),)
        elif line.startswith('CANDIDATE_DRAFT_VERIFIED='):
            updates = (('draft', 'Çalışıyor', 'Taslak dosyaları uzaktan doğrulanıyor'),)
        elif line.startswith('UNIVERSAL_RELEASE_VERIFIED='):
            # A verified result object identifies whether this was only a
            # draft or a final publication; never mark publish from a draft.
            try:
                import json
                record = json.loads(line.split('=', 1)[1])
            except (ValueError, TypeError):
                record = {}
            if isinstance(record, dict) and record.get('verified') is True and record.get('draft') is False:
                updates = (('verify', 'Tamamlandı', 'Yayın doğrulama makbuzu alındı'),)
            elif isinstance(record, dict) and record.get('verified') is True and record.get('draft') is True:
                updates = (('draft', 'Tamamlandı', 'GitHub taslak dosyaları doğrulandı'),)
            else:
                updates = (('draft', 'Çalışıyor', 'Yayın işlemi sonucu ayrıca doğrulanıyor'),)
        elif line.startswith('CLEAN_RELEASE_VERIFIED='):
            updates = (('verify', 'Çalışıyor', 'Uzak sürüm dosyaları doğrulanıyor'),)
    if line.startswith('PROJECT_INPUT_RESUMED=') and route == 'expert-source':
        updates = (('inspect', 'Çalışıyor', 'Kaynak incelemesi sürdürüldü'),)
    if line.startswith('BUILD_FAILED=') and route == 'expert-build':
        updates = (('run', 'Başarısız', 'Derleme başarısız'),)
    if line.startswith('PACKAGE_REVIEW_FAILED=') and route == 'expert-package':
        updates = (('integrity', 'Başarısız', 'Paket doğrulaması başarısız'),)
    changed = False
    # A new explicit worker start opens a fresh attempt. Clear prior terminal
    # states in this stage so a failed retry can later succeed; repeated
    # RUNNING heartbeats must not silently erase failures or valid evidence.
    restart_keys = ()
    if route == 'expert-test' and line.startswith('PROJECT_TESTS_STARTED='):
        restart_keys = ('run', 'results', 'receipt')
    elif route == 'expert-build' and line.startswith('BUILD_STARTED='):
        restart_keys = ('run', 'output', 'receipt')
    elif route == 'expert-sign' and line == 'SIGNING_STAGE=signing':
        restart_keys = ('sign', 'verify')
    if restart_keys:
        for restart_key in restart_keys:
            previous = ledger.events.get((route, restart_key))
            if previous is not None and previous[0] in ('Başarısız', 'Durduruldu', 'Tamamlandı'):
                del ledger.events[(route, restart_key)]
                changed = True
    for key, state, detail in updates:
        if ledger.events.get((route, key)) == (state, detail):
            continue  # Repeated worker heartbeat is not a new GUI/disk event.
        try:
            ledger.set(route, key, state, detail)
            changed = True
        except ValueError:
            # A failed step cannot become successful without a fresh start.
            continue
    return changed


def observe_stage_action(ledger, route, key, state, detail=''):
    """Reusable hook for Qt approval dialogs and verified action callbacks."""
    ledger.set(route, key, state, detail)
    return ledger.rows(route)


def display_expert_substeps(host, route):
    """Render the current expert page in the existing compact journal widget."""
    if route not in ROUTES or not hasattr(host, 'journal_stage_rows'):
        return
    from release_progress_ui import release_worker_journal_active
    if route == 'expert-release' and release_worker_journal_active(host):
        return  # The real current release worker plan owns the journal.
    # A live worker provides its actual progress; substep status is a
    # separate view and may refresh from those same worker events.
    from expert_stage_gate import evidence as stage_evidence
    try:
        context = host._expert_profile_context()
        identity = source_bound_identity(
            context, commit=getattr(host, '_expert_source_commit', ''),
            local_receipt=getattr(host, '_local_source_receipt', None),
            version=host.version.text().strip(),
            component=str(getattr(host, '_expert_selected_component', '') or ''))
        ledger = ensure_host_journal(host, identity)
        key_ready = bool(host.signing_fingerprint.text().strip())
        rows = verified_stage_rows(ledger, route, identity=identity,
                                   evidence=stage_evidence(host), key_ready=key_ready)
    except (AttributeError, ValueError, TypeError, KeyError):
        return
    host._expert_journal_route = route
    # An empty ledger is a plan, not evidence of a started operation.
    # Do not reveal fabricated pending stages on navigation or refresh.
    if not any(event_route == route for event_route, _ in ledger.events) and not getattr(host, '_operation_controls_locked', False) and getattr(host, 'thread', None) is None:
        return
    if route in ('expert-build', 'expert-package'):
        test_run = ledger.events.get(('expert-test', 'run'), ('', ''))[0]
        test_receipt = ledger.events.get(('expert-test', 'receipt'), ('', ''))[0]
        if test_run == 'Atlandı' and test_receipt != 'Tamamlandı':
            rows.insert(0, {'key': 'unverified-test',
                            'title': 'Testler yapılmadı — doğrulama gerekiyor',
                            'status': 'İşlem bekleniyor',
                            'detail': 'Testler ertelendi; derleme testi geçmiş sayılmaz'})
    if route == 'expert-source':
        rows = source_activity_rows(rows, context[1])
        if not rows:
            return
    host._current_journal_stages = [
        {'number': i, 'title': item['title'], 'status': item['status']}
        for i, item in enumerate(rows, 1)]
    host._journal_open = True
    host._journal_report_open = False
    host.log_detail_visible = False
    from PySide6.QtWidgets import QWidget
    from stage_status_label import StageStatusLabel
    while len(host.journal_stage_rows) < len(rows):
        widget = StageStatusLabel()
        widget.setObjectName('journalStageRow')
        widget.setFixedHeight(22)
        host.journal_stage_panel.layout().addWidget(widget)
        host.journal_stage_rows.append(widget)
    for index, widget in enumerate(host.journal_stage_rows):
        if index >= len(rows):
            widget.hide()
            continue
        item = rows[index]
        # StageStatusLabel paints the number in its own left column.
        # Keep the title clean to avoid "01 ... 01 ..." duplication.
        widget.setText(item['title'])
        widget.setProperty('stageTitle', item['title'])
        widget.setProperty('stageNumber', index + 1)
        widget.setProperty('stageRoute', route)
        widget.setProperty('stageKey', item['key'])
        widget.setProperty('stageStatus', item['status'])
        widget.setToolTip(item['title'] + ' — ' + item['status'] +
                          ((' · ' + item['detail']) if item['detail'] else ''))
        host._set_journal_stage_percent(widget, item['status'], index + 1)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.show()
    # Keep the fixed numbered rows intact; change only the live footer text.
    # Render is called after observed worker events AND after verified gates.
    # Never let a passive navigation event overwrite another active job.
    if getattr(host, 'usage_mode', None) == 'manual' and hasattr(host, 'progress_phase_title'):
        message = current_substep_footer(ledger, route, rows)
        if message:
            host.progress_phase_title.setText(message)
            host.progress_phase_title.show()
    host.journal_stage_heading.setText(
        f'{ROUTES.index(route) + 1}/8 · {TITLES[ROUTES.index(route)]} · '
        f'{sum(x["status"] == "Tamamlandı" for x in rows)}/{len(rows)} alt işlem')
    host.journal_stage_heading.show()
    from journal_responsive_metrics import stage_viewport_height
    host.journal_stage_scroll.setFixedHeight(stage_viewport_height(len(rows)))
    host._update_compact_journal()
    store_host_journal(host)


def publication_choice(host, state, label='', *, key='mode'):
    """Update a visible pending decision without triggering any publication."""
    target = host if hasattr(host, '_expert_substep_ledger') else getattr(host, 'window', lambda: host)()
    ledger = getattr(target, '_automatic_live_ledger', None) if getattr(target, 'usage_mode', None) == 'automatic' else None
    if ledger is None:
        ledger = getattr(target, '_expert_substep_ledger', None)
    if ledger is None:
        ledger = SubstepLedger()
        target._expert_substep_ledger = ledger
    try:
        target._release_decision_journal_active = True
        ledger.set('expert-release', key, state, label)
        # The approval dialog runs before the publish subprocess starts.
        # Keep the footer synchronized with the actual pending user decision,
        # even while a modal QInputDialog is open (no fabricated stage pass).
        if getattr(target, '_expert_journal_route', '') == 'expert-release':
            from release_progress_ui import release_approval_heading
            heading = release_approval_heading(state, label)
            if heading is not None and hasattr(target, 'progress_phase_title'):
                target.progress_phase_title.setText(heading)
                target.progress_phase_title.show()
                if hasattr(target, 'operation_phase'):
                    target.operation_phase.setText(heading)
        store_host_journal(target)
        if getattr(target, 'usage_mode', None) == 'automatic' and getattr(target, '_automatic_live_ledger', None) is ledger:
            target._automatic_live_route = 'expert-release'
            target._refresh_stage_journal()
        elif getattr(target, '_expert_journal_route', '') == 'expert-release':
            display_expert_substeps(target, 'expert-release')
    except (ValueError, AttributeError):
        pass


def observe_contract_stage_event(ledger, event):
    """Display verified local contract events; never grant a release/signing gate.

    Intended for the contract queue's on_stage callback (not arbitrary CLI text).
    A producer completion is NOT cryptographic proof and cannot complete a
    signature, release or package-integrity row by itself.
    """
    if not isinstance(ledger, SubstepLedger) or not isinstance(event, dict):
        return ()
    fields = set(event)
    if fields not in ({'stage', 'family', 'result'},
                      {'stage', 'family', 'result', 'job_id'}):
        return ()
    if 'job_id' in event:
        import re
        job_id = event['job_id']
        if not isinstance(job_id, str) or not re.fullmatch(r'[a-f0-9]{32}', job_id):
            return ()
        # Start a new correlated attempt only on an actual producer invocation.
        # Reuse-only jobs have no producer start; queue events cannot establish
        # their identity merely by announcing successful completion.
        if ledger.active_contract_job and job_id != ledger.active_contract_job:
            if event.get('stage') not in ('queue-started', 'producing') or event.get('result') != 'running':
                return ()
            for key in ('run', 'output', 'receipt'):
                ledger.events.pop(('expert-build', key), None)
        if not ledger.active_contract_job and event.get('stage') not in ('queue-started', 'producing', 'verifying'):
            # Legacy compatibility is handled separately for uncorrelated events.
            # When no producer is invoked (verified-reuse), await explicit queue
            # binding through bind_contract_job before showing final success.
            return ()
        ledger.active_contract_job = job_id
    elif ledger.active_contract_job:
        # Once a correlated queue is observed, ignore uncorrelated callbacks.
        return ()
    stage, family, result = event['stage'], event['family'], event['result']
    if result not in ('success', 'failed', 'running'):
        return ()
    if family is None:
        if stage not in ('queue-started', 'contract-check', 'output-receipt', 'local-handoff', 'queue-committed', 'queue-failed'):
            return ()
    elif family not in ('full', 'delta', 'patch_exe'):
        return ()
    updates = ()
    if stage == 'queue-started' and result == 'running':
        updates = (('expert-build', 'run', 'Çalışıyor', 'Sözleşmeli kuyruk işi başladı'),)
    elif stage in ('producing', 'verifying') and result == 'running':
        updates = (('expert-build', 'run', 'Çalışıyor',
                    'Üretim sürüyor' if stage == 'producing' else 'Çıktılar doğrulanıyor'),)
    elif stage == 'produce' and result == 'success':
        updates = (('expert-build', 'run', 'Çalışıyor', 'Üretim çıktısı doğrulanıyor'),)
    elif stage == 'cryptographic-verification' and result == 'success':
        # One family can finish while another still needs producing/verifying.
        # This is progress, never overall build completion.
        updates = (('expert-build', 'run', 'Çalışıyor',
                    'Çıktı ailesi doğrulandı; bütün sözleşme bekleniyor'),)
    elif stage == 'output-receipt' and family is None and result == 'success':
        updates = (('expert-build', 'run', 'Çalışıyor',
                    'Üretim makbuzu kaydedildi; yerel devir bekleniyor'),)
    elif stage == 'local-handoff' and family is None and result == 'success':
        updates = (('expert-build', 'run', 'Çalışıyor',
                    'Yerel doğrulama tamamlandı; kuyruk makbuzu kaydediliyor'),)
    elif stage == 'queue-committed' and family is None and result == 'success':
        # Emitted by the queue bridge only after its own receipt is persisted
        # and the queued operation is marked completed. No publish authority.
        updates = (('expert-build', 'run', 'Tamamlandı', 'Kuyruk devri doğrulandı'),
                   ('expert-build', 'output', 'Tamamlandı', 'Bütün çıktılar doğrulandı'),
                   ('expert-build', 'receipt', 'Tamamlandı', 'Üretim makbuzu doğrulandı'))
    elif stage == 'queue-failed' and family is None and result == 'failed':
        updates = (('expert-build', 'run', 'Başarısız', 'Kuyruk devri veya makbuz kaydı başarısız'),)
    elif stage == 'failed' and result == 'failed':
        updates = (('expert-build', 'run', 'Başarısız', 'Sözleşmeli üretim başarısız'),)
    # An old verification/commit callback must not resurrect a failed run.
    # Only a fresh producer invocation can reopen the attempt.
    if (ledger.events.get(('expert-build', 'run'), ('',))[0] == 'Başarısız'
            and not (stage in ('queue-started', 'producing') and result == 'running')
            and not (result == 'failed')):
        return ()
    changed = []
    # A genuine new producer invocation begins a new attempt. Invalidate old
    # terminal output evidence; a heartbeat/verifier event must not do this.
    if ((stage == 'queue-started' and result == 'running' and family is None)
            or (stage == 'producing' and result == 'running' and family in ('full', 'delta', 'patch_exe'))):
        old = ledger.events.get(('expert-build', 'run'))
        if old and old[0] in ('Başarısız', 'Durduruldu', 'Tamamlandı'):
            for key in ('run', 'output', 'receipt'):
                if ('expert-build', key) in ledger.events:
                    del ledger.events[('expert-build', key)]
                    changed.append('expert-build')
    for route, key, state, detail in updates:
        try:
            if ledger.events.get((route, key)) != (state, detail):
                ledger.set(route, key, state, detail)
                changed.append(route)
        except ValueError:
            # Previous failed steps require an explicit fresh start.
            continue
    return tuple(dict.fromkeys(changed))
