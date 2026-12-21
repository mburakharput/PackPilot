"""Fail-closed preflight for manually dispatched self-hosted build workflows.

This is a policy check, not a workflow runner or an authorization boundary.
It must run on reviewed workflow source from a pinned commit, before dispatch.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
from pathlib import Path


def validate_workflow_text(source: str) -> dict:
    try:
        import yaml
    except ImportError:
        raise RuntimeError('PyYAML gerekli; iş akışı doğrulanamadı') from None
    try:
        doc = yaml.safe_load(source)
    except yaml.YAMLError:
        raise ValueError('Geçersiz iş akışı YAML') from None
    if not isinstance(doc, dict):
        raise ValueError('İş akışı sözlük biçiminde olmalı')
    # PyYAML YAML 1.1 can turn an unquoted `on` key into boolean True.
    triggers = doc.get('on', doc.get(True))
    if triggers != 'workflow_dispatch' and not (isinstance(triggers, dict) and set(triggers) == {'workflow_dispatch'}):
        raise ValueError('Yalnızca workflow_dispatch tetikleyicisine izin verilir')
    if doc.get('permissions') not in ({'contents': 'read'}, 'read-all'):
        raise ValueError('İş akışı en düşük varsayılan yetkiyle çalışmalı')
    jobs = doc.get('jobs')
    if not isinstance(jobs, dict) or not jobs:
        raise ValueError('En az bir görev gerekli')
    for job_name, job in jobs.items():
        if not isinstance(job, dict):
            raise ValueError('Geçersiz görev')
        labels = job.get('runs-on')
        if labels != ['self-hosted', 'Windows', 'X64', 'paketleme-merkezi']:
            raise ValueError(f'{job_name}: güvenli özel runner etiketleri gerekli')
        if job.get('permissions') not in (None, {'contents': 'read'}, 'read-all'):
            raise ValueError(f'{job_name}: görev yetkileri çok geniş')
    return {'approved_for_manual_review': True, 'job_count': len(jobs), 'dispatched': False}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--file', required=True)
    args = parser.parse_args(argv)
    try:
        result = validate_workflow_text(Path(args.file).read_text(encoding='utf-8'))
    except (ValueError, RuntimeError, OSError) as exc:
        print(json.dumps({'approved_for_manual_review': False, 'error': str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
