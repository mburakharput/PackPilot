"""Conservative user-facing output summary for completed local jobs."""
from pathlib import Path
import re
from core_workflow_evidence import normalize_exit_code

ARTIFACT_SUFFIXES = {'.exe', '.msi', '.zip', '.crx', '.msix', '.msixbundle'}


def recent_artifact(folder, started_at, max_files=1500):
    """Only report an artifact newly written since this job started.

    A pre-existing package is never presented as this run's result. Inspection is
    bounded and failures are safely treated as no verified artifact.
    """
    root = Path(folder)
    if not root.is_dir():
        return None
    found = []
    count = 0
    try:
        for path in root.rglob('*'):
            count += 1
            if count > max_files:
                return None
            if not path.is_file() or path.suffix.lower() not in ARTIFACT_SUFFIXES:
                continue
            stat = path.stat()
            if stat.st_size > 0 and stat.st_mtime >= started_at - 1:
                found.append((stat.st_mtime, path))
    except OSError:
        return None
    return str(max(found)[1]) if found else None


def result_text(exit_code, folder, artifact, operation_kind=None, messages=()):
    exit_code = normalize_exit_code(exit_code)
    if exit_code == 130:
        return ('İşlem kullanıcı tarafından durduruldu. Başarı veya yeni paket varsayılmıyor.\n'
                'Yeniden denemeden önce korunan çalışma alanı ve üretilmiş çıktıları kontrol edin.')
    if exit_code != 0:
        return ('İşlem başarısız oldu. İşlem günlüğünü inceleyin. '
                'Başarılı bir paket veya yayın oluşturulduğu varsayılmıyor.')
    if operation_kind in ('clean_release_review', 'universal_release_review'):
        # A draft/publish verification reuses an existing Setup; it never writes a new build.
        # Treat CLI success and remote verification as separate claims.
        import json
        verification = None
        prefix = ('UNIVERSAL_RELEASE_VERIFIED=' if operation_kind == 'universal_release_review'
                  else 'CLEAN_RELEASE_VERIFIED=')
        for line in reversed(tuple(messages or ())):
            if not line.startswith(prefix):
                continue
            try:
                candidate = json.loads(line.split('=', 1)[1])
            except (ValueError, TypeError):
                break
            if isinstance(candidate, dict) and candidate.get('verified') is True:
                verification = candidate
            break
        if verification is None:
            return ('Temiz kurulum yayın komutu tamamlandı ancak GitHub doğrulama '
                    'kanıtı günlükte bulunamadı. Ayrıntılı günlüğü inceleyin; '
                    'yeni Setup üretimi beklenmez ve yayın onaylanmış sayılmaz.')
        if verification.get('draft') is True:
            if operation_kind == 'universal_release_review':
                return ('Ed25519 manifest imzası ve GitHub taslağındaki dosyalar doğrulandı.\n'
                        'Sonraki adım: yayın türünü seçin ve son yayın onayını verin.')
            return ('GitHub temiz kurulum taslağı ve yayın dosyaları doğrulandı.\\n'
                    'Mevcut Setup kullanıldı; yeni bir yerel paket üretilmesi beklenmez.\\n'
                    'Taslak henüz herkese açık yayın değildir. '
                    'Windows temiz kurulum testi ve ayrı son yayın onayı gerekir.')
        if verification.get('draft') is False:
            return ('GitHub sürümü yayımlanmış olarak uzak sunucudan doğrulandı.\\n'
                    'Mevcut Setup kullanıldı; yeni bir yerel paket üretilmesi beklenmez.\\n'
                    'Kurulum uygunluğu için bağımsız Windows test kanıtlarını kontrol edin.')
        return ('Yayın doğrulama kanıtı eksik veya belirsiz; '
                'taslak ya da tamamlanmış yayın varsayılmıyor.')
    if operation_kind == 'local_sign':
        return ('Yerel Ed25519 imzalama komutu tamamlandı; yeni bir Setup üretilmesi beklenmez.\n'
                'İmza ve SHA-256 doğrulamasını işlem günlüğünden kontrol edin. '
                'Bu işlem güncelleyici manifest imzasını veya resmî yayını doğrulamaz.')
    if operation_kind == 'managed_release_check':
        return ('Yönetilen yayın işi denetimi tamamlandı; yeni Setup üretilmesi beklenmez.\n'
                'Dosya özetleri işlem günlüğünde; resmî yayın yapılmadı.')
    if operation_kind == 'signed_package_review':
        return ('Seçili kurulum paketi salt okunur incelendi; yeni EXE veya Setup oluşturulmadı.\n'
                'İmza, manifest ve önceki test/derleme kanıtlarının durumunu raporda kontrol edin.\n'
                'İmza tek başına test, kurulum, yükseltme veya yayın onayı değildir.')
    if operation_kind == 'common_draft_flow':
        return ('Ortak kaynak/test/imza ve GitHub taslak akışı tamamlandı.\n'
                'Yerel iş ve uzak dosya doğrulama ayrıntıları işlem günlüğündedir.\n'
                'Resmî yayın yapılmadı; bağımsız Windows testleri ve ayrı yayın onayı gerekir.')
    if operation_kind == 'github_source_pr':
        text_lines = tuple(str(line) for line in (messages or ()))
        draft_line = next((line for line in reversed(text_lines) if line.startswith('TASLAK PR OLUŞTURULDU:')), None)
        merged_line = next((line for line in reversed(text_lines) if line.startswith('BİRLEŞTİRME TAMAMLANDI:')), None)
        pr_action_line = next((line for line in reversed(text_lines) if line.startswith('PR_İŞLEM_SONUCU=')), None)
        if draft_line:
            return (draft_line + '\n'
                    'Bu işlem yalnızca izole inceleme dalında taslak PR oluşturdu; '
                    'main dalı değiştirilmedi ve GitHub Release yayımlanmadı.')
        if merged_line:
            return (merged_line + '\n'
                    'Açık onaylı PR main dalına birleştirildi. GitHub Release yayımlanmadı.')
        if pr_action_line:
            return ('GitHub PR işlemi tamamlandı: ' + pr_action_line.split('=', 1)[1] + '\n'
                    'PR listesini yenileyip güncel durumu kontrol edin. GitHub Release yayımlanmadı.')
        if any(line.startswith('SOURCE_PR_PREVIEW=') for line in text_lines):
            return ('Kaynak fark ön incelemesi tamamlandı; GitHub üzerinde değişiklik yapılmadı.\n'
                    'Sonraki adım: listelenen dosya değişikliklerini onaylayıp taslak PR oluşturun.')
        if any('Değişiklik yok; PR oluşturulmadı.' in line or 'Git farkı yok; PR oluşturulmadı.' in line
               for line in text_lines):
            return ('Kaynaklar karşılaştırıldı; gönderilecek değişiklik bulunamadı ve PR oluşturulmadı.')
        return ('GitHub kaynak/PR işlemi tamamlandı; yeni kurulum paketi beklenmez.\n'
                'Sonuç ayrıntıları işlem günlüğündedir. Bu işlem GitHub Release yayımlamaz.')
    if operation_kind == 'source_test':
        return ('Projede tanımlı testler tamamlandı; bu işlem kurulum paketi oluşturmaz.\n'
                'Test çıktısını ve süresini işlem günlüğünden kontrol edebilirsiniz.')
    if operation_kind == 'contract_delta':
        return ('Delta/sözleşme paketi işlemi tamamlandı.\n'
                'Ayrıntılı doğrulama ve dosya bilgileri işlem günlüğündedir. '
                'Resmî GitHub yayını bu işlemle yapılmaz.')
    if operation_kind == 'source_check':
        return ('Kaynak alma ve sürüm kontrolü tamamlandı.\n'
                'Bu işlem yalnızca kaynakları doğrular; kurulum paketi oluşturmaz.\n'
                'Sonraki adım: yerel test ve paketlemeyi ayrı çalıştırın. '
                'Bu sonuç resmî yayın onayı değildir.')
    if operation_kind == 'actions_setup_review':
        return ('Mizansen Setup bütünlük incelemesi başarıyla tamamlandı.\n'
                'Setup dosyası ve derleme kanıtları inceleme klasörüne çıkarıldı; '
                'ayrıntılı doğrulama sonucu işlem raporundadır.\n'
                'Bağımsız derleme kanıtı, yerel kurulum testi, imza ve yayın onayı '
                'ayrıca gereklidir. Bu işlem resmî yayın değildir.')
    if operation_kind == 'actions_zip_import':
        return ('GitHub Actions ZIP içe aktarma ve kaynak incelemesi tamamlandı.\n'
                'Ayrıntılı doğrulama sonucu ve dosya yolları yukarıdaki işlem raporundadır.\n'
                'Bu işlem Setup imzasını veya yayın uygunluğunu doğrulamaz.\n'
                'İmzalama ve yayın için ilgili güvenlik kontrolleri ayrıca gereklidir.')
    if artifact:
        return (f'Yeni çıktı: {Path(artifact).name}\nKonum: {artifact}\n'
                'Sonraki adım: paket bütünlüğünü ve kurulum testlerini doğrulayın. '
                'Bu sonuç resmî yayın onayı değildir.')
    return (f'İşlem komutu tamamlandı; yeni paket dosyası doğrulanamadı.\n'
            f'Beklenen çıktı klasörü: {folder}\n'
            'Sonraki adım: işlem günlüğünü ve paket kanıtlarını kontrol edin. '
            'Bu sonuç resmî yayın onayı değildir.')


def friendly_failure(messages):
    for line in reversed(messages):
        npm_missing = re.fullmatch(
            r'npm (?:error|ERR!) 404 Not Found - GET '
            r'https://registry\.npmjs\.org/[^\s]+/-/([A-Za-z0-9._-]+\.tgz) - Not found',
            line.strip(), re.IGNORECASE)
        if npm_missing:
            return (f'npm kayıt sunucusu {npm_missing[1]} bağımlılığını bulamadı (HTTP 404).',
                    'Projenin package-lock.json dosyasındaki bu bağımlılığı kontrol edin.')
    failures = [line for line in messages if line.startswith('PAKET_HATASI=')]
    text = chr(10).join(failures or messages).casefold()
    if 'winerror 206' in text or 'filename or extension is too long' in text or 'dosya adı veya uzantısı çok uzun' in text:
        return ('GitHub kaynak aktarımı Windows komut satırı uzunluk sınırına takıldı.',
                'Çok sayıda dosya Git komutuna birlikte verildi. Dosyaları küçük gruplarla ekleyen güncel PackPilot kaynağını kullanın; kaynaklarınız silinmedi.')
    if 'winerror 32' in text or 'başka bir işlem tarafından' in text:
        return ('Bir dosya veya çalışma klasörü başka bir süreç tarafından kullanılıyor.',
                'Çalışan testlerin ve uygulama pencerelerinin kapandığını kontrol edip yeniden deneyin.')
    if 'timed out' in text or 'zaman sınırı' in text:
        return ('Test veya açılış kontrolü için ayrılan süre doldu.',
                'İşlem günlüğünde son çalıştırılan testin adını kontrol edin.')
    if 'manifest' in text and any(token in text for token in ('eksik', 'bulunamadı', 'missing')):
        return ('Güncelleme için gerekli güvenlik dosyası bulunamadı.',
                'Seçili uygulamanın desteklenen güncelleme zincirini ve doğru sürümü kontrol edin.')
    if ('receipt' in text or 'makbuz' in text) and any(
            token in text for token in ('sha', 'hash', 'uyuşm', 'mismatch', 'bütünlük')):
        return ('Kurulum dosyası kayıtlı doğrulama bilgileriyle eşleşmiyor. Güvenliğiniz için işlem durduruldu.',
                'Dosyayı değiştirmeyin; kaynağı yeniden alıp yeni paket oluşturun.')
    if any(token in text for token in ('etiket zaten', 'etiketi zaten', 'tag conflict',
                                       'already used', 'üzerine yazma engellendi')):
        return ('Bu sürüm numarası daha önce yayımlanmış. Mevcut yayının üzerine farklı bir dosya yüklenemez.',
                'Kaynağın sürümünü artırıp yeniden doğrulayın.')
    if 'ileri olmalı' in text or 'version downgrade' in text:
        return ('Seçilen sürüm, mevcut yayımlanmış sürümden daha eski veya aynı.',
                'Yeni bir sürüm numarası seçip tekrar kontrol edin.')
    if any(token in text for token in ('çalışma ağacı temiz değil', 'yerel değişiklik',
                                       'kaynak değişmiş', 'source commit')):
        return ('Kaynak kodu doğrulanan GitHub sürümüyle eşleşmiyor.',
                'Değişiklikleri gözden geçirip temiz ve doğrulanmış kaynağı seçin.')
    if any(token in text for token in ('imza başarısız', 'imza doğrulanamadı',
                                       'signature verification', 'bad signature')):
        return ('Güvenlik imzası doğrulanamadı.',
                'Anahtar ve paket eşleşmesini kontrol edin; yeni anahtar oluşturmayın.')
    if 'windows' in text and any(token in text for token in ('kanıt eksik', 'test kanıtı', 'test evidence')):
        return ('Windows kurulum ve güncelleme testleri henüz bağımsız kanıtla doğrulanmadı.',
                'Windows Test Merkezi’nde bu pakete bağlı imzalı kanıt oluşturun.')
    if 'github' in text and any(token in text for token in ('doğrulanamadı', 'bağlantı', 'unverified')):
        return ('GitHub hedefi veya bağlantısı doğrulanamadı.',
                'GitHub bağlantısını kontrol edip aynı uygulama için yeniden deneyin.')
    return None


def automatic_result_text(*, application, version, operation, exit_code, messages,
                          artifact=None, signing_evidence=None, release_readiness=None):
    exit_code = normalize_exit_code(exit_code)
    if exit_code == 130:
        result = 'Durduruldu'
    elif exit_code == 0:
        result = 'Başarılı'
    else:
        result = 'Başarısız'

    if any(line.startswith('GitHub commit doğrulandı: ') for line in messages):
        source = 'Doğrulandı · GitHub commit'
    elif any(line.startswith(('LOCAL_SOURCE_VERIFIED=', 'LOCAL_SOURCE_RECEIPT=')) for line in messages):
        source = 'Doğrulandı · yerel kaynak kopyası'
    elif any(line.startswith('[1] ') and 'kaynak' in line.casefold() for line in messages):
        source = 'Doğrulanmadı' if exit_code else 'Tamamlandı; commit bağı yok'
    else:
        source = 'Atlandı'

    test_started = any(re.match(r'^\[\d+\].*test', line, re.I) for line in messages)
    if any(line.startswith('PROJECT_TESTS_FAILED=') for line in messages):
        tests = 'Başarısız · ayrıntılar işlem günlüğünde'
    elif any(line.startswith('PROJECT_TESTS_PASSED=') for line in messages):
        tests = 'Başarılı'
    elif any(line.startswith('PROJECT_TESTS_SKIPPED=') for line in messages):
        tests = 'Atlandı · tanımlı test bulunamadı'
    elif not test_started:
        tests = 'Atlandı'
    elif exit_code == 0 or any(line.startswith('Test tarifi geçti:') for line in messages):
        tests = 'Başarılı'
    elif exit_code == 130:
        tests = 'Durduruldu'
    else:
        tests = 'Başarısız veya tamamlanmadı'

    final_output = next((line for line in messages if line.startswith('FINAL_OUTPUT_VERIFIED=')), None)
    if final_output:
        try:
            data = __import__('json').loads(final_output.split('=', 1)[1])
            artifact_name = Path(data['artifact']).name
            artifact_kind = 'Kaynak ZIP (Setup değil)' if artifact_name.lower().endswith('.zip') and 'Package-Pilotage-' in artifact_name else 'Paket'
            artifact_status = f"Doğrulandı · {artifact_kind} · {artifact_name} · SHA-256 {data['sha256']}"
        except (ValueError, KeyError, TypeError):
            artifact_status = 'Doğrulanmadı'
    elif any(line.startswith('PACKAGE_REVIEW_STAGE=integrity-verified') for line in messages):
        artifact_status = 'Doğrulandı'
    elif artifact:
        artifact_status = f'Hazırlandı, doğrulama tamamlanmadı · {Path(artifact).name}'
    else:
        artifact_status = 'Atlandı' if exit_code == 0 else 'Oluşturulmadı veya doğrulanmadı'

    if isinstance(signing_evidence, dict) and signing_evidence.get('status') == 'verified':
        security = 'Doğrulandı'
    else:
        unavailable = next((line for line in messages
                            if line.startswith('AUTO_SIGNING_UNAVAILABLE=')), None)
        if unavailable:
            try:
                status = __import__('json').loads(unavailable.split('=', 1)[1]).get('status')
            except (ValueError, TypeError):
                status = None
            security = {'unsupported': 'Desteklenmiyor', 'skipped': 'Atlandı'}.get(
                status, 'Doğrulanmadı')
        elif any(line.startswith(('SIGNING_STAGE=', 'PACKAGE_REVIEW_STAGE=signature'))
                 for line in messages):
            security = 'Doğrulanmadı' if exit_code else 'Kontrol edilmedi'
        else:
            security = 'Atlandı'

    if isinstance(release_readiness, dict):
        release = ('Açık onay için hazır; yayın yapılmadı'
                   if release_readiness.get('ready_for_approval') else 'Hazır değil')
    else:
        release = 'Atlandı · bu işlemde yayın kontrolü istenmedi'

    cleanup_line = next((line for line in reversed(messages) if line.startswith('WORKSPACE_CLEANUP=')), None)
    if cleanup_line:
        state = cleanup_line.split('=', 1)[1].split(';', 1)[0]
        cleanup = {'completed': 'Tamamlandı', 'retained': 'Atlandı · yeniden deneme için korundu',
                   'failed': 'Başarısız', 'not-required': 'Atlandı'}.get(state, 'Doğrulanmadı')
    elif any(line.startswith('Başarısız çalışma alanı yeniden deneme için korundu: ')
             for line in messages):
        cleanup = 'Atlandı · yeniden deneme için korundu'
    else:
        cleanup = 'Atlandı'

    lines = [f'{application} · Sürüm {version or "belirlenmedi"}',
             f'Yapılan işlem: {operation}', f'İşlem sonucu: {result}',
             f'Kaynak durumu: {source}', f'Test sonucu: {tests}',
             f'Paket dosyası: {artifact_status}', f'Güvenlik imzası: {security}',
             f'Yayın durumu: {release}', f'Geçici dosyalar: {cleanup}']
    source_analysis = next((line.partition('=')[2] for line in reversed(messages)
                            if line.startswith('PROFILE_SOURCE_ANALYSIS=')), None)
    if source_analysis:
        try:
            analysis = __import__('json').loads(source_analysis)
            if analysis['status'] == 'failed' or analysis.get('behavior_tests_passed') is False:
                source_check = 'Başarısız · ayrıntılar işlem günlüğünde'
            elif analysis.get('behavior_tests_passed') is True:
                source_check = 'Başarılı'
            elif analysis['status'] == 'checked':
                source_check = 'Başlangıç kontrolleri geçti · davranış testi bulunamadı'
            else:
                source_check = 'Doğrulanmadı'
        except (ValueError, TypeError, AttributeError, KeyError):
            source_check = 'Doğrulanmadı'
        lines.insert(6, f'Otomatik kaynak kontrolleri: {source_check}')
    if final_output:
        runtime = ('Geçti' if any(line.startswith('WINDOWS_RUNTIME_SMOKE_VERIFIED=')
                                   for line in messages) else 'Doğrulanmadı')
        lines.insert(6, f'EXE açılış kontrolü: {runtime}')
    if exit_code == 0 and artifact_status.startswith('Doğrulandı') and release != 'Açık onay için hazır; yayın yapılmadı':
        lines.insert(3, 'Paket oluşturuldu — kurulum ve açılış doğrulaması bekliyor.')
    missing = []
    if isinstance(release_readiness, dict):
        missing.extend(item.get('label', '') for item in release_readiness.get('checks', [])
                       if isinstance(item, dict) and item.get('status') != 'verified')
    if exit_code != 0:
        if any('Windows Setup değildir' in item or 'Windows Setup imzalama' in item for item in messages):
            lines.extend(('Sorun: Kaynak ZIP’i doğrulandı ancak Windows Setup henüz üretilmedi.',
                          'Sonraki adım: Önce gerçek EXE/Setup oluşturun ve Windows kabulünü doğrulayın; ardından Ed25519 imzasına geçin.'))
            missing.append('Windows EXE/Setup ve açılış kanıtı')
            friendly = None
        else:
            friendly = friendly_failure(messages)
        if friendly:
            lines.extend((f'Sorun: {friendly[0]}', f'Sonraki adım: {friendly[1]}'))
        elif any('Windows Setup değildir' in item or 'Windows Setup imzalama' in item for item in messages):
            pass  # The specific next action above is more useful than a generic error.
        elif exit_code == 130:
            lines.append('Sonraki adım: Korunan çalışma alanını inceleyip gerekirse yeniden deneyin.')
        else:
            lines.append('Sonraki adım: Teknik ayrıntılar için İşlem Günlüğü’nü açın.')
    if missing:
        lines.append('Eksik doğrulamalar: ' + ', '.join(dict.fromkeys(missing)))
        if isinstance(release_readiness, dict):
            friendly_reasons = [friendly_failure([reason]) for reason in release_readiness.get('reasons', [])]
            for item in friendly_reasons:
                if item:
                    lines.append('Sonraki adım: ' + item[1])
                    break
    lines.append('İşlem günlüğünde teknik ayrıntılar bulunur; bu işlem yayın yapmaz.')
    return '\n'.join(lines)


def stage_summary(messages, exit_code, expected_stages=None, *, preserve_titles=False):
    """Summarize observed stages and, when supplied, pending or skipped stages."""
    if exit_code is not None:
        exit_code = normalize_exit_code(exit_code)
    stages = {}
    expected_stages = list(expected_stages or ())
    # The two-stage Test Centre runs native project scripts whose stdout may
    # contain arbitrary '[14] ...' test case/command markers. Those are not
    # PackPilot workflow stages. After the explicit PROJECT_TESTS_STARTED event,
    # stage ownership belongs to the established two-stage plan, not to stdout.
    # Do not apply this rule to longer packaging/release workflows: they can
    # legitimately emit later [3], [4], etc. markers after running tests.
    test_only_workflow = (len(expected_stages) == 2 and any(
        str(line).startswith('PROJECT_TESTS_STARTED=') for line in messages))
    inside_project_tests = False
    for message in messages:
        if test_only_workflow and str(message).startswith('PROJECT_TESTS_STARTED='):
            inside_project_tests = True
        if inside_project_tests:
            continue
        match = re.fullmatch(r'\[(\d+)(?:/(\d+))?\]\s+(.+)', message.strip())
        if match:
            number = int(match[1])
            if number and (match[2] is None or number <= int(match[2])):
                stages[number] = match[3]
    # Output hashing is a distinct, completed verification step even when the
    # generic build worker does not emit a separate '[5]' marker. This must not
    # imply that installation, signature or release evidence was verified.
    integrity_verified = False
    if exit_code == 0:
        for message in messages:
            if message.startswith('FINAL_OUTPUT_VERIFIED='):
                try:
                    import json
                    details = json.loads(message.split('=', 1)[1])
                    digest = details.get('sha256')
                    artifact_path = details.get('artifact')
                    if (isinstance(digest, str) and len(digest) == 64
                            and all(c in '0123456789abcdefABCDEF' for c in digest)
                            and isinstance(artifact_path, str) and artifact_path.strip()):
                        integrity_verified = True
                except (ValueError, TypeError, AttributeError):
                    pass
            elif message == 'PACKAGE_REVIEW_STAGE=integrity-verified':
                integrity_verified = True
    if integrity_verified and len(expected_stages) >= 5 and max(stages, default=0) >= 4:
        stages[5] = 'Paket dosyasının SHA-256 bütünlüğünü doğrula'
    if not stages and not expected_stages:
        return []

    # A test failure is authoritative even if the worker emitted the next
    # stage marker before the test runner returned. Never report tests as
    # completed or imply that a blocked executable was built.
    project_tests_failed = any(
        message.startswith('PROJECT_TESTS_FAILED=') for message in messages)
    test_stage = next((number for number, title in sorted(stages.items())
                       if 'test' in title.casefold()), None)
    if test_stage is None:
        test_stage = next((number for number, title in enumerate(expected_stages, 1)
                           if 'test' in title.casefold()), None)
    result = []
    cancelled = exit_code == 130
    last_observed = max(stages, default=0)
    if not stages and exit_code == 0:
        return []
    count = max(last_observed, len(expected_stages))
    for number in range(1, count + 1):
        title = stages.get(number)
        if title is None and number <= len(expected_stages):
            title = expected_stages[number - 1]
        if title is None:
            title = f'Aşama {number}'
        if number in stages and number < last_observed:
            status = 'Tamamlandı'
        elif number in stages and exit_code is None:
            status = 'Çalışıyor'
        elif number in stages and exit_code == 0:
            status = 'Tamamlandı'
        elif number in stages and cancelled:
            status = 'Durduruldu'
        elif number in stages:
            status = 'Başarısız'
        elif exit_code is None:
            status = 'Bekliyor'
        elif not stages and number == 1 and cancelled:
            status = 'Durduruldu'
        elif not stages and number == 1:
            status = 'Başarısız'
        else:
            status = ('Başlamadı · işlem durduruldu' if cancelled else
                      'Başlamadı · önceki aşama başarısız' if exit_code != 0 else 'Atlandı')
        if project_tests_failed and test_stage is not None:
            if number == test_stage:
                status = 'Başarısız'
            elif number > test_stage:
                status = 'Başlamadı · önceki aşama başarısız'
        lowered = '' if preserve_titles else title.casefold()
        if 'sürüm' in lowered and ('kaynak' in lowered or 'doğrula' in lowered):
            title = 'Kaynak kimliğini ve sürümü doğrula'
        elif 'kaynak' in lowered:
            title = 'Kaynakları hazırla ve kontrol et'
        elif any(token in lowered for token in ('doğrula', 'bütünlük', 'kanıt', 'verify')) and any(
                token in lowered for token in ('paket', 'setup', 'çıktı', 'artifact')):
            title = 'Paket bütünlüğünü ve kanıtları doğrula'
        elif 'test' in lowered:
            title = 'Projede tanımlı testleri çalıştır ve sonuçlarını doğrula'
        elif any(token in lowered for token in ('paket', 'setup', 'derle', 'build')):
            title = 'Uygulamayı ve paketi hazırla'
        result.append({'number': number, 'title': title, 'status': status})
    return result


def append_stage_summary(text, messages, exit_code, expected_stages=None, *, preserve_titles=False):
    stages = stage_summary(messages, exit_code, expected_stages, preserve_titles=preserve_titles)
    if not stages:
        return text
    lines = ['Gözlenen aşamalar:']
    lines.extend(f"{stage['number']}. {stage['title']} — {stage['status']}" for stage in stages)
    return text + '\n\n' + '\n'.join(lines)


def compact_result_display(report):
    """Readable, non-destructive summary for GUI; preserves every evidence line."""
    lines = str(report).splitlines()
    if not lines:
        return ''
    sections = {'Kaynak durumu:': 'KAYNAK', 'Test sonucu:': 'TESTLER',
                'Paket dosyası:': 'PAKET / DOSYA', 'EXE açılış kontrolü:': 'WINDOWS',
                'Otomatik kaynak kontrolleri:': 'KAYNAK TESTİ',
                'Güvenlik imzası:': 'İMZALAMA', 'Yayın durumu:': 'YAYIN',
                'Geçici dosyalar:': 'TEMİZLİK', 'Sorun:': 'HATA',
                'Sonraki adım:': 'SONRAKİ ADIM'}
    # Only reorganize spacing; raw status and hashes remain intact.
    rendered = []
    for line in lines:
        label = next((value for prefix, value in sections.items() if line.startswith(prefix)), None)
        if label in ('HATA', 'SONRAKİ ADIM') and rendered and rendered[-1] != '':
            rendered.append('')
        rendered.append(line)
    return '\n'.join(rendered)
