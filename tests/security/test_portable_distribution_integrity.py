"""Exercise actual staging, managed ledger, and local delivery adoption."""
import json
from pathlib import Path
import pytest
from build_receipt import sha256
from tests.fixtures.pe_structure_fixture import structured_pe
from portable_exe_support import distribution_inventory, stage_portable_delivery
from generic_job_evidence import begin, finish, verify_delivery, inspect_job
from generic_exe import verified_result_receipt
from common_job_workspace import state


def staged_payload(tmp_path, *, nested=True):
    src = tmp_path / 'payload'
    src.mkdir()
    exe = src / ('bin/tools/Demo.exe' if nested else 'Demo.exe')
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(structured_pe())
    (src / 'dist').mkdir()
    (src / 'dist' / 'resource.dat').write_bytes(b'asset')
    (src / 'runtime.dll').write_bytes(b'runtime')
    out = tmp_path / 'out'; out.mkdir()
    staged = stage_portable_delivery(artifact=exe, payload_dir=src, output_root=out,
              app_name='Demo', version='1.0.0', architecture='x64', technology='rust')
    proof = {key: staged[key] for key in ('inventory','inventory_sha256','entry','file_count','exe_size','output_kind')}
    return staged, proof, out


def managed(tmp_path):
    staged, proof, out = staged_payload(tmp_path)
    source = tmp_path / 'source'; source.mkdir(); (source / 'main.rs').write_text('fn main(){}')
    ctx = begin(tmp_path / 'Jobs', source, '1.0.0', 'rust', {'app_id':'demo', 'name':'Demo'}, emit=lambda _: None)
    artifact = staged['target_exe']
    receipt = {'schema':2,'artifact':artifact.name,'sha256':sha256(artifact),'source_sha256':ctx['sha256'],
               'version':'1.0.0','delivery_mode':'portable_exe','tests_passed':False,
               'delivery':{'app_id':'demo','name':'Demo','version':'1.0.0','format':'portable'},'portable_delivery':proof}
    return staged, receipt, ctx, out


def test_full_payload_preserved_and_rechecked(tmp_path):
    staged, receipt, ctx, _ = managed(tmp_path)
    assert {r['path'] for r in receipt['portable_delivery']['inventory']} == {'bin/tools/Demo.exe','dist/resource.dat','runtime.dll'}
    job = finish(ctx, staged['target_exe'], receipt, tested=False)
    receipt['managed_job'] = str(job)
    assert (job/'output/bin/tools/Demo.exe').is_file()
    assert (job/'output/dist/resource.dat').read_bytes() == b'asset'
    assert verify_delivery(staged['target_exe'],receipt,required=True) == job
    assert state(job)['steps']['build']['portable_entry'] == 'bin/tools/Demo.exe'
    (job/'output/runtime.dll').write_bytes(b'changed')
    assert 'build' not in inspect_job(job)['verified_steps']
    with pytest.raises(ValueError): verify_delivery(staged['target_exe'],receipt,required=True)


@pytest.mark.parametrize('change',['edit','missing','extra'])
def test_local_delivery_rejects_changed_dependency(tmp_path, change):
    staged, receipt, _, out = managed(tmp_path)
    receipts = out / '.pilotage-receipts'; receipts.mkdir()
    (receipts/(staged['target_dir'].name+'.json')).write_text(json.dumps(receipt))
    result = {'artifact':str(staged['target_exe']),'sha256':receipt['sha256']}
    assert verified_result_receipt(result)[0] == staged['target_exe']
    root = staged['portable_dir']
    if change == 'edit': (root/'runtime.dll').write_bytes(b'changed')
    elif change == 'missing': (root/'runtime.dll').unlink()
    else: (root/'extra.dll').write_bytes(b'extra')
    with pytest.raises(ValueError): verified_result_receipt(result)


def test_old_incomplete_portable_receipt_rejected(tmp_path):
    staged, receipt, ctx, _ = managed(tmp_path)
    del receipt['portable_delivery']['entry']
    with pytest.raises(ValueError): finish(ctx, staged['target_exe'], receipt, tested=False)
    assert 'build' not in state(ctx['job'])['steps']


def test_distribution_rejects_link(tmp_path):
    root=tmp_path/'root'; root.mkdir(); external=tmp_path/'outside'; external.write_bytes(b'x')
    try: (root/'resource.dll').symlink_to(external)
    except OSError: pytest.skip('Symbolic links unavailable')
    with pytest.raises(ValueError): distribution_inventory(root)


@pytest.mark.parametrize('name',['CON.txt','bad:name','bad.','bad '])
def test_distribution_rejects_windows_unsafe_names(tmp_path,name):
    import os
    if os.name=='nt': pytest.skip('Windows prevents these names at creation')
    (tmp_path/name).write_bytes(b'x')
    with pytest.raises(ValueError): distribution_inventory(tmp_path)


def test_distribution_rejects_case_collision(tmp_path):
    import os
    if os.name=='nt': pytest.skip('Windows default filesystem case folds these names')
    (tmp_path/'A.dll').write_bytes(b'x'); (tmp_path/'a.dll').write_bytes(b'y')
    with pytest.raises(ValueError): distribution_inventory(tmp_path)


@pytest.mark.parametrize('operation,retry,remaining',[
    ('generic-build:source','source',[]),
    ('generic-build:test','test',['source']),
    ('generic-build:build','test',['source']),
    ('generic-build:package','build',['source','test']),
])
def test_interrupted_generic_phase_recovers_only_with_approval(tmp_path, operation, retry, remaining):
    import subprocess, sys
    from common_job_workspace import create, record
    from job_lock import operation_status, recover_local
    job = create(tmp_path/'Jobs','generic-project','1.0.0')
    for step in ('source','test','build'): record(job,step,{'synthetic':True})
    script = 'from job_lock import locked\nimport sys,os\nwith locked(sys.argv[1],operation=sys.argv[2]): os._exit(0)'
    subprocess.run([sys.executable,'-c',script,str(job),operation],check=True)
    marker = operation_status(job)
    assert marker['local_retry_candidate']
    with pytest.raises(ValueError): recover_local(job,marker['marker_sha256'])
    assert operation_status(job)['marker_present']
    result = recover_local(job,marker['marker_sha256'],processes_stopped=True)
    assert result['retry_stage']==retry and result['new_build_required']
    assert not result['execution_authorized'] and not result['publication_authorized']
    assert list(state(job)['steps']) == remaining
    assert not operation_status(job)['marker_present']


def test_generic_phase_transition_rejects_unleased_and_preserves_lock(tmp_path):
    from common_job_workspace import create
    from job_lock import locked, operation_status
    from packpilot_core.managed_lease import advance_generic_phase
    job=create(tmp_path/'Jobs','generic-project','1.0.0')
    with pytest.raises(ValueError): advance_generic_phase(job,'generic-build:test')
    with locked(job,operation='generic-build:source'):
        old=operation_status(job)
        with pytest.raises(ValueError): advance_generic_phase(job,'generic-build:package')
        advance_generic_phase(job,'generic-build:test')
        assert operation_status(job)['marker_sha256'] != old['marker_sha256']
        advance_generic_phase(job,'generic-build:package')
    assert not operation_status(job)['marker_present']
