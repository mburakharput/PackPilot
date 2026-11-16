"""Conservative reconciliation when a source-owned build fails *after* Inno succeeds.

No source script's release metadata is treated as authoritative. This bridge
only replaces a well-identified, obsolete output-path check, not test failures,
compiler failures, cancellation, or unknown post-build actions.
"""
import hashlib
import json
import re
from pathlib import Path

from build_receipt import verify_windows_pe, sha256
from local_source_prepare import _path_has_link_component


_COMPILER_RESULT = re.compile(
    r'(?im)^Successful compile\s*\([^\r\n]*\)\.\s*Resulting Setup program filename is:\s*\r?\n([^\r\n]+)')
_OLD_OUTPUT = re.compile(r'(?im)^Windows installer:\s*([^\r\n]+\.exe)\s*$')
# The failure has to be an explicit post-build evidence-path failure. A
# non-specific 'exit 1' must NEVER be reconciled.
_OBSOLETE_EVIDENCE = re.compile(
    r'(?i)Setup EXE was not produced; release evidence cannot be created\.')


def _windows_equal(a, b):
    return str(a).strip().strip('"').replace('/', '\\').casefold() == str(b).strip().strip('"').replace('/', '\\').casefold()


def verify_setup_version_information(artifact, plan, *, app_executable=False):
    """Read actual PE product metadata, never infer version from filename.

    Inno Setup normally writes ProductVersion/ProductName/CompanyName resource
    strings. Missing or mismatching product metadata fails closed instead of
    trusting an arbitrary PE with the expected basename.
    """
    try:
        import pefile
    except ImportError as exc:
        raise ValueError('PE sürüm bilgisini doğrulamak için pefile gerekli.') from exc
    executable = pefile.PE(str(artifact), fast_load=False)
    try:
        values = {}
        for group in getattr(executable, 'FileInfo', ()):
            for item in group:
                if getattr(item, 'Key', b'') != b'StringFileInfo':
                    continue
                for table in getattr(item, 'StringTable', ()):
                    for key, value in table.entries.items():
                        k = key.decode('utf-8', errors='replace') if isinstance(key, bytes) else str(key)
                        v = value.decode('utf-8', errors='replace') if isinstance(value, bytes) else str(value)
                        values[k.lower()] = v.strip()
        product_version = values.get('productversion', '')
        expected = str(plan['version'])
        if app_executable:
            from generic_windows_setup import valid_version, version_numbers
            observed = product_version or values.get('fileversion', '')
            observed_suffix = re.search(r'[-+].*$', observed)
            expected_suffix = re.search(r'[-+].*$', expected)
            if (not valid_version(observed) or version_numbers(observed) != version_numbers(expected)
                    or (observed_suffix and observed_suffix[0]) != (expected_suffix and expected_suffix[0])):
                raise ValueError(f'Uygulama EXE sürümü hedefle uyuşmuyor ({observed or "eksik"} → {expected}).')
            return values
        def numbers(value):
            return tuple(int(s) for s in value.split('.') if s.isdigit())
        found = numbers(product_version)
        wanted = numbers(expected)
        if not found or not wanted or tuple((found + (0, 0, 0, 0))[:4]) != tuple((wanted + (0, 0, 0, 0))[:4]):
            raise ValueError('Gerçek EXE ProductVersion alanı hedef sürümle eşleşmiyor.')
        for field, expected_value in (('productname', plan.get('name')),
                                      ('companyname', plan.get('publisher'))):
            actual = values.get(field)
            if actual and expected_value and actual.casefold() != str(expected_value).strip().casefold():
                raise ValueError('Gerçek EXE ' + field + ' alanı kaynak paket kimliğiyle uyuşmuyor.')
        return values
    finally:
        executable.close()


def reconcile_output_path_failure(source, plan, artifact, lines, *, exit_code):
    """Return a non-signing local evidence record, or fail closed.

    Preconditions are intentionally narrow: an observed successful Inno compile
    of the *exact* expected file, followed by a mismatched legacy path and an
    explicit evidence-path error. Nothing else may be interpreted as success.
    """
    if type(exit_code) is not int or exit_code != 1:
        raise ValueError('Kaynak betiği hata kodu yalnızca tanımlı çıktı-yolu durumunda uzlaştırılabilir.')
    if not isinstance(lines, (list, tuple)) or not lines:
        raise ValueError('Kaynak betiğinin canlı derleme günlüğü bulunamadı.')
    output = '\n'.join(str(line).rstrip('\r\n') for line in lines)
    compilation = list(_COMPILER_RESULT.finditer(output))
    outdated = list(_OLD_OUTPUT.finditer(output))
    failures = list(_OBSOLETE_EVIDENCE.finditer(output))
    if len(compilation) != 1 or len(outdated) != 1 or len(failures) < 1:
        raise ValueError('Inno başarı kaydı ve kaynak sonrası eski dosya-yolu hatası birlikte doğrulanamadı.')
    if not (compilation[0].end() < outdated[0].start() < failures[0].start()):
        raise ValueError('Derleme ve son doğrulama olaylarının sırası tutarsız.')
    if output[compilation[0].end():outdated[0].start()].strip() or output[outdated[0].end():failures[0].start()].strip():
        raise ValueError('Derleme sonrasında açıklanmayan ara işlem var; kaynak betiği hatası uzlaştırılamaz.')
    source = Path(source).resolve()
    artifact = Path(artifact).absolute()
    if _path_has_link_component(artifact) or not artifact.is_file() or artifact.stat().st_size == 0:
        raise ValueError('Taze ve normal Windows Setup çıktısı bulunamadı.')
    if not _windows_equal(compilation[0].group(1), artifact):
        raise ValueError('Inno derleme çıktısı onaylanan dosyayla eşleşmiyor.')
    old = outdated[0].group(1).strip()
    if _windows_equal(old, artifact):
        raise ValueError('Kaynak betiğinin çıktı yolu zaten doğru; hata başka bir nedenden.')
    # The wrong basename must be the exact former filename previously observed
    # in the unmodified recipe. Do not accept arbitrary conflicting installers.
    prior = str(plan.get('source_artifact') or '').strip()
    if not prior or Path(old.replace('\\', '/')).name.casefold() != Path(prior).name.casefold():
        raise ValueError('Eski çıktı yolu onaylanan kaynak tarifinden türetilmemiş.')
    script = source / str(plan.get('script', ''))
    if (_path_has_link_component(script) or not script.is_file()
            or _OBSOLETE_EVIDENCE.search(script.read_text(encoding='utf-8-sig')) is None):
        raise ValueError('Kaynak betiğinde son çıktı-yolu hatası bağımsız olarak doğrulanamadı.')
    verify_windows_pe(artifact)
    verify_setup_version_information(artifact, plan)
    size = artifact.stat().st_size
    digest = sha256(artifact)
    version = str(plan.get('release_target_version') or plan.get('version') or '')
    if not re.fullmatch(r'\d+\.\d+(?:\.\d+){0,2}', version):
        raise ValueError('Hedef sürüm yayın için geçerli değil.')
    if str(plan.get('version')) != version:
        raise ValueError('Kurulum tarifindeki sürüm hedef sürüm değil.')
    # This is a diagnostic reconciliation record, not a signature or publish
    # approval. The normal managed build receipt and subsequent gates still run.
    result = {'schema': 1, 'reason': 'source-postbuild-obsolete-output-path',
              'source_script_exit_code': exit_code, 'artifact': plan['artifact'],
              'source_expected_artifact': prior, 'app': plan.get('name', ''),
              'publisher': plan.get('publisher', ''), 'version': version,
              'size': size, 'sha256': digest, 'signed': False, 'published': False,
              'release_eligible': False}
    if artifact.stat().st_size != size or sha256(artifact) != digest:
        raise ValueError('Derleme çıktısı uzlaştırma sırasında değişti.')
    return result
