"""CVE verdicts, release gate and distribution-bound SBOM evidence.

A missing, stale or failed scan is never reported as clean. Dependency
upgrades are never performed here.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from packpilot_core.errors import SecurityError
from packpilot_core.services import security_service as security

VERDICT_FILE = Path('security') / 'cve-verdict.json'
POLICY_FILE = Path('security') / 'policy.json'
STATUSES = ('clean', 'vulnerable', 'not_scanned', 'network_error', 'missing_lockfile',
            'unsupported_ecosystem', 'scan_error')
_TOOL_PROBES = {'pip-audit': ['pip-audit', '--version'], 'cargo-audit': ['cargo-audit', '--version'],
                'npm-audit': ['npm', '--version']}


def dependency_inputs_digest(source) -> str:
    """Digest of the exact supported lock/requirement inputs present in the source."""
    root = Path(source).expanduser().absolute()
    rows = sorted((p.relative_to(root).as_posix(), security.streaming_sha256(p))
                  for p in security._dependency_inputs(root))
    return hashlib.sha256(json.dumps(rows).encode('utf-8')).hexdigest()


def _tool_version(label):
    if label == 'osv-querybatch':
        return 'https://api.osv.dev/v1/querybatch'
    command = list(_TOOL_PROBES.get(label, ()))
    if not command:
        return 'unknown'
    tool = shutil.which(command[0] + ('.cmd' if label == 'npm-audit' and __import__('os').name == 'nt' else ''))
    if not tool:
        return 'unavailable'
    try:
        done = subprocess.run([tool, *command[1:]], capture_output=True, text=True, timeout=20, check=False)
        return (done.stdout or done.stderr).strip().splitlines()[0][:80] if (done.stdout or done.stderr).strip() else 'unknown'
    except (OSError, subprocess.SubprocessError):
        return 'unknown'


def classify(report: dict[str, Any]) -> str:
    """Map an audit report to one explicit status; only a complete clean scan is 'clean'."""
    if not report or report.get('offline'):
        return 'not_scanned'
    if not report.get('inputs') and not report.get('errors') and not report.get('tools_run'):
        return 'missing_lockfile'
    if report.get('vulnerabilities'):
        return 'vulnerable'
    reasons = ' '.join(str(e.get('reason', '')) for e in report.get('errors', ()))
    if 'adaptörü henüz desteklenmiyor' in reasons:
        return 'unsupported_ecosystem'
    if any(e.get('reason') in ('URLError', 'TimeoutExpired', 'ConnectionError', 'CalledProcessError')
           for e in report.get('errors', ())):
        return 'network_error'
    if report.get('errors') or not report.get('completed') or not report.get('tools_run'):
        return 'scan_error'
    return 'clean'


def verdict_from_report(report: dict[str, Any], source) -> dict[str, Any]:
    status = classify(report)
    tools = sorted(set(report.get('tools_run', ())))
    return {'schema': 1, 'status': status, 'clean': status == 'clean',
            'scanned_at': report.get('audited_at') or datetime.now(timezone.utc).isoformat(),
            'source': 'pip-audit/cargo-audit/npm audit/OSV querybatch (çevrim içi, açık kullanıcı onaylı)',
            'tools': {t: _tool_version(t) for t in tools},
            'source_dependency_sha256': dependency_inputs_digest(source),
            'coverage': list(report.get('coverage', ())),
            'vulnerability_count': len(report.get('vulnerabilities', ())),
            'vulnerabilities': list(report.get('vulnerabilities', ()))[:200],
            'errors': list(report.get('errors', ()))[:50], 'detail': report.get('detail', '')}


def scan_and_record(source, *, allow_network: bool, job_path=None, timeout=60) -> dict[str, Any]:
    """Run the opt-in audit and record the verdict next to the job when one is given."""
    report = security.run_online_cve_audit(source, allow_network=allow_network, timeout=timeout)
    verdict = verdict_from_report(report, source)
    if job_path is not None:
        from packpilot_core.storage import atomic_write_json
        target = Path(job_path) / VERDICT_FILE
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(target, verdict, max_bytes=2 * 1024 * 1024)
    return verdict


def validate_cve_job_binding(source, job_path):
    """Return the managed job's source only when its dependency inputs match."""
    from common_job_workspace import validate
    try:
        job, _owner = validate(job_path)
        job_source = job / 'source'
        if dependency_inputs_digest(source) != dependency_inputs_digest(job_source):
            raise ValueError('Seçilen işin bağımlılık girdileri mevcut kaynakla eşleşmiyor.')
        return job, job_source
    except (OSError, ValueError, TypeError) as exc:
        raise SecurityError('CVE taraması yönetilen işe güvenle bağlanamadı.') from exc


def scan_and_record_for_job(source, job_path, *, allow_network: bool, timeout=60) -> dict[str, Any]:
    """Audit the managed job's exact source snapshot and store its verdict."""
    job, job_source = validate_cve_job_binding(source, job_path)
    report = security.run_online_cve_audit(job_source, allow_network=allow_network, timeout=timeout)
    verdict = verdict_from_report(report, job_source)
    from packpilot_core.storage import atomic_write_json
    atomic_write_json(job / VERDICT_FILE, verdict, max_bytes=2 * 1024 * 1024)
    return verdict


def format_verdict(verdict: dict[str, Any]) -> str:
    labels = {'clean': 'Temiz (tam tarama)', 'vulnerable': 'Güvenlik açığı bulundu',
              'not_scanned': 'Taranmadı — temiz sonuç değildir',
              'network_error': 'Ağ hatası — temiz sonuç değildir',
              'missing_lockfile': 'Desteklenen bağımlılık kilidi yok — taranmadı',
              'unsupported_ecosystem': 'Desteklenmeyen ekosistem — taranmadı',
              'scan_error': 'Tarama tamamlanamadı — temiz sonuç değildir'}
    lines = [f"CVE durumu: {labels.get(verdict['status'], verdict['status'])}",
             f"Tarih: {verdict['scanned_at']}", f"Kaynak: {verdict['source']}",
             'Araçlar: ' + (', '.join(f'{k} {v}' for k, v in verdict['tools'].items()) or 'çalıştırılmadı'),
             f"Bağımlılık girdisi SHA-256: {verdict['source_dependency_sha256']}",
             f"Bulgu sayısı: {verdict['vulnerability_count']}"]
    for coverage in verdict.get('coverage', ()):
        if not isinstance(coverage, dict):
            continue
        details = [f"çözümlenen={coverage.get('resolved_count', 0)}"]
        if 'direct_count' in coverage:
            details.extend((f"doğrudan={coverage.get('direct_count', 0)}",
                            f"transitif={coverage.get('transitive_count', 0)}"))
        lines.append(f"Kapsam {coverage.get('input', '')} ({coverage.get('ecosystem', '')}): " + ', '.join(details))
    lines += [f"• {e.get('input', '')} {e.get('reason', '')}".strip() for e in verdict['errors'][:10]]
    return '\n'.join(lines)


def load_job_security_policy(job_path) -> dict[str, Any]:
    """Load the small, strict per-job security policy without accepting coercions."""
    from packpilot_core.storage import read_json_safe
    try:
        policy = read_json_safe(Path(job_path) / POLICY_FILE, default={}, max_bytes=64 * 1024)
        if not isinstance(policy, dict) or set(policy) - {'require_clean_cve', 'require_sbom'}:
            raise ValueError('Tanınmayan güvenlik politikası alanı')
        if any(key in policy and type(policy[key]) is not bool for key in ('require_clean_cve', 'require_sbom')):
            raise ValueError('Güvenlik politikası alanları boolean olmalı')
        return policy
    except (OSError, ValueError, TypeError) as exc:
        raise SecurityError('CVE/SBOM politikası güvenli biçimde okunamadı; yayın engellendi.') from exc


def _verify_required_job_sbom(job_path, source, owner) -> Path:
    """Require the exact verified Setup's standard SBOM sidecar for draft/publish."""
    from common_job_workspace import state
    from packpilot_core.storage import read_json_safe
    from packpilot_core.modules.path_safety import reject_reparse_path
    from packpilot_core.modules.windows_pe_structure import validate_pe_structure
    from packpilot_core.modules.build_receipt import sha256
    job = Path(job_path).absolute()
    steps = state(job)['steps']
    build = steps.get('build')
    if not isinstance(build, dict) or not isinstance(build.get('receipt'), dict):
        raise SecurityError('SBOM politikası için doğrulanmış Windows derleme kaydı gerekli.')
    receipt = build['receipt']
    artifact_name = build.get('artifact')
    if (receipt.get('kind') != 'windows' or not isinstance(artifact_name, str)
            or Path(artifact_name).name != artifact_name or artifact_name in ('.', '..')):
        raise SecurityError('SBOM politikası yalnız doğrulanmış Windows Setup adayı destekliyor.')
    output = reject_reparse_path(job / 'output')
    artifact = reject_reparse_path(output / artifact_name)
    if not artifact.is_file() or artifact.stat().st_nlink != 1 or sha256(artifact) != receipt.get('sha256'):
        raise SecurityError('SBOM için Setup dosyası derleme makbuzuyla uyuşmuyor.')
    architecture = validate_pe_structure(artifact)
    sidecar = reject_reparse_path(artifact.with_name(artifact.name + '.sbom.json'), allow_missing=True)
    if not sidecar.is_file() or sidecar.is_symlink() or sidecar.stat().st_nlink != 1:
        raise SecurityError('Güvenlik politikası SBOM istiyor; doğrulanmış SBOM dosyası eksik.')
    document = read_json_safe(sidecar, max_bytes=32 * 1024 * 1024)
    issues = validate_distribution_sbom(document, artifact, source=source,
                                        version=owner['version'], architecture=architecture)
    info = _packpilot_sbom_metadata(document)
    if (issues or info.get('packpilot:job_id') != owner['id']
            or info.get('packpilot:receipt_sha256') != receipt.get('sha256')
            or info.get('packpilot:publication_authorized') not in (False, 'false')):
        raise SecurityError('SBOM kanıtı bu işin Setup makbuzuna bağlı değil: ' + '; '.join(issues[:8]))
    return sidecar


def security_gate(job_path, source, operation: str) -> None:
    """Apply CVE and optional SBOM policy before draft/publication.

    A missing scan is not silently called clean. The default policy remains
    non-blocking for absent CVE scans; an explicit clean-scan policy blocks.
    When require_sbom is enabled, the SBOM must bind to this exact signed
    Windows Setup artifact and its source dependency set.
    """
    if operation not in ('draft', 'publish'):
        return
    from packpilot_core.storage import read_json_safe
    job = Path(job_path)
    policy = load_job_security_policy(job)
    require_clean = policy.get('require_clean_cve') is True
    require_sbom = policy.get('require_sbom') is True
    try:
        verdict = read_json_safe(job / VERDICT_FILE, default=None, max_bytes=2 * 1024 * 1024)
        if verdict is not None and (not isinstance(verdict, dict) or verdict.get('status') not in STATUSES):
            raise ValueError('Geçersiz CVE sonucu')
    except (OSError, ValueError, TypeError) as exc:
        raise SecurityError('CVE sonuç kaydı güvenli biçimde okunamadı; yayın engellendi.') from exc
    current = False
    if verdict is not None:
        try:
            current = dependency_inputs_digest(source) == verdict.get('source_dependency_sha256')
        except (OSError, ValueError):
            current = False
    status = verdict.get('status') if isinstance(verdict, dict) and current else 'not_scanned'
    if status == 'vulnerable':
        raise SecurityError('Güncel CVE taraması güvenlik açığı buldu; yayın engellendi.')
    if require_clean and status != 'clean':
        raise SecurityError('Politika temiz CVE taraması gerektiriyor; durum: ' + str(status))
    if require_sbom:
        try:
            from common_job_workspace import validate
            path, owner = validate(job)
            _verify_required_job_sbom(path, source, owner)
        except SecurityError:
            raise
        except (OSError, ValueError, TypeError) as exc:
            raise SecurityError('Zorunlu SBOM doğrulanamadı; yayın engellendi.') from exc


def _distribution_rows(distribution):
    from packpilot_core.modules.path_safety import reject_reparse_path
    from packpilot_core.modules.portable_exe_support import distribution_inventory
    from packpilot_core.storage import open_stable_regular, regular_file_stamp
    try:
        root = reject_reparse_path(Path(distribution).expanduser().absolute())
        if root.is_dir():
            rows = distribution_inventory(root)
        elif root.is_file():
            stamp = regular_file_stamp(root)
            digest = hashlib.sha256()
            with open_stable_regular(root) as f:
                for chunk in iter(lambda: f.read(1024*1024), b''):
                    digest.update(chunk)
            if regular_file_stamp(root) != stamp:
                raise ValueError('Dosya değişti')
            rows = [{'path': root.name, 'sha256': digest.hexdigest(), 'size': stamp[2]}]
        else:
            raise ValueError('Dağıtım bulunamadı')
        if not rows:
            raise ValueError('Dağıtım boş')
        return rows
    except (ValueError, OSError) as exc:
        raise SecurityError('SBOM için güvenli dağıtım okunamadı: ' + str(exc)) from exc


def _distribution_digest(rows):
    from packpilot_core.modules.portable_exe_support import inventory_digest
    return inventory_digest(rows)


_PACKPILOT_ANNOTATION_PREFIX = 'PACKPILOT-SBOM-METADATA:'
_CYCLONEDX_COMPONENT_TYPES = frozenset({
    'application', 'framework', 'library', 'container', 'operating-system',
    'device', 'device-driver', 'firmware', 'file', 'machine-learning-model', 'data',
})


def _safe_sbom_relative(name: str) -> str:
    from pathlib import PurePosixPath
    if not isinstance(name, str) or not name or '\\' in name or ':' in name:
        raise ValueError('SBOM göreli dosya yolu geçersiz.')
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in ('', '.', '..') for part in path.parts) or path.as_posix() != name:
        raise ValueError('SBOM göreli dosya yolu geçersiz.')
    return path.as_posix()


def set_packpilot_sbom_metadata(document: dict[str, Any], values: dict[str, Any]) -> None:
    """Attach PackPilot evidence using standard CycloneDX/SPDX extension points.

    CycloneDX uses metadata.properties; SPDX uses an OTHER annotation. No
    non-standard top-level JSON keys are emitted.
    """
    if not isinstance(document, dict) or not isinstance(values, dict):
        raise SecurityError('SBOM metadata nesnesi geçersiz.')
    merged = _packpilot_sbom_metadata(document)
    merged.update(values)
    values = merged
    if document.get('bomFormat') == 'CycloneDX':
        metadata = document.setdefault('metadata', {})
        if not isinstance(metadata, dict):
            raise SecurityError('CycloneDX metadata alanı geçersiz.')
        props = metadata.setdefault('properties', [])
        if not isinstance(props, list):
            raise SecurityError('CycloneDX metadata.properties alanı geçersiz.')
        props[:] = [p for p in props if not (isinstance(p, dict) and isinstance(p.get('name'), str)
                                               and p['name'].startswith('packpilot:'))]
        for key, value in sorted(values.items()):
            if key == 'shipped_files':
                continue  # File components are the authoritative standard representation.
            if not isinstance(key, str) or not key.startswith('packpilot:'):
                raise SecurityError('PackPilot SBOM metadata anahtarı geçersiz.')
            if isinstance(value, (dict, list)):
                encoded = json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
            elif isinstance(value, bool):
                encoded = 'true' if value else 'false'
            else:
                encoded = str(value)
            props.append({'name': key, 'value': encoded})
        return
    if document.get('spdxVersion') == 'SPDX-2.3':
        annotations = document.setdefault('annotations', [])
        if not isinstance(annotations, list):
            raise SecurityError('SPDX annotations alanı geçersiz.')
        annotations[:] = [a for a in annotations if not (
            isinstance(a, dict) and isinstance(a.get('comment'), str)
            and a['comment'].startswith(_PACKPILOT_ANNOTATION_PREFIX))]
        payload = dict(values)
        comment = _PACKPILOT_ANNOTATION_PREFIX + json.dumps(
            payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
        creation = document.get('creationInfo')
        created = creation.get('created') if isinstance(creation, dict) else None
        annotations.append({'annotationDate': created or datetime.now(timezone.utc).isoformat(timespec='seconds'),
                            'annotationType': 'OTHER', 'annotator': 'Tool: PackPilot', 'comment': comment})
        return
    raise SecurityError('Desteklenmeyen SBOM biçimi.')


def _packpilot_sbom_metadata(document: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(document, dict):
        return {}
    if document.get('bomFormat') == 'CycloneDX':
        metadata = document.get('metadata')
        props = metadata.get('properties', []) if isinstance(metadata, dict) else []
        result = {}
        if not isinstance(props, list):
            return {}
        for item in props:
            if isinstance(item, dict) and isinstance(item.get('name'), str) and item['name'].startswith('packpilot:'):
                if item['name'] in result:
                    return {}
                result[item['name']] = item.get('value')
        return result
    if document.get('spdxVersion') == 'SPDX-2.3':
        annotations = document.get('annotations', [])
        if not isinstance(annotations, list):
            return {}
        matches = [a for a in annotations if isinstance(a, dict) and isinstance(a.get('comment'), str)
                   and a['comment'].startswith(_PACKPILOT_ANNOTATION_PREFIX)]
        if len(matches) != 1:
            return {}
        try:
            result = json.loads(matches[0]['comment'][len(_PACKPILOT_ANNOTATION_PREFIX):])
        except (ValueError, TypeError):
            return {}
        return result if isinstance(result, dict) else {}
    return {}


def _sbom_shipped_files(document: dict[str, Any]) -> list[dict[str, Any]]:
    if document.get('bomFormat') == 'CycloneDX':
        result = []
        for component in document.get('components', []):
            if not isinstance(component, dict) or component.get('type') != 'file':
                continue
            props = component.get('properties', [])
            prop_map = {p.get('name'): p.get('value') for p in props if isinstance(p, dict)} if isinstance(props, list) else {}
            if prop_map.get('packpilot:origin') != 'distribution':
                continue
            hashes = component.get('hashes', [])
            sha = [h.get('content') for h in hashes if isinstance(h, dict) and h.get('alg') == 'SHA-256'] if isinstance(hashes, list) else []
            try:
                size = int(prop_map.get('packpilot:size', ''))
            except (TypeError, ValueError):
                size = -1
            result.append({'path': component.get('name'), 'size': size, 'sha256': sha[0] if len(sha) == 1 else None})
        return result
    if document.get('spdxVersion') == 'SPDX-2.3':
        meta = _packpilot_sbom_metadata(document)
        rows = meta.get('shipped_files')
        return rows if isinstance(rows, list) else []
    return []


_SBOM_SCHEMAS = {
    'cyclonedx': ('cyclonedx-bom-1.5.schema.json', '2d956c1d05c092695457a91f3b5c57c749793c013ec224a0935807cfc8ae4480'),
    'spdx': ('spdx-schema-2.3.json', '239208b7ac287b3cf5d9a9af23f9d69863971102a5e1587a27a398b43490b89b'),
}


def _upstream_sbom_schema_issues(document: dict[str, Any], kind: str) -> list[str]:
    """Validate offline against pinned upstream Draft 7 schemas; never fetch refs."""
    filename, expected_hash = _SBOM_SCHEMAS[kind]
    schema_path = Path(__file__).resolve().parents[1] / 'schemas' / 'sbom' / filename
    try:
        raw = schema_path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected_hash:
            return ['Upstream SBOM şeması SHA-256 doğrulamasından geçemedi']
        schema = json.loads(raw)
        from jsonschema import Draft7Validator, FormatChecker
        Draft7Validator.check_schema(schema)
        validator = Draft7Validator(schema, format_checker=FormatChecker())
        errors = sorted(validator.iter_errors(document), key=lambda error: (list(map(str, error.absolute_path)), error.message))
        return [f"Upstream {kind} şema hatası ({'/'.join(map(str, error.absolute_path)) or '$'}): {error.message[:240]}"
                for error in errors[:50]]
    except (OSError, ValueError, ImportError, TypeError) as exc:
        return [f'Upstream SBOM şeması doğrulanamadı: {type(exc).__name__}']


def validate_sbom_structure(document: dict[str, Any]) -> list[str]:
    """Validate PackPilot's profile and the pinned upstream JSON Schema."""
    issues: list[str] = []
    if not isinstance(document, dict):
        return ['SBOM kök nesnesi geçersiz']
    if document.get('bomFormat') == 'CycloneDX':
        allowed = {'bomFormat', 'specVersion', 'serialNumber', 'version', 'metadata', 'components',
                   'services', 'externalReferences', 'dependencies', 'compositions', 'vulnerabilities',
                   'annotations', 'properties', 'signature'}
        if set(document) - allowed:
            issues.append('CycloneDX standardı dışı üst düzey alan')
        if document.get('specVersion') != '1.5' or type(document.get('version')) is not int or document['version'] < 1:
            issues.append('CycloneDX sürüm alanları geçersiz')
        metadata = document.get('metadata')
        if not isinstance(metadata, dict):
            issues.append('CycloneDX metadata alanı eksik')
        else:
            component = metadata.get('component')
            if (not isinstance(component, dict) or component.get('type') != 'application'
                    or not isinstance(component.get('name'), str) or not component['name'].strip()
                    or not isinstance(component.get('version'), str) or not component['version'].strip()):
                issues.append('CycloneDX uygulama bileşeni geçersiz')
            props = metadata.get('properties', [])
            if not isinstance(props, list) or any(not isinstance(p, dict) or set(p) != {'name', 'value'}
                                                  or not isinstance(p['name'], str) or not isinstance(p['value'], str)
                                                  for p in props):
                issues.append('CycloneDX metadata.properties geçersiz')
            elif len({p['name'] for p in props}) != len(props):
                issues.append('CycloneDX metadata.properties yineleniyor')
        components = document.get('components', [])
        if not isinstance(components, list):
            issues.append('CycloneDX components listesi geçersiz')
        else:
            refs = set()
            for component in components:
                if (not isinstance(component, dict) or component.get('type') not in _CYCLONEDX_COMPONENT_TYPES
                        or not isinstance(component.get('name'), str) or not component['name'].strip()):
                    issues.append('CycloneDX bileşen kaydı geçersiz')
                    continue
                ref = component.get('bom-ref')
                if ref is not None:
                    if not isinstance(ref, str) or not ref or ref in refs:
                        issues.append('CycloneDX bom-ref eksik veya yineleniyor')
                    refs.add(ref)
                if component.get('type') == 'file':
                    hashes = component.get('hashes')
                    if (not isinstance(hashes, list) or sum(1 for h in hashes if isinstance(h, dict)
                            and h.get('alg') == 'SHA-256' and isinstance(h.get('content'), str)
                            and re.fullmatch(r'[0-9a-f]{64}', h['content'])) != 1):
                        issues.append('CycloneDX dağıtım dosyası SHA-256 alanı geçersiz')
                    props = component.get('properties', [])
                    if not isinstance(props, list) or any(not isinstance(p, dict) or set(p) != {'name', 'value'}
                            or not isinstance(p['name'], str) or not isinstance(p['value'], str) for p in props):
                        issues.append('CycloneDX dosya özellikleri geçersiz')
        issues.extend(_upstream_sbom_schema_issues(document, 'cyclonedx'))
        return issues
    if document.get('spdxVersion') == 'SPDX-2.3':
        allowed = {'spdxVersion', 'dataLicense', 'SPDXID', 'name', 'documentNamespace', 'creationInfo',
                   'packages', 'files', 'relationships', 'annotations', 'externalDocumentRefs',
                   'documentDescribes', 'hasExtractedLicensingInfos', 'comment'}
        if set(document) - allowed:
            issues.append('SPDX standardı dışı üst düzey alan')
        for key in ('spdxVersion', 'dataLicense', 'SPDXID', 'name', 'documentNamespace'):
            if not isinstance(document.get(key), str) or not document[key].strip():
                issues.append('SPDX zorunlu alanı geçersiz: ' + key)
        if document.get('dataLicense') != 'CC0-1.0' or document.get('SPDXID') != 'SPDXRef-DOCUMENT':
            issues.append('SPDX belge lisansı veya kimliği geçersiz')
        namespace = document.get('documentNamespace')
        if isinstance(namespace, str) and not re.fullmatch(r'https?://[^\s]+', namespace):
            issues.append('SPDX documentNamespace geçersiz')
        creation = document.get('creationInfo')
        if (not isinstance(creation, dict) or not isinstance(creation.get('created'), str)
                or not isinstance(creation.get('creators'), list) or not creation['creators']
                or any(not isinstance(c, str) or not re.match(r'^(Person|Organization|Tool): .+', c) for c in creation['creators'])):
            issues.append('SPDX creationInfo geçersiz')
        ids = {'SPDXRef-DOCUMENT'}
        packages = document.get('packages', [])
        if not isinstance(packages, list):
            issues.append('SPDX packages listesi geçersiz')
            packages = []
        for package in packages:
            if (not isinstance(package, dict) or not all(k in package for k in
                    ('SPDXID', 'name', 'downloadLocation', 'filesAnalyzed', 'licenseConcluded', 'licenseDeclared', 'copyrightText'))
                    or not isinstance(package.get('SPDXID'), str) or not re.fullmatch(r'SPDXRef-[A-Za-z0-9.-]+', package.get('SPDXID', ''))
                    or package.get('SPDXID') in ids or not isinstance(package.get('name'), str)
                    or not isinstance(package.get('downloadLocation'), str)
                    or not isinstance(package.get('licenseConcluded'), str)
                    or not isinstance(package.get('licenseDeclared'), str)
                    or not isinstance(package.get('copyrightText'), str)
                    or not isinstance(package.get('filesAnalyzed'), bool)
                    or ('versionInfo' in package and not isinstance(package['versionInfo'], str))):
                issues.append('SPDX paket kaydı geçersiz')
                continue
            ids.add(package['SPDXID'])
        files = document.get('files', [])
        if not isinstance(files, list):
            issues.append('SPDX files listesi geçersiz')
        else:
            for file_record in files:
                if (not isinstance(file_record, dict) or not all(k in file_record for k in
                        ('SPDXID', 'fileName', 'checksums', 'licenseConcluded', 'copyrightText'))
                        or not isinstance(file_record.get('SPDXID'), str)
                        or not re.fullmatch(r'SPDXRef-[A-Za-z0-9.-]+', file_record.get('SPDXID', ''))
                        or file_record.get('SPDXID') in ids or not isinstance(file_record.get('fileName'), str)
                        or not isinstance(file_record.get('checksums'), list)
                        or not isinstance(file_record.get('licenseConcluded'), str)
                        or not isinstance(file_record.get('copyrightText'), str)):
                    issues.append('SPDX dosya kaydı geçersiz')
                    continue
                ids.add(file_record['SPDXID'])
                if sum(1 for c in file_record['checksums'] if isinstance(c, dict)
                       and c.get('algorithm') == 'SHA256' and isinstance(c.get('checksumValue'), str)
                       and re.fullmatch(r'[0-9a-f]{64}', c['checksumValue'])) != 1:
                    issues.append('SPDX dosya SHA256 kaydı geçersiz')
        annotations = document.get('annotations', [])
        if not isinstance(annotations, list) or any(
                not isinstance(a, dict) or a.get('annotationType') not in ('OTHER', 'REVIEW')
                or not isinstance(a.get('annotationDate'), str)
                or not isinstance(a.get('annotator'), str) or not isinstance(a.get('comment'), str)
                for a in annotations):
            issues.append('SPDX annotations alanı geçersiz')
        issues.extend(_upstream_sbom_schema_issues(document, 'spdx'))
        return issues
    return ['SBOM biçimi tanınmadı']


def build_distribution_sbom(source, distribution, *, app_name, version, architecture, kind='cyclonedx') -> dict[str, Any]:
    """Build standard CycloneDX 1.5 or SPDX 2.3 SBOM with distribution evidence."""
    if architecture not in ('x86', 'x64', 'arm64'):
        raise SecurityError('SBOM mimarisi geçersiz.')
    if kind not in ('spdx', 'cyclonedx'):
        raise SecurityError('SBOM biçimi geçersiz.')
    shipped = _distribution_rows(distribution)
    distribution_digest = _distribution_digest(shipped)
    before = dependency_inputs_digest(source)
    generator = security.generate_spdx_sbom if kind == 'spdx' else security.generate_cyclonedx_sbom
    document = generator(source, app_name=app_name, version=version)
    if before != dependency_inputs_digest(source) or shipped != _distribution_rows(distribution):
        raise SecurityError('SBOM girdileri oluşturma sırasında değişti.')
    meta = {'packpilot:source_dependency_sha256': before,
            'packpilot:distribution_sha256': distribution_digest, 'packpilot:version': version,
            'packpilot:architecture': architecture, 'packpilot:scope': 'source-dependencies+shipped-files',
            'shipped_files': shipped}
    if kind == 'cyclonedx':
        components = document.setdefault('components', [])
        if not isinstance(components, list):
            raise SecurityError('CycloneDX bileşen listesi geçersiz.')
        for index, item in enumerate(shipped):
            components.append({'type': 'file', 'name': item['path'],
                               'bom-ref': 'packpilot-file-' + hashlib.sha256(item['path'].encode('utf-8')).hexdigest(),
                               'hashes': [{'alg': 'SHA-256', 'content': item['sha256']}],
                               'properties': [{'name': 'packpilot:origin', 'value': 'distribution'},
                                              {'name': 'packpilot:size', 'value': str(item['size'])}]})
    else:
        files = document.setdefault('files', [])
        if not isinstance(files, list):
            raise SecurityError('SPDX dosya listesi geçersiz.')
        for item in shipped:
            file_id = hashlib.sha256(item['path'].encode('utf-8')).hexdigest()
            files.append({'SPDXID': 'SPDXRef-File-' + file_id,
                          'fileName': './' + item['path'],
                          'checksums': [{'algorithm': 'SHA256', 'checksumValue': item['sha256']}],
                          'licenseConcluded': 'NOASSERTION', 'copyrightText': 'NOASSERTION',
                          'fileTypes': ['BINARY']})
    set_packpilot_sbom_metadata(document, meta)
    issues = validate_sbom_structure(document)
    if issues:
        raise SecurityError('Oluşturulan SBOM standart profil doğrulamasından geçemedi: ' + '; '.join(issues[:8]))
    return document


def validate_distribution_sbom(document: dict[str, Any], distribution, *, source=None, version=None, architecture=None) -> list[str]:
    """Validate standard SBOM structure and compare every recorded file to disk."""
    problems = validate_sbom_structure(document)
    info = _packpilot_sbom_metadata(document)
    required = ('packpilot:source_dependency_sha256', 'packpilot:distribution_sha256',
                'packpilot:version', 'packpilot:architecture', 'packpilot:scope')
    if not info or any(k not in info for k in required):
        return problems + ['PackPilot dağıtım kanıtı eksik']
    try:
        rows = _distribution_rows(distribution)
    except SecurityError as exc:
        return problems + [str(exc)]
    recorded_rows = _sbom_shipped_files(document)
    if not isinstance(recorded_rows, list) or not all(isinstance(f, dict) and isinstance(f.get('path'), str) for f in recorded_rows):
        return problems + ['SBOM dağıtım dosya listesi geçersiz']
    if document.get('spdxVersion') == 'SPDX-2.3':
        native_files = {}
        for file_record in document.get('files', []):
            if not isinstance(file_record, dict):
                continue
            filename = file_record.get('fileName', '')
            rel = filename[2:] if isinstance(filename, str) and filename.startswith('./') else filename
            checksums = file_record.get('checksums', [])
            sha_values = [c.get('checksumValue') for c in checksums if isinstance(c, dict) and c.get('algorithm') == 'SHA256'] if isinstance(checksums, list) else []
            if not isinstance(rel, str) or len(sha_values) != 1:
                problems.append('SPDX dağıtım dosyası yolu/özeti geçersiz')
                continue
            if rel in native_files:
                problems.append('SPDX yinelenen dağıtım dosyası')
            native_files[rel] = sha_values[0]
        annotation_files = {item.get('path'): item.get('sha256') for item in recorded_rows if isinstance(item, dict)}
        if native_files != annotation_files:
            problems.append('SPDX files ile PackPilot dağıtım kanıtı uyuşmuyor')
    actual = {f['path']: f for f in rows}
    recorded = {}
    for item in recorded_rows:
        try:
            rel = _safe_sbom_relative(item.get('path'))
        except (TypeError, ValueError):
            problems.append('SBOM dosya yolu geçersiz')
            continue
        if rel in recorded:
            problems.append('SBOM yinelenen dosya kaydı')
        recorded[rel] = item
    for rel in sorted(set(actual) - set(recorded)):
        problems.append('SBOM dışında dosya: ' + rel)
    for rel in sorted(set(recorded) - set(actual)):
        problems.append('SBOM dosyası dağıtımda yok: ' + rel)
    for rel in sorted(set(actual) & set(recorded)):
        item = recorded[rel]
        if (item.get('sha256') != actual[rel]['sha256'] or type(item.get('size')) is not int
                or item.get('size') != actual[rel]['size']):
            problems.append('SHA-256/boyut uyuşmuyor: ' + rel)
    if info.get('packpilot:distribution_sha256') != _distribution_digest(rows):
        problems.append('Dağıtım özeti uyuşmuyor')
    if source is not None:
        try:
            expected = dependency_inputs_digest(source)
        except (OSError, ValueError):
            expected = None
        if info.get('packpilot:source_dependency_sha256') != expected:
            problems.append('Bağımlılık özeti uyuşmuyor')
    if version is not None and info.get('packpilot:version') != version:
        problems.append('Sürüm uyuşmuyor')
    if info.get('packpilot:architecture') not in ('x86', 'x64', 'arm64') or (architecture is not None and info.get('packpilot:architecture') != architecture):
        problems.append('Mimari uyuşmuyor')
    return problems
