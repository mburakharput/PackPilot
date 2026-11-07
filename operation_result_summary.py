"""Conservative user-facing output summary for completed local jobs."""
from pathlib import Path
import re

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


def result_text(exit_code, folder, artifact, operation_kind=None):
    if exit_code == 130:
        return ('İşlem kullanıcı tarafından durduruldu. Başarı veya yeni paket varsayılmıyor.\n'
                'Yeniden denemeden önce korunan çalışma alanı ve üretilmiş çıktıları kontrol edin.')
    if exit_code != 0:
        return ('İşlem başarısız oldu. İşlem günlüğünü inceleyin. '
                'Başarılı bir paket veya yayın oluşturulduğu varsayılmıyor.')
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
    failures = [line for line in messages if line.startswith('PAKET_HATASI=')]
    text = chr(10).join(failures or messages).casefold()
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
            artifact_status = f"Doğrulandı · {Path(data['artifact']).name} · SHA-256 {data['sha256']}"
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

    cleanup_line = next((line for line in messages if line.startswith('WORKSPACE_CLEANUP=')), None)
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
        lines.insert(3, 'Paket oluşturuldu — ek doğrulamalar gerekli (kurulum testi, imza ve yayın uygunluğu ayrı değerlendirilir).')
    missing = []
    if isinstance(release_readiness, dict):
        missing.extend(item.get('label', '') for item in release_readiness.get('checks', [])
                       if isinstance(item, dict) and item.get('status') != 'verified')
    if exit_code != 0:
        friendly = friendly_failure(messages)
        if friendly:
            lines.extend((f'Sorun: {friendly[0]}', f'Sonraki adım: {friendly[1]}'))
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


def stage_summary(messages, exit_code, expected_stages=None):
    """Summarize observed stages and, when supplied, pending or skipped stages."""
    stages = {}
    for message in messages:
        match = re.match(r'^\[(\d+)\]\s+(.+)$', message.strip())
        if match:
            stages[int(match.group(1))] = match.group(2)
    expected_stages = list(expected_stages or ())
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
            status = 'Atlandı'
        lowered = title.casefold()
        if 'kaynak' in lowered:
            title = 'Kaynakları hazırla ve kontrol et'
        elif any(token in lowered for token in ('doğrula', 'bütünlük', 'kanıt', 'verify')) and any(
                token in lowered for token in ('paket', 'setup', 'çıktı', 'artifact')):
            title = 'Paket bütünlüğünü ve kanıtları doğrula'
        elif 'test' in lowered:
            title = 'Testleri çalıştır'
        elif any(token in lowered for token in ('paket', 'setup', 'derle', 'build')):
            title = 'Uygulamayı ve paketi hazırla'
        result.append({'number': number, 'title': title, 'status': status})
    return result


def append_stage_summary(text, messages, exit_code, expected_stages=None):
    stages = stage_summary(messages, exit_code, expected_stages)
    if not stages:
        return text
    lines = ['Gözlenen aşamalar:']
    lines.extend(f"{stage['number']}. {stage['title']} — {stage['status']}" for stage in stages)
    return text + '\n\n' + '\n'.join(lines)
