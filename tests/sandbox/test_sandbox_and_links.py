import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

import pytest
from packpilot_core.errors import IsolationError
from packpilot_core.services import sandbox_build as sb
from portable_exe_support import distribution_inventory
from process_file_lock import exclusive_state_lock
from tests.fixtures.pe_structure_fixture import structured_pe


@pytest.fixture
def inputs(tmp_path):
    source=tmp_path/'source'; sdk=tmp_path/'sdk'; source.mkdir(); sdk.mkdir()
    (source/'main.rs').write_text('fn main() {}')
    (sdk/'compiler.exe').write_bytes(b'fixture tool; never executed')
    plan=dict(schema=1,source_sha256=sb.fingerprint(source),sdk_sha256=sb.fingerprint(sdk),
              tool='compiler.exe',args=['--release'],output_dir='dist',entry='Demo.exe',architecture='x64')
    return source,sdk,plan,tmp_path/'candidate'


def test_configuration_maps_only_reviewed_copies(tmp_path):
    folders=[tmp_path/x for x in ['source & review','sdk','control','out']]
    for folder in folders: folder.mkdir()
    xml=ET.fromstring(sb.sandbox_xml(*folders))
    assert xml.findtext('Networking')=='Disable'
    assert xml.findtext('ClipboardRedirection')=='Disable'
    assert xml.findtext('ProtectedClient')=='Enable'
    assert [m.findtext('ReadOnly') for m in xml.findall('MappedFolders/MappedFolder')]==['true','true','true','false']
    assert [m.findtext('HostFolder') for m in xml.findall('MappedFolders/MappedFolder')]==list(map(str,folders))
    with pytest.raises(IsolationError): sb.sandbox_xml(folders[0],folders[0],*folders[2:])


@pytest.mark.parametrize('field,value',[('tool','../a.exe'),('entry','C:/x.exe'),('output_dir','../dist'),('entry','a.dll'),('architecture','mips'),('args','bad')])
def test_bad_plan(inputs,field,value):
    plan=inputs[2]; plan[field]=value
    with pytest.raises(ValueError): sb._plan(plan)


def test_requires_consent_before_launch(inputs,monkeypatch):
    monkeypatch.setattr(sb,'_windows_cli',lambda:pytest.fail('WSB launch before consent'))
    with pytest.raises(IsolationError,match='onay'): sb.run_isolated_build(*inputs)


def test_non_windows_no_fallback(inputs):
    if os.name=='nt': pytest.skip('Non-Windows guard')
    with pytest.raises(IsolationError,match='ana sistemde'): sb.run_isolated_build(*inputs,approved=True)


def test_unavailable_sandbox_cli_never_runs_a_host_build(inputs,monkeypatch):
    def unavailable():
        raise IsolationError('Windows Sandbox CLI (wsb.exe) bulunamadı; ana sistemde derleme yapılmadı.')
    def forbidden(*args,**kwargs):
        pytest.fail('Sandbox yokken ana sistem alt süreci başlatıldı')
    monkeypatch.setattr(sb,'_windows_cli',unavailable)
    monkeypatch.setattr(sb.subprocess,'run',forbidden)
    monkeypatch.setattr(sb.subprocess,'Popen',forbidden)
    with pytest.raises(IsolationError,match='ana sistemde derleme yapılmadı'):
        sb.run_isolated_build(*inputs,approved=True)


def test_rejects_changed_pinned_source(inputs,tmp_path):
    source,_,plan,_=inputs
    (source/'main.rs').write_text('modified')
    with pytest.raises(IsolationError,match='eşleşmiyor'): sb._copy_pinned(source,tmp_path/'copy',plan['source_sha256'])


@pytest.mark.parametrize('name',['.env','.npmrc','secret.key','cert.pfx','.git/config','id_ed25519'])
def test_sensitive_paths_rejected(inputs,name):
    source=inputs[0]; p=source/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_text('fixture')
    with pytest.raises(ValueError): sb.fingerprint(source)


def fake_backend(monkeypatch,tmp_path,*,machine=0x8664,fail_stop=False,with_result=True):
    commands=[]; calls=[]; quarantines=[]
    monkeypatch.setattr(sb,'_windows_cli',lambda:'official-wsb.exe')
    def run(cmd,**kwargs):
        commands.append(cmd); work=kwargs['cwd']
        if cmd[1]=='start':
            quarantines.append(work)
            assert (work/'source'/'main.rs').is_file()
            if with_result:
                out=work/'out'; (out/'payload').mkdir()
                (out/'payload'/'Demo.exe').write_bytes(structured_pe(machine))
                (out/'payload'/'runtime.dll').write_bytes(b'fixture')
                (out/'build.log').write_text('guest log')
                (out/'result.json').write_text('{"exit_code":0}')
        if cmd[1]=='stop' and fail_stop: raise subprocess.CalledProcessError(1,cmd)
        return subprocess.CompletedProcess(cmd,0,cmd[3].encode(),b'')
    class Connection:
        def poll(self): return 0
    def popen(cmd,**kwargs): calls.append(cmd); return Connection()
    monkeypatch.setattr(sb.subprocess,'run',run); monkeypatch.setattr(sb.subprocess,'Popen',popen)
    return commands,calls,quarantines


def test_simulated_candidate_only_after_own_session_stop(inputs,monkeypatch,tmp_path):
    commands,calls,quarantines=fake_backend(monkeypatch,tmp_path)
    result=sb.run_isolated_build(*inputs,approved=True)
    assert [cmd[1] for cmd in commands]==['start','stop']
    assert commands[0][3]==commands[1][3]==calls[0][3]
    assert not quarantines[0].exists()
    assert result['status']=='untrusted_candidate' and not result['publication_authorized'] and not result['acceptance_verified']
    assert [r['path'] for r in result['inventory']]==['Demo.exe','runtime.dll']
    assert (inputs[3]/'payload'/'runtime.dll').read_bytes()==b'fixture'
    assert (inputs[0]/'main.rs').read_text()=='fn main() {}'


def test_stop_failure_never_delivers(inputs,monkeypatch,tmp_path):
    _,_,quarantines=fake_backend(monkeypatch,tmp_path,fail_stop=True)
    with pytest.raises(IsolationError,match='kapanışı belirsiz'): sb.run_isolated_build(*inputs,approved=True)
    assert not inputs[3].exists() and quarantines[0].exists()
    # This is a fake session, not a real mapped folder.
    import shutil; shutil.rmtree(quarantines[0])


def test_wrong_architecture_rejected(inputs,monkeypatch,tmp_path):
    _,_,quarantines=fake_backend(monkeypatch,tmp_path,machine=0x14c)
    with pytest.raises(IsolationError,match='mimarisi'): sb.run_isolated_build(*inputs,approved=True)
    assert not inputs[3].exists()
    import shutil; shutil.rmtree(quarantines[0])


def test_preexisting_output_rejected_before_start(inputs,monkeypatch,tmp_path):
    source,_,plan,_=inputs
    (source/'dist').mkdir(); (source/'dist'/'old.exe').write_bytes(b'old')
    plan['source_sha256']=sb.fingerprint(source)
    commands,_,_=fake_backend(monkeypatch,tmp_path)
    with pytest.raises(IsolationError,match='önceden'): sb.run_isolated_build(*inputs,approved=True)
    assert commands==[]


def test_cancel_stops_only_owned_session(inputs,monkeypatch,tmp_path):
    commands,_,quarantines=fake_backend(monkeypatch,tmp_path,with_result=False)
    answers=iter([False,True])
    with pytest.raises(IsolationError,match='iptal'): sb.run_isolated_build(*inputs,approved=True,cancelled=lambda:next(answers))
    assert [c[1] for c in commands]==['start','stop'] and commands[0][3]==commands[1][3]
    import shutil; shutil.rmtree(quarantines[0])


def test_distribution_rejects_hardlink(tmp_path):
    outside=tmp_path/'outside'; outside.write_bytes(b'not ours')
    payload=tmp_path/'payload'; payload.mkdir()
    try: (payload/'runtime.dll').hardlink_to(outside)
    except OSError: pytest.skip('Host does not support hardlinks')
    with pytest.raises(ValueError,match='bağlantılı'): distribution_inventory(payload)
    assert outside.read_bytes()==b'not ours'


def test_lock_rejects_hardlink_without_touching_external(tmp_path):
    outside=tmp_path/'outside'; outside.write_bytes(b'original')
    target=tmp_path/'state'; alias=tmp_path/'state.lock'
    try: alias.hardlink_to(outside)
    except OSError: pytest.skip('Host does not support hardlinks')
    with pytest.raises(ValueError):
        with exclusive_state_lock(target): pytest.fail('Hardlinked lock acquired')
    assert outside.read_bytes()==b'original'


@pytest.mark.parametrize('version',['0.9',None])
def test_audit_wrong_or_missing_version_is_not_clean(tmp_path,monkeypatch,version):
    from types import SimpleNamespace
    from packpilot_core.services import security_service as security
    (tmp_path/'requirements.txt').write_text('demo==1.2\n')
    monkeypatch.setattr('shutil.which',lambda name:'/approved/pip-audit')
    answer={'name':'demo','vulns':[]}
    if version is not None: answer['version']=version
    monkeypatch.setattr(security.subprocess,'run',lambda *args,**kw:SimpleNamespace(stdout=json.dumps({'dependencies':[answer]}),returncode=0))
    report=security.run_online_cve_audit(tmp_path,allow_network=True)
    assert report['completed'] is False and report['errors']


def test_audit_changed_lock_not_clean(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from packpilot_core.services import security_service as security
    requirements=tmp_path/'requirements.txt'; requirements.write_text('demo==1.2\n')
    monkeypatch.setattr('shutil.which',lambda name:'/approved/pip-audit')
    def run(*args,**kw):
        requirements.write_text('demo==1.3\n')
        return SimpleNamespace(stdout=json.dumps({'dependencies':[{'name':'demo','version':'1.2','vulns':[]}]}),returncode=0)
    monkeypatch.setattr(security.subprocess,'run',run)
    assert security.run_online_cve_audit(tmp_path,allow_network=True)['completed'] is False


def test_audit_binds_exact_lock_hash(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from packpilot_core.services import security_service as security
    requirements=tmp_path/'requirements.txt'; requirements.write_text('demo==1.2\n')
    monkeypatch.setattr('shutil.which',lambda name:'/approved/pip-audit')
    monkeypatch.setattr(security.subprocess,'run',lambda *args,**kw:SimpleNamespace(stdout=json.dumps({'dependencies':[{'name':'demo','version':'1.2.0','vulns':[]}]}),returncode=0))
    report=security.run_online_cve_audit(tmp_path,allow_network=True)
    assert report['completed'] is True
    assert report['inputs']==[{'path':'requirements.txt','sha256':security.streaming_sha256(requirements),'tool':'pip-audit'}]


def test_unknown_started_session_retains_quarantine(inputs,monkeypatch,tmp_path):
    commands,_,quarantines=fake_backend(monkeypatch,tmp_path)
    original=sb.subprocess.run
    def run(cmd,**kw):
        result=original(cmd,**kw)
        if cmd[1]=='start': result.stdout=b'unknown session'
        return result
    monkeypatch.setattr(sb.subprocess,'run',run)
    with pytest.raises(IsolationError,match='kapanışı belirsiz'): sb.run_isolated_build(*inputs,approved=True)
    assert not inputs[3].exists() and quarantines[0].exists()
    assert commands[0][3]==commands[1][3]
    import shutil; shutil.rmtree(quarantines[0])
