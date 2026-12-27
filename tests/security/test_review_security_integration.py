"""Denetim 02: real release verifier, nested inventories and fail-closed audit.
External programs and GitHub are simulated, not live acceptance evidence.
"""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, PublicFormat, NoEncryption
from packpilot_core.errors import SecurityError, ReleaseError, IsolationError
from packpilot_core.services import security_service as security
from packpilot_core.services.release_manager import evaluate_prerelease_checklist, build_channel_and_arch_metadata
from packpilot_core.services.dependency_graph import analyze_project_graph


def test_nested_sbom_deduplicates_pinned_dependencies(tmp_path):
    app = tmp_path / 'desktop' / 'src-tauri'; app.mkdir(parents=True)
    (app / 'Cargo.lock').write_text('version = 3\n[[package]]\nname="demo"\nversion="1.0.0"\n')
    (app.parent / 'package-lock.json').write_text(json.dumps({'packages': {'': {}, 'node_modules/@scope/lib': {'version': '2.1.0'}}}))
    (tmp_path / 'requirements.txt').write_text('foo>=1.0\nbar==2.0\n')
    cdx = security.generate_cyclonedx_sbom(tmp_path, app_name='app', version='1.0.0')
    got = {(c['name'], c['version']) for c in cdx['components']}
    assert got == {('demo','1.0.0'), ('@scope/lib','2.1.0'), ('foo','unspecified'), ('bar','2.0')}
    spdx = security.generate_spdx_sbom(tmp_path, app_name='app', version='1.0.0')
    assert spdx['documentNamespace'] and all(p['filesAnalyzed'] is False for p in spdx['packages'])


def test_malformed_lock_is_not_empty_clean_inventory(tmp_path):
    (tmp_path / 'Cargo.lock').write_text('[[bad')
    with pytest.raises(SecurityError): security.generate_cyclonedx_sbom(tmp_path, app_name='a', version='1')


@pytest.mark.parametrize('answer,code,expected', [
    ('{}', 0, False),
    ('{"dependencies": [{"name":"a","version":"1.0","vulns":[],"skip_reason":"unavailable"}]}', 0, False),
    ('{"dependencies": [{"name":"a","version":"1.0","vulns":[]}]}', 1, False),
    ('{"dependencies": [{"name":"a","version":"1.0","vulns":[]},{"name":"transitive","version":"2.0","vulns":[]}]}', 0, True),
    ('{"dependencies": [{"name":"a","version":"1.0","vulns":[{"id":"CVE-test"}]}]}', 1, True),
])
def test_online_audit_reports_actual_success_and_errors(tmp_path, monkeypatch, answer, code, expected):
    nested=tmp_path/'nested'; nested.mkdir(); (nested/'requirements.txt').write_text('a==1.0\n')
    monkeypatch.setattr('shutil.which', lambda name: '/test/tool')
    def run(cmd, **kw):
        assert Path(kw['cwd']) != nested
        assert '--no-deps' not in cmd and '--disable-pip' in cmd
        assert Path(cmd[cmd.index('-r')+1]).read_text() == 'a==1.0\n'
        return SimpleNamespace(stdout=answer, returncode=code)
    monkeypatch.setattr(security.subprocess, 'run', run)
    r=security.run_online_cve_audit(tmp_path, allow_network=True)
    assert r['completed'] is expected
    if expected:
        assert r['coverage'][0]['direct_count'] == 1
        if 'transitive' in answer:
            assert r['coverage'][0]['resolved_count'] == 2
            assert r['coverage'][0]['transitive_count'] == 1
    if not expected: assert r['errors']


def test_online_audit_rejects_unpinned_dependency_and_no_execution(tmp_path, monkeypatch):
    (tmp_path/'requirements.txt').write_text('-r other.txt\na>=2\n')
    monkeypatch.setattr('shutil.which', lambda name: '/test/tool')
    run=Mock(side_effect=AssertionError('untrusted requirement executed'))
    monkeypatch.setattr(security.subprocess,'run',run)
    assert not security.run_online_cve_audit(tmp_path, allow_network=True)['completed']
    run.assert_not_called()


def test_rotation_rejects_wrong_app_and_even_signed_wrong_fingerprint(tmp_path):
    old=Ed25519PrivateKey.generate(); new=Ed25519PrivateKey.generate()
    key=tmp_path/'old.key'; key.write_bytes(old.private_bytes(Encoding.PEM,PrivateFormat.PKCS8,NoEncryption()))
    pub=lambda k:k.public_key().public_bytes(Encoding.PEM,PublicFormat.SubjectPublicKeyInfo)
    att=security.create_key_rotation_attestation(key,pub(new),app_id='demo')
    assert security.verify_key_rotation_attestation(att,pub(old),expected_app_id='demo')['app_id']=='demo'
    with pytest.raises(SecurityError): security.verify_key_rotation_attestation(att,pub(old),expected_app_id='other')
    att['payload']['new_fingerprint']='0'*64
    att['signature_hex']=old.sign(json.dumps(att['payload'],sort_keys=True,separators=(',',':')).encode()).hex()
    with pytest.raises(SecurityError): security.verify_key_rotation_attestation(att,pub(old),expected_app_id='demo')


def test_release_checklist_rejects_truthy_nonboolean():
    data=dict.fromkeys(('source_verified','secrets_clean','tests_passed','sha256_verified','ed25519_verified','key_continuity_verified','schema1_compatible'),True)
    assert not evaluate_prerelease_checklist(**data,user_confirmed_publish='true')['ready_for_publish']
    data['tests_passed']='false'
    assert not evaluate_prerelease_checklist(**data,user_confirmed_publish=True)['ready_for_draft']


@pytest.mark.parametrize('name,digest,size',[('../App.exe','a'*64,1),('App.exe','bad',1),('App.exe','a'*64,True),('App.exe','a'*64,0),('CON.exe','a'*64,1)])
def test_multiarch_candidate_metadata_rejects_invalid_assets(name,digest,size):
    with pytest.raises(ReleaseError): build_channel_and_arch_metadata(schema1_manifest={'schema':1},architectures={'x64':dict(name=name,sha256=digest,size=size)})


@pytest.mark.parametrize('kind', ['json5','toml'])
def test_nested_tauri_uses_existing_parser(tmp_path,kind):
    app=tmp_path/'ui'; src=app/'src-tauri'; src.mkdir(parents=True)
    (app/'package.json').write_text('{}'); (src/'Cargo.toml').write_text('[package]\nname="app"\nversion="1.0.0"\n')
    if kind=='json5': (src/'tauri.conf.json5').write_text('{"productName":"Demo",}')
    else: (src/'Tauri.toml').write_text('productName="Demo"\n')
    graph=analyze_project_graph(tmp_path)
    assert graph.delivery_units == ('Demo',)
    assert {'backend','frontend','runtime-dependency'} <= {n.role for n in graph.nodes}


def test_sandbox_rejects_overlapping_readonly_source_and_output(tmp_path):
    out=tmp_path/'output'; out.mkdir()
    with pytest.raises(IsolationError): security.generate_windows_sandbox_config(source_dir=tmp_path,output_dir=out)


@pytest.mark.parametrize('scenario',['valid','wrong_content','wrong_digest','duplicate'])
def test_actual_remote_verifier_downloads_and_hashes(tmp_path,monkeypatch,scenario):
    import release_remote_integrity as remote
    monkeypatch.setattr(remote,'recheck',lambda data:None)
    content=b'correct'; digest=hashlib.sha256(content).hexdigest(); downloaded=[]
    plan=dict(app='a',version='1.0.0',repository='owner/repo',tag='v1.0.0',files=[dict(name='a.exe',sha256=digest,size=len(content))])
    asset=dict(name='a.exe')
    if scenario=='wrong_digest': asset['digest']='sha256:'+'a'*64
    def api(*args):
        if args[0]=='api': return json.dumps(dict(id=42,tag_name=plan['tag'],draft=True,prerelease=False,assets=[asset,asset] if scenario=='duplicate' else [asset]))
        downloaded.append(True)
        (Path(args[-1])/'a.exe').write_bytes(b'changed' if scenario=='wrong_content' else content)
    if scenario=='valid': assert remote.verify(plan,draft=True,api=api)['verified'] is True
    else:
        with pytest.raises(ValueError): remote.verify(plan,draft=True,api=api)
    assert bool(downloaded)==(scenario in {'valid','wrong_content'})
