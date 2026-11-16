"""Common non-release recovery evidence for independently verified build candidates.

This does not certify a failed build, does not sign artifacts, and does not publish.
"""
import hashlib
import json
import os
import shutil
from pathlib import Path

from local_source_prepare import _path_has_link_component


def recover(candidate, job_dir, *, stage='build-failed'):
    """Preserve an explicit, verifiable PE/ZIP candidate in an existing owned job.

    Fail closed: no symlink traversal, no pre-existing recovery directory, no
    unverified bytes, no candidate outside the transient build workspace.
    """
    candidate, job_dir = Path(candidate), Path(job_dir)
    if not job_dir.is_dir() or _path_has_link_component(job_dir):
        raise ValueError('Güvenilir işlem kanıtı klasörü bulunamadı.')
    if not candidate.is_file() or _path_has_link_component(candidate):
        raise ValueError('Kurtarılacak doğrulanabilir çıktı bulunamadı.')
    evidence = job_dir / 'failed-build-evidence'
    if evidence.exists() or evidence.is_symlink():
        raise ValueError('Önceki hata kanıtı zaten bulunuyor; üzerine yazılamaz.')
    if candidate.suffix.lower() == '.exe':
        from build_receipt import verify_windows_pe
        verify_windows_pe(candidate)
    elif candidate.suffix.lower() == '.zip':
        import zipfile
        with zipfile.ZipFile(candidate) as archive:
            if archive.testzip() is not None:
                raise ValueError('ZIP bütünlüğü geçersiz.')
    else:
        raise ValueError('Kurtarma için desteklenmeyen çıktı türü.')
    evidence.mkdir()
    try:
        target = evidence / candidate.name
        with candidate.open('rb') as src, target.open('xb') as dst:
            shutil.copyfileobj(src, dst, length=1024 * 1024)
        def digest(path):
            h = hashlib.sha256()
            with path.open('rb') as f:
                for chunk in iter(lambda: f.read(1024 * 1024), b''):
                    h.update(chunk)
            return h.hexdigest()
        sha = digest(candidate)
        if digest(target) != sha:
            raise ValueError('Kurtarma kopyasının SHA-256 değeri eşleşmiyor.')
        metadata = {'schema': 1, 'artifact': target.name, 'sha256': sha,
                    'stage': stage, 'status': 'failed-untrusted',
                    'signed': False, 'published': False, 'release_eligible': False}
        (evidence / 'recovery.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
        (evidence / 'NOT-A-RELEASE.txt').write_text(
            'Bu dosya BAŞARISIZ bir derlemenin kurtarma kanıtıdır. '
            'İmzalama, yayın ve kurulum onayı yerine geçmez.\nSHA-256: ' + sha + '\n',
            encoding='utf-8')
        return target
    except BaseException:
        shutil.rmtree(evidence, ignore_errors=True)
        raise


def recover_directory(candidate_dir, job_dir, *, technology, output_kind=None,
                      stage='build-failed'):
    """Retain validated multi-file outputs from any supported build adapter.

    A directory is archived without following links and rechecked on disk.
    This is forensic evidence, never a release artifact; only one recovery
    per job is permitted. The adapter validation runs before writing bytes.
    """
    import zipfile
    from candidate_validation import verify_candidate
    folder, job_dir = Path(candidate_dir), Path(job_dir)
    if not job_dir.is_dir() or _path_has_link_component(job_dir):
        raise ValueError('Güvenilir işlem klasörü bulunamadı.')
    if not folder.is_dir() or _path_has_link_component(folder):
        raise ValueError('Güvenli çıktı klasörü bulunamadı.')
    evidence = verify_candidate(folder, technology, output_kind=output_kind)
    files = evidence['files']
    if len(files) > 20000 or sum(item['size'] for item in files) > 2 * 1024**3:
        raise ValueError('Kurtarma arşivi güvenli boyut sınırlarını aşıyor.')
    target_dir = job_dir / 'failed-build-evidence'
    if target_dir.exists() or target_dir.is_symlink():
        raise ValueError('Önceki hata kanıtı var, üzerine yazılamaz.')
    target_dir.mkdir()
    try:
        archive_path = target_dir / 'candidate-output.zip'
        with zipfile.ZipFile(archive_path, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
            for item in files:
                path = folder / item['path']
                if _path_has_link_component(path) or not path.is_file():
                    raise ValueError('Çıktı doğrulama sonrası değişti.')
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if digest != item['sha256'] or path.stat().st_size != item['size']:
                    raise ValueError('Çıktı doğrulama sonrası değişti.')
                archive.write(path, item['path'])
        with zipfile.ZipFile(archive_path) as archive:
            if archive.testzip() is not None or set(archive.namelist()) != {row['path'] for row in files}:
                raise ValueError('Kurtarma ZIP bütünlüğü doğrulanamadı.')
        digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
        metadata = {'schema': 2, 'artifact': archive_path.name, 'sha256': digest,
                    'stage': stage, 'technology': technology,
                    'candidate_inventory_sha256': evidence['inventory_sha256'],
                    'file_count': evidence['file_count'], 'status': 'failed-untrusted',
                    'signed': False, 'published': False, 'release_eligible': False}
        (target_dir / 'recovery.json').write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding='utf-8')
        (target_dir / 'NOT-A-RELEASE.txt').write_text(
            'Bu ZIP başarısız derleme çıktısının kanıtıdır; kurulum ve yayın için onay değildir.\n', encoding='utf-8')
        return archive_path
    except BaseException:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise


def recover_planned_outputs(work, job_dir, *, engine, output_kind):
    """Generic, fail-closed search within known adapter-specific output roots.

    Do not recursively search arbitrary source files, infer success, or pick
    from multiple candidates. Existing recovery evidence is never overwritten.
    """
    import zipfile
    work = Path(work)
    if _path_has_link_component(work) or not work.is_dir():
        raise ValueError('Geçici çalışma alanı güvenli değil.')
    source = work / 'source'
    locations = {
        'python-executable-candidate': ('python', [work / 'dist']),
        'dotnet-publish-directory-candidate': ('dotnet', [work / 'publish']),
        'cpp-build-directory-candidate': ('cpp', [work / 'cmake-build' / 'Release']),
        'electron-installer-candidate': ('electron', [source / 'dist', source / 'out' / 'make']),
        'web-build-candidate': ('node', [source / 'out', source / 'dist', source / 'build', source / '.next']),
        'java-package-candidate': ('java', [source / 'target', source / 'build' / 'libs']),
    }
    if output_kind not in locations:
        raise ValueError('Bu aday türünde klasör kurtarma desteği yok.')
    technology, directories = locations[output_kind]
    if output_kind == 'python-executable-candidate':
        dist = directories[0]
        if not dist.is_dir() or _path_has_link_component(dist):
            raise ValueError('PyInstaller çıktı klasörü güvenli değil.')
        exes = [item for item in dist.iterdir() if item.is_file() and item.suffix.lower() == '.exe'
                and not _path_has_link_component(item)]
        if len(exes) != 1:
            raise ValueError('Tek bir geçerli Python EXE çıktısı bulunamadı.')
        return recover(exes[0], job_dir, stage='python-build-failed')
    valid = []
    for folder in directories:
        if not folder.is_dir() or _path_has_link_component(folder):
            continue
        try:
            from candidate_validation import verify_candidate
            actual_technology = 'nextjs' if output_kind == 'web-build-candidate' and folder.name == '.next' else technology
            verify_candidate(folder, actual_technology, output_kind=output_kind)
        except (OSError, ValueError, zipfile.BadZipFile):
            continue
        valid.append(folder)
    if len(valid) != 1:
        raise ValueError('Tek ve doğrulanmış başarısız çıktı klasörü bulunamadı.')
    recovered_technology = 'nextjs' if output_kind == 'web-build-candidate' and valid[0].name == '.next' else technology
    return recover_directory(valid[0], job_dir, technology=recovered_technology,
                             output_kind=output_kind, stage='recipe-build-failed')
