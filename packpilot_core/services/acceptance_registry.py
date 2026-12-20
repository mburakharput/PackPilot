"""Read-only review of independent, signed Windows acceptance records.

No local source manifest or SDK probe can promote capability levels. The caller
supplies an independently trusted tester key and expected job/build identity.
Records are attestations from that tester, not execution performed by this module.
The registry is informational, never a substitute for existing release gates.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from packpilot_core.errors import ValidationError
from packpilot_core.services.release_set import signed_json, _file_record
from packpilot_core.storage import open_stable_regular
from packpilot_core.modules.path_safety import reject_reparse_path

CHECK_GROUPS = {
    6: ('windows_build', 'compiler', 'linker', 'sdk', 'tests', 'portable', 'setup'),
    7: ('clean_install', 'launch', 'uninstall'),
    8: ('signed_release', 'remote_integrity', 'upgrade', 'data_preserved'),
}
CHECK_STATUSES = frozenset({'verified', 'failed', 'skipped', 'unsupported', 'environment_blocked', 'not_run'})
_LEGACY_STATUSES = {'passed': 'verified'}
MATRIX_ARCHITECTURES = ('x86', 'x64', 'arm64')
_SOURCE_CODE_SUFFIXES = frozenset({'.py', '.pyw', '.ps1', '.psm1', '.psd1', '.rs', '.toml',
                                   '.cs', '.cpp', '.c', '.h', '.hpp', '.js', '.jsx', '.ts', '.tsx'})
_SOURCE_SKIP_DIRS = frozenset({'.git', '.pytest_cache', '.mypy_cache', '.ruff_cache', '__pycache__',
                               '.venv', 'venv', 'node_modules', 'target', 'dist', 'build', 'evidence'})


def build_capability_matrix(source_root, *, source_revision: str) -> dict:
    """Build a read-only, source-hash-bound technology/architecture evidence matrix.

    Supported means the adapter declares the target; it does not imply that a
    compiler, linker, package, installation, update, or signature was accepted.
    """
    from packpilot_core.adapters.registry import ADAPTER_SPECS
    root = reject_reparse_path(Path(source_root).expanduser().absolute())
    if not root.is_dir() or not isinstance(source_revision, str) or not source_revision.strip() or len(source_revision) > 128:
        raise ValidationError('Kabul matrisi kaynak kökü veya revizyonu geçersiz.')
    entries = []
    for folder, dirs, files in __import__('os').walk(root, followlinks=False):
        base = Path(folder)
        dirs[:] = sorted(d for d in dirs if d not in _SOURCE_SKIP_DIRS)
        for filename in sorted(files):
            path = base / filename
            if path.suffix.casefold() not in _SOURCE_CODE_SUFFIXES:
                continue
            path = reject_reparse_path(path)
            before = path.stat()
            digest = hashlib.sha256()
            count = 0
            with open_stable_regular(path) as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    count += len(chunk)
                    digest.update(chunk)
            after = path.stat()
            if (count != before.st_size or (before.st_dev, before.st_ino, before.st_mtime_ns)
                    != (after.st_dev, after.st_ino, after.st_mtime_ns)):
                raise ValidationError('Kaynak kanıt matrisi ölçülürken değişti: ' + path.relative_to(root).as_posix())
            entries.append({'path': path.relative_to(root).as_posix(), 'size': count, 'sha256': digest.hexdigest()})
    entries.sort(key=lambda row: row['path'])
    if not entries:
        raise ValidationError('Kaynak kod envanteri boş.')
    source_digest = hashlib.sha256(json.dumps(entries, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    check_names = tuple(name for group in CHECK_GROUPS.values() for name in group)
    technologies = {}
    for key, spec in sorted(ADAPTER_SPECS.items()):
        targets = {}
        for architecture in MATRIX_ARCHITECTURES:
            supported = architecture in spec.architectures
            checks = {}
            for check in check_names:
                unsupported = (check == 'portable' and not spec.supports_portable_exe
                               or check == 'setup' and not spec.supports_setup_exe
                               or not supported)
                checks[check] = {'status': 'unsupported' if unsupported else 'not_recorded',
                    'reason': ('Adapter bu mimari/çıktı türünü desteklemiyor.' if unsupported
                               else 'Bağımsız imzalı kabul kaydı yok.')}
            targets[architecture] = {'support_declared': supported, 'checks': checks}
        technologies[key] = {
            'display_name': spec.display_name,
            'ecosystems': list(spec.ecosystems),
            'packagers': list(spec.packagers),
            'required_tools': list(spec.required_tools),
            'declared_architectures': list(spec.architectures),
            'test_strategy': spec.default_test_strategy,
            'runtime_dependencies': list(spec.runtime_dependencies),
            'targets': targets,
        }
    return {'schema': 1, 'source_revision': source_revision.strip(),
            'source_code_files': len(entries), 'source_code_sha256': source_digest,
            'architectures': list(MATRIX_ARCHITECTURES), 'technologies': technologies,
            'status_legend': ['verified', 'failed', 'skipped', 'unsupported', 'environment_blocked', 'not_run', 'not_recorded'],
            'real_tests_executed_here': False, 'publication_authorized': False}
CONTEXT_FIELDS = ('app', 'version', 'technology', 'adapter_version', 'architecture',
                  'source_sha256', 'product_sha256', 'sdk_versions', 'toolchain_versions')


def review_acceptance(document, signature, trusted_test_key, artifact, *, expected_context):
    """Check exact signed context, artifact bytes and independent test log hashes."""
    data, digest = signed_json(document, signature, trusted_test_key)
    if (set(data) != {'schema', 'context', 'platform', 'windows_version', 'machine_id', 'session_id', 'checks'}
            or type(data['schema']) is not int or data['schema'] != 1 or data['platform'] != 'win32'
            or not isinstance(data['windows_version'], str) or not re.fullmatch(r'\d+\.\d+\.\d+(?:\.\d+)?', data['windows_version'])
            or any(not isinstance(data[k], str) or not data[k].strip() or len(data[k]) > 128 for k in ('machine_id', 'session_id'))):
        raise ValidationError('Windows kabul kaydı geçersiz.')
    context = data['context']
    if (not isinstance(context, dict) or set(context) != set(CONTEXT_FIELDS)
            or context != expected_context or context.get('architecture') not in ('x86', 'x64', 'arm64')
            or any(not isinstance(context.get(k), str) or not re.fullmatch(r'[0-9a-f]{64}', context[k]) for k in ('source_sha256', 'product_sha256'))
            or any(not isinstance(context.get(k), str) or not context[k].strip() for k in ('app','version','technology','adapter_version'))
            or any(not isinstance(context.get(k), dict) or not context[k] or not all(isinstance(a, str) and isinstance(b, str) and a and b for a,b in context[k].items()) for k in ('sdk_versions','toolchain_versions'))):
        raise ValidationError('Kabul kanıtı beklenen uygulama/derleme bağlamıyla uyuşmuyor.')
    # This checks the executable's architecture, not an installer payload's architecture.
    if _file_record(artifact, context['architecture'])['sha256'] != context['product_sha256']:
        raise ValidationError('Kabul kanıtı başka ürüne ait.')
    checks = data['checks']
    allowed = set(x for group in CHECK_GROUPS.values() for x in group)
    if not isinstance(checks, dict) or not checks or set(checks) - allowed:
        raise ValidationError('Kabul kontrol listesi geçersiz.')
    root = reject_reparse_path(Path(document).absolute().parent)
    seen = set()
    import hashlib
    reviewed_checks = {}
    for name, check in checks.items():
        if not isinstance(check, dict) or set(check) not in (
                {'status', 'log', 'sha256'}, {'status', 'reason', 'log', 'sha256'}):
            raise ValidationError('Kabul kontrol kaydı geçersiz: ' + name)
        status = _LEGACY_STATUSES.get(check.get('status'), check.get('status'))
        if status not in CHECK_STATUSES:
            raise ValidationError('Kabul kontrol durumu geçersiz: ' + name)
        reason = check.get('reason', '')
        log_name, log_hash = check.get('log'), check.get('sha256')
        if not isinstance(reason, str) or len(reason) > 1000 or any(ord(ch) < 32 and ch not in '\t\n' for ch in reason):
            raise ValidationError('Kabul gerekçesi geçersiz: ' + name)
        if status in {'skipped', 'unsupported', 'environment_blocked', 'not_run'} and not reason.strip():
            raise ValidationError('Atlanan/engelli kabul için gerekçe gerekli: ' + name)
        has_log = log_name is not None or log_hash is not None
        if status in {'verified', 'failed'} and not has_log:
            raise ValidationError('Başarısız veya doğrulanmış kontrol için günlük kanıtı gerekli: ' + name)
        if has_log:
            if (not isinstance(log_name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}', log_name)
                    or '..' in log_name or log_name.casefold() in seen
                    or not isinstance(log_hash, str) or not re.fullmatch(r'[0-9a-f]{64}', log_hash)):
                raise ValidationError('Kabul günlük yolu veya özeti geçersiz: ' + name)
            seen.add(log_name.casefold())
            log = root / log_name
            h = hashlib.sha256()
            count = 0
            with open_stable_regular(log) as f:
                for chunk in iter(lambda: f.read(1024*1024), b''):
                    count += len(chunk)
                    if count > 64*1024*1024:
                        raise ValidationError('Kabul günlüğü boyut sınırını aşıyor.')
                    h.update(chunk)
            if not count or h.hexdigest() != log_hash:
                raise ValidationError('Kabul günlüğü eksik/değişmiş: ' + name)
        reviewed_checks[name] = {'status': status, 'reason': reason,
                                 'log': log_name, 'sha256': log_hash}
    def group_status(required):
        statuses = [reviewed_checks.get(name, {}).get('status', 'not_recorded') for name in required]
        if all(value == 'verified' for value in statuses):
            return 'verified'
        for status in ('failed', 'environment_blocked', 'unsupported', 'skipped', 'not_run', 'not_recorded'):
            if status in statuses:
                return status
        return 'incomplete'
    levels = []
    prefix = True
    for level, required in CHECK_GROUPS.items():
        level_status = group_status(required)
        prefix = prefix and level_status == 'verified'
        levels.append({'level': level, 'state': 'independently_attested' if prefix else 'unverified',
                       'status': level_status, 'checks': list(required)})
    overall = 'verified' if all(row['status'] == 'verified' for row in levels) else next(
        (state for state in ('failed', 'environment_blocked', 'unsupported', 'skipped', 'not_run', 'not_recorded')
         if any(row['status'] == state for row in levels)), 'incomplete')
    return {'context': context, 'attestation_sha256': digest, 'session_id': data['session_id'],
            'levels': levels, 'checks': reviewed_checks, 'status': overall,
            'execution_authorized': False, 'publication_authorized': False,
            'real_tests_executed_here': False}
