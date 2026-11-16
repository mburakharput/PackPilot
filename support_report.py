"""Support export by allowlist: no raw logs, paths, commands, keys or environment."""
import json
from pathlib import Path
import platform
import re

_CODES = re.compile(r'\b(?:WinError\s*\d{1,5}|(?:TS|CS|MSB|NU|NETSDK)\d{3,6})\b', re.I)
_APP = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z')


def build(version, app, result, lines=(), *, job=None):
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Destek raporu için uygulama sürümü gerekli')
    if not isinstance(app, str) or not _APP.fullmatch(app):
        app = 'custom-project'
    if type(result) is not int:
        raise ValueError('Destek raporu için gerçek çıkış kodu gerekli')
    # Arbitrary stdout cannot be reliably scrubbed of all secrets. Do not export it.
    codes = sorted({match.group(0).upper() for line in lines
                    for match in _CODES.finditer(str(line)[:16384])})[:30]
    report = {'schema': 1, 'version': version, 'application': app, 'exit_code': result,
              'runtime': {'system': platform.system(), 'python': platform.python_version()},
              'error_codes': codes, 'verified_steps': [], 'evidence_status': 'not-inspected',
              'release_authorized': False,
              'privacy': 'Raw logs, commands, environment, file paths and key material excluded.'}
    if job is not None:
        from managed_job_evidence import inspect_job
        try:
            evidence = inspect_job(job)
            report['verified_steps'] = [name for name in evidence['verified_steps']
                if name in {'source', 'test', 'build', 'sign', 'draft', 'publish', 'remote_verify'}]
            report['evidence_status'] = 'issues-found' if evidence['issues'] else 'checked'
        except (OSError, ValueError, KeyError, TypeError):
            report['evidence_status'] = 'verification-failed'
    return report


def save(path, report):
    from local_source_prepare import _path_has_link_component
    path = Path(path)
    if _path_has_link_component(path):
        raise ValueError('Destek raporu yolu bağlantı içeremez')
    # A newly selected name avoids silently replacing another report or source file.
    with path.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
