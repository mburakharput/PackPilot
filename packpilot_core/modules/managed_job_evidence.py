"""Recheck local evidence, never promote stored success flags into proof.

This is a read-only view shared by Release Center and automatic continuation.
Remote release state is deliberately not inferred from a local ledger.
"""
from pathlib import Path
import subprocess
import stat
import xml.etree.ElementTree as ET
from cryptography.exceptions import InvalidSignature

from build_receipt import sha256
from common_job_workspace import state, validate


def regular_child(root, relative):
    if not isinstance(relative, str) or not relative or '\\' in relative or ':' in relative:
        raise ValueError('Kanıt dosyası yolu geçersiz')
    part = Path(relative)
    if part.is_absolute() or any(p in ('', '..', '.') for p in relative.split('/')):
        raise ValueError('Kanıt dosyası iş klasörünün içinde olmalı')
    from path_safety import reject_reparse_path
    root = reject_reparse_path(Path(root).absolute())
    path = reject_reparse_path(root / part)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not path.is_relative_to(root):
        raise ValueError('Kanıt dosyası eksik, bağlantılı veya iş dışında')
    return path


def inspect_job(path, *, app=None, trusted_key=None):
    path, owner = validate(path, app=app)
    if owner['app'] == 'generic-project':
        from generic_job_evidence import inspect_job as inspect_generic
        return inspect_generic(path)
    steps = state(path)['steps']
    verified, issues = [], []
    result = {'app': owner['app'], 'version': owner['version'], 'path': str(path),
              'recorded_steps': tuple(steps), 'verified_steps': verified, 'issues': issues,
              'remote_verification_required': bool(steps.get('draft') or steps.get('publish'))}
    try:
        source = steps.get('source', {})
        if source.get('kind') == 'local-snapshot':
            from local_delivery import recheck_inputs
            recheck_inputs(path)
        else:
            from common_job_source import recheck
            recheck(path)
        verified.append('source')
        test = steps.get('test', {})
        report = regular_child(path, test.get('report'))
        if sha256(report) != test.get('sha256'):
            raise ValueError('Test raporunun SHA-256 değeri uyuşmuyor')
        from test_recipes import describe
        recipe = describe(path / 'source', owner['app'], owner['version'])
        if not recipe.get('commands') or test.get('recipe') != recipe:
            raise ValueError('Test tarifi değişmiş veya kaydedilmemiş')
        if source.get('kind') == 'local-snapshot':
            if test.get('source_sha256') != source.get('source_sha256'):
                raise ValueError('Test ve yerel kaynak özeti uyuşmuyor')
        elif not source.get('commit') or test.get('commit') != source['commit']:
            raise ValueError('Test ve kaynak commit bilgisi uyuşmuyor')
        cases = list(ET.parse(report).getroot().iter('testcase'))
        if (not cases or type(test.get('tests')) is not int or test['tests'] != len(cases)
                or any(list(case.iter(tag)) for case in cases for tag in ('failure', 'error', 'skipped'))):
            raise ValueError('Eksik, atlanmış veya başarısız test kanıtı')
        verified.append('test')
        build = steps.get('build', {})
        artifact = regular_child(path / 'output', build.get('artifact'))
        receipt = build.get('receipt', {})
        if receipt.get('app') != owner['app'] or receipt.get('version') != owner['version']:
            raise ValueError('Derleme kanıtı başka uygulama veya sürüme ait')
        from common_artifact_receipt import verify
        verify(artifact, receipt)
        if source.get('kind') == 'local-snapshot':
            if receipt.get('source_sha256') != source.get('source_sha256'):
                raise ValueError('Paket ve yerel kaynak özeti uyuşmuyor')
        elif receipt.get('source_commit') != source['commit']:
            raise ValueError('Paket ve kaynak commit bilgisi uyuşmuyor')
        verified.append('build')
        if steps.get('sign'):
            if not trusted_key:
                raise ValueError('İmza yeniden doğrulaması için bağımsız güven anahtarı gerekli')
            from common_release_job import release_plan
            from common_release_signature_review import review
            review(release_plan(path), trusted_key)
            verified.append('sign')
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError, subprocess.SubprocessError, InvalidSignature) as exc:
        issues.append(str(exc))
    return result


def require_candidate(path, *, app, trusted_key=None):
    report = inspect_job(path, app=app, trusted_key=trusted_key)
    if not {'source', 'test', 'build'}.issubset(report['verified_steps']):
        raise ValueError('Kaynak, test ve paket kanıtları doğrulanamadı: ' + '; '.join(report['issues']))
    return report
