"""Clone to a fresh managed job; pin the exact commit before any local execution."""
import re
import subprocess
from common_job_workspace import create, record, validate
from github_sync import sync, run


def prepare(jobs, app, version):
    path = create(jobs, app, version)
    try:
        sync(app, path / 'source')
        commit = run('git', 'rev-parse', 'HEAD', cwd=path / 'source')
        if not re.fullmatch(r'[0-9a-f]{40}', commit):
            raise ValueError('Commit kimliği geçersiz')
        record(path, 'source', {'commit': commit})
    except Exception:
        # Only the fresh path created above is eligible for failure cleanup.
        # Refuse links/key material rather than following anything from a checkout.
        import shutil
        from recovery_storage import write
        checked, owner = validate(path, app, version)
        safe = all(not p.is_symlink() and not p.is_junction() and p.suffix.lower() not in ('.key', '.pem', '.pfx', '.p12')
                   for p in checked.rglob('*'))
        if safe and checked.parent == __import__('pathlib').Path(jobs).absolute():
            write(checked.parent / (checked.name + '.failed.json'), {'owner': owner, 'source_preparation_failed': True}, exclusive=True)
            shutil.rmtree(checked)
        raise
    return path


def recheck(path):
    from common_job_workspace import state
    path, owner = validate(path)
    expected = state(path)['steps'].get('source', {}).get('commit')
    if not expected or run('git', 'rev-parse', 'HEAD', cwd=path / 'source') != expected:
        raise ValueError('Kaynak commit değişti')
    if run('git', 'status', '--porcelain', cwd=path / 'source'):
        raise ValueError('İş kaynakları değişmiş')
    return path, owner
