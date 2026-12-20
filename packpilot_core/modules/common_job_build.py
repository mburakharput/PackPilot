"""Build and validate under one job; command success alone is insufficient."""
from pathlib import Path
from common_job_source import recheck
from common_job_workspace import state, record, invalidate
from common_local_build import execute as build
from common_artifact_receipt import create
from windows_output_stage import stage
from artifact_guard import resolve_candidate
from build_receipt import sha256
from receipt_store import store
from release_flow import kind_for


def stage_generic_candidate(source, output, app, version, evidence, *, authorized=False):
    """Deliver a technology-derived Windows candidate using exact schema=2 evidence.

    This intentionally cannot infer an installer from application names or
    release catalogs. Build and test authorization are separate prerequisites;
    staging creates no signature, draft or publication approval.
    """
    if not authorized:
        raise ValueError('Genel çıktı teslimi için açık yetki gerekli')
    if not isinstance(evidence, dict) or evidence.get('schema') != 2:
        raise ValueError('Genel çıktı teslimi için schema=2 paket kanıtı gerekli')
    if evidence.get('signed') is True or evidence.get('published') is True:
        raise ValueError('Genel çıktı adayı önceden imzalı/yayımlanmış olamaz')
    return stage(source, output, app, version, evidence=evidence)


def execute(path, *, authorized=False, runner=None):
    # Guard the deprecated job runner before it touches test/build state.
    # Registered projects must use the technology-derived generic route.
    from workflow import _reject_registered_legacy_route
    path = Path(path)
    from recovery_storage import read
    owner_file = path / '.job-owner.json'
    if owner_file.is_file() and not owner_file.is_symlink():
        saved_owner = read(owner_file)
        if isinstance(saved_owner, dict) and isinstance(saved_owner.get('app'), str):
            _reject_registered_legacy_route(saved_owner['app'])
    if not authorized:
        raise ValueError('Yerel derleme yetkisi gerekli')
    from job_lock import operation_scope
    with operation_scope(path, operation='build'):
        return _execute(path, authorized=authorized, runner=runner)


def _execute(path, *, authorized, runner=None):
    path, owner = recheck(path)
    from packpilot_core.services.execution_engine import require_local_evidence
    require_local_evidence(path, 'build')
    invalidate(path, 'build')
    tests = state(path)['steps'].get('test')
    if not tests or tests.get('sha256') != sha256(path / tests['report']):
        raise ValueError('Doğrulanmış test kanıtı gerekli')
    from common_recipe_audit import inspect_job
    audit = inspect_job(path)
    if not audit['ready_for_build']:
        raise ValueError('Test veya derleme tarifi eksik/doğrulanmamış')
    if tests.get('recipe') != audit['test_recipe'] or tests.get('commit') != state(path)['steps']['source']['commit']:
        raise ValueError('Test tarifi veya commit değişti; yerel testleri yeniden çalıştırın')
    app, version = owner['app'], owner['version']
    kind = kind_for(app)
    if kind == 'windows':
        candidate = resolve_candidate(path / 'source', app, version)
    else:
        prefix = 'Izrota' if app == 'izrota' else 'E-Okul-Yardimcisi'
        candidate = path / 'output' / f'{prefix}-{version}-Chrome-Edge-TEST.zip'
    before = sha256(candidate) if candidate.exists() else None
    build(path / 'source', app, version, path / 'output', authorized=authorized, runner=runner)
    data = create(candidate, app, version, before_sha256=before, commit=tests['commit'])
    if kind == 'windows':
        artifact, _ = stage(candidate, path / 'output', app, version)
        data = create(artifact, app, version, commit=tests['commit'])
        # Replace the basic receipt only with the same independently checked bytes.
        from recovery_storage import write
        write(artifact.with_name(artifact.name + '.receipt.json'), data)
    else:
        artifact = candidate
        store(artifact, data)
    record(path, 'build', {'artifact': artifact.name, 'receipt': data})
    return data
