"""Synthetic, isolated regression fixtures; none are real Windows acceptance."""
import hashlib
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from packpilot_core.errors import CacheError, SecurityError, ReleaseError, ValidationError
from packpilot_core.services import build_distribution_cache as cache, security_policy as sp
from packpilot_core.services import release_set as rs, acceptance_registry as ar
from tests.fixtures.pe_structure_fixture import structured_pe
from tests.packaging.test_stage6_distribution_cache import context, dist


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_distribution_cache_rejects_replaced_root(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, 'VERIFIED_PRODUCTION_RECIPES', frozenset({('rust','1')}))
    c = cache.DistributionCache(tmp_path/'cache')
    key = cache.compute_distribution_key(context())
    c.put(key, dist(tmp_path/'source'), verified=True, adapter='rust', adapter_version='1')
    outside = tmp_path/'outside'; outside.mkdir(); (outside/key).mkdir()
    marker = outside/key/'keep.txt'; marker.write_text('keep')
    c.base.rename(c.root/'previous')
    try:
        c.base.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip('Platform bağlantı oluşturmaya izin vermiyor')
    with pytest.raises(CacheError):
        c.clear()
    assert marker.read_text() == 'keep'


def test_distribution_cache_rejects_changed_recipe_and_manifest(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, 'VERIFIED_PRODUCTION_RECIPES', frozenset({('rust','1')}))
    c = cache.DistributionCache(tmp_path/'cache')
    key = cache.compute_distribution_key(context())
    c.put(key, dist(tmp_path/'source'), verified=True, adapter='rust', adapter_version='1')
    monkeypatch.setattr(cache, 'VERIFIED_PRODUCTION_RECIPES', frozenset())
    assert c.get(key) is None


def test_distribution_cache_rejects_same_key_different_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, 'VERIFIED_PRODUCTION_RECIPES', frozenset({('rust','1')}))
    c = cache.DistributionCache(tmp_path/'cache'); key = cache.compute_distribution_key(context())
    source = dist(tmp_path/'source')
    c.put(key, source, verified=True, adapter='rust', adapter_version='1')
    (source/'app.exe').write_bytes(b'changed')
    with pytest.raises(CacheError, match='farklı'):
        c.put(key, source, verified=True, adapter='rust', adapter_version='1')
    assert (c.get(key)/'app.exe').read_bytes() != b'changed'


def test_invalid_cve_policy_and_duplicate_json_fail_closed(tmp_path):
    source = tmp_path/'source'; source.mkdir(); (source/'requirements.txt').write_text('requests==2.0\n')
    job = tmp_path/'job'; (job/'security').mkdir(parents=True)
    for raw in ('{', '{"require_clean_cve":true,"require_clean_cve":false}', '{"require_clean_cve":"true"}'):
        (job/sp.POLICY_FILE).write_text(raw)
        with pytest.raises(SecurityError):
            sp.security_gate(job, source, 'draft')
    assert sp.classify({'completed': True, 'inputs': [1], 'tools_run': []}) != 'clean'


def test_sbom_checks_size_digest_and_context(tmp_path):
    src = tmp_path/'source'; src.mkdir(); (src/'requirements.txt').write_text('requests==2.0\n')
    output = tmp_path/'app.exe'; output.write_bytes(structured_pe())
    d = sp.build_distribution_sbom(src, output, app_name='Demo', version='1.0.0', architecture='x64')
    assert not sp.validate_distribution_sbom(d, output, source=src, version='1.0.0', architecture='x64')
    file_component = next(c for c in d['components'] if c.get('type') == 'file')
    file_component['properties'][1]['value'] = '1'
    sp.set_packpilot_sbom_metadata(d, {'packpilot:distribution_sha256': 'a' * 64})
    issues = sp.validate_distribution_sbom(d, output, version='2.0.0', architecture='arm64')
    assert any('boyut' in p for p in issues)
    duplicate = dict(file_component)
    duplicate['bom-ref'] = 'duplicate-file-ref'
    d['components'].append(duplicate)
    assert any('yinelenen' in p or 'dışında' in p for p in sp.validate_distribution_sbom(d, output))


def test_sbom_rejects_hardlink(hardlink_pair, tmp_path):
    import os
    src = tmp_path/'source'; src.mkdir()
    f = tmp_path/'app.exe'; f.write_bytes(b'example'); hardlink_pair(f, tmp_path/'alias.exe')
    with pytest.raises(SecurityError):
        sp.build_distribution_sbom(src, f, app_name='Demo', version='1.0.0', architecture='x64')


@pytest.fixture
def signed(tmp_path):
    key = Ed25519PrivateKey.generate()
    pub = tmp_path/'trusted.pub'
    pub.write_bytes(key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
    def sign(data):
        raw = json.dumps(data, sort_keys=True).encode()
        document = tmp_path/'record.json'; document.write_bytes(raw)
        signature = tmp_path/'record.sig'; signature.write_text(key.sign(raw).hex(), encoding='ascii')
        return document, signature, pub
    return sign


@pytest.fixture
def variant(tmp_path, signed):
    architectures = {}
    for arch, machine in (('x86',0x14c),('x64',0x8664),('arm64',0xaa64)):
        f = tmp_path/f'Demo-{arch}.exe'; f.write_bytes(structured_pe(machine))
        triple = {'x86':'i686-pc-windows-msvc','x64':'x86_64-pc-windows-msvc',
                  'arm64':'aarch64-pc-windows-msvc'}[arch]
        dependency_name = f'Demo-{arch}.dependencies.json'
        dependency_document = {'schema':1,'architecture':arch,'target_triple':triple,
                               'dependencies':[{'name':'fixture-runtime','version':'1.0.0'}]}
        dependency_bytes = json.dumps(dependency_document,sort_keys=True).encode()
        (tmp_path/dependency_name).write_bytes(dependency_bytes)
        architectures[arch] = {'name':f.name,'target_triple':triple,
            'toolchain':{'compiler':'fixture-compiler','version':'1.0.0','sdk':'windows-fixture-1'},
            'dependency_inventory':{'name':dependency_name,'size':len(dependency_bytes),
                                    'sha256':hashlib.sha256(dependency_bytes).hexdigest()}}
    d = rs.build_release_set_payload(tmp_path,app='Demo',version='1.2.0',minimum_runtime='1.0.0',
        repository_id=42,channel='beta',architectures=architectures)
    def verify(**kw):
        args = dict(app='Demo', repository_id=42, selected_channel='beta', selected_architecture='arm64',
                    installed_version='1.1.0',installed_channel='beta')
        args.update(kw)
        return rs.verify_release_set(*signed(d), tmp_path, **args)
    return d, verify


def test_release_set_verifies_all_architectures_without_granting_authority(variant):
    d, verify = variant
    result = verify()
    assert result['candidate'] == d['architectures']['arm64']
    assert result['local_bytes_verified'] and not result['installed_architecture_verified']
    assert not result['publication_authorized'] and not result['installation_authorized']
    assert result['tag'] != 'Demo-v1.2.0'


@pytest.mark.parametrize('override', [dict(selected_channel='stable'),dict(repository_id=99),
    dict(installed_version='1.2.0'),dict(app='Other'),dict(installed_version='0.9.0'),
    dict(installed_channel='stable')])
def test_release_set_rejects_wrong_channel_repo_version_or_identity(variant, override):
    with pytest.raises(ValueError):
        variant[1](**override)


def test_release_set_requires_explicit_channel_switch(variant):
    result=variant[1](installed_channel='stable',channel_switch_approved=True)
    assert result['channel']=='beta' and result['channel_switch_approved']


def test_release_set_binds_minimum_runtime_target_triple_toolchain_and_inventory(variant):
    d,verify=variant
    assert d['minimum_runtime']=='1.0.0'
    assert d['architectures']['arm64']['target_triple']=='aarch64-pc-windows-msvc'
    assert d['architectures']['arm64']['toolchain']['compiler']=='fixture-compiler'
    assert verify()['candidate']['dependency_inventory']['sha256']==d['architectures']['arm64']['dependency_inventory']['sha256']


def test_release_set_rejects_wrong_target_triple_and_minimum_runtime(tmp_path,variant):
    d,verify=variant
    d['architectures']['arm64']['target_triple']='x86_64-pc-windows-msvc'
    with pytest.raises(ReleaseError,match='triple'):
        verify()
    d['architectures']['arm64']['target_triple']='aarch64-pc-windows-msvc'
    d['minimum_runtime']='1.1.1'
    with pytest.raises(ReleaseError,match='minimum runtime'):
        verify(installed_version='1.1.0')
    d['minimum_runtime']='1.3.0'
    with pytest.raises(ReleaseError,match='minimum runtime'):
        verify()


def test_release_set_rejects_tampered_dependency_inventory(variant,tmp_path):
    d,verify=variant
    inventory=tmp_path/d['architectures']['x86']['dependency_inventory']['name']
    inventory.write_bytes(inventory.read_bytes()+b' ')
    with pytest.raises(ReleaseError,match='envanteri değişmiş'):
        verify()


def test_release_set_wrong_pe_arch_even_with_valid_signature(tmp_path, variant):
    d, verify = variant
    f = tmp_path/'Demo-arm64.exe'; f.write_bytes(structured_pe(0x8664))
    d['architectures']['arm64']['sha256'] = _hash(f)
    with pytest.raises(ReleaseError, match='mimari'):
        verify()


def test_release_set_rejects_tampering_on_unselected_arch(tmp_path, variant):
    (tmp_path/'Demo-x86.exe').write_bytes(structured_pe(0x14c) + b'changed')
    with pytest.raises(ValueError):
        variant[1]()


def test_release_set_rejects_duplicate_names(variant):
    d, verify = variant
    d['architectures']['arm64'] = d['architectures']['x64']
    with pytest.raises(ValueError):
        verify()


def test_signed_document_tamper_rejected(tmp_path, signed):
    doc, sig, pub = signed({'schema':1})
    doc.write_text('{"schema":2}')
    with pytest.raises(ReleaseError):
        rs.signed_json(doc, sig, pub)


@pytest.fixture
def acceptance(tmp_path, signed):
    artifact = tmp_path/'app.exe'; artifact.write_bytes(structured_pe())
    ctx = dict(app='Demo',version='1.0.0',technology='rust',adapter_version='1',architecture='x64',
               source_sha256='a'*64,product_sha256=_hash(artifact),sdk_versions={'windows':'10.0'},toolchain_versions={'cargo':'1.0'})
    d = dict(schema=1,context=dict(ctx),platform='win32',windows_version='10.0.26100',machine_id='test-vm',session_id='fixture',checks={})
    for group in ar.CHECK_GROUPS.values():
        for name in group:
            log = tmp_path/(name+'.log'); log.write_text('synthetic regression fixture only')
            d['checks'][name] = dict(status='passed', log=log.name, sha256=_hash(log))
    def verify():
        return ar.review_acceptance(*signed(d), artifact, expected_context=ctx)
    return d, verify


def test_acceptance_only_attested_and_no_authority(acceptance):
    result = acceptance[1]()
    assert [r['state'] for r in result['levels']] == ['independently_attested']*3
    assert not result['real_tests_executed_here'] and not result['publication_authorized']


def test_acceptance_missing_build_cannot_promote_install(acceptance):
    d, verify = acceptance
    del d['checks']['windows_build']
    assert all(r['state']=='unverified' for r in verify()['levels'])
    assert verify()['levels'][0]['status']=='not_recorded'


@pytest.mark.parametrize('status,expected', [
    ('failed','failed'),('skipped','skipped'),('unsupported','unsupported'),
    ('environment_blocked','environment_blocked'),('not_run','not_run')])
def test_acceptance_registry_preserves_nonverified_statuses(acceptance,status,expected,tmp_path):
    d,verify=acceptance
    log_name,log_hash=None,None
    if status=='failed':
        log=tmp_path/'linker-failed.log'; log.write_text('linker unavailable',encoding='utf-8')
        log_name,log_hash=log.name,_hash(log)
    d['checks']['linker']={'status':status,'reason':'Required target tool is not available.',
                           'log':log_name,'sha256':log_hash}
    result=verify()
    assert result['checks']['linker']['status']==expected
    assert result['levels'][0]['status']==expected
    assert result['levels'][0]['state']=='unverified'
    assert result['execution_authorized'] is False and result['publication_authorized'] is False


def test_readonly_capability_matrix_binds_source_and_separates_declared_from_verified(tmp_path):
    from packpilot_core.services.acceptance_registry import build_capability_matrix
    (tmp_path/'module.py').write_text('print(1)\n',encoding='utf-8')
    first=build_capability_matrix(tmp_path,source_revision='r-stage13-test')
    python=first['technologies']['python']['targets']
    assert first['source_code_files']==1 and len(first['source_code_sha256'])==64
    assert python['x64']['support_declared'] is True
    assert python['x64']['checks']['compiler']['status']=='not_recorded'
    assert python['arm64']['support_declared'] is False
    assert python['arm64']['checks']['compiler']['status']=='unsupported'
    assert first['publication_authorized'] is False and first['real_tests_executed_here'] is False
    (tmp_path/'module.py').write_text('print(2)\n',encoding='utf-8')
    assert build_capability_matrix(tmp_path,source_revision='r-stage13-test')['source_code_sha256'] != first['source_code_sha256']


def test_acceptance_wrong_context_and_changed_logs(tmp_path, acceptance):
    d, verify = acceptance
    d['context']['version']='2.0.0'
    with pytest.raises(ValidationError): verify()
    d['context']['version']='1.0.0'
    (tmp_path/'windows_build.log').write_text('tamper')
    with pytest.raises(ValidationError): verify()


def test_managed_sbom_export_binds_actual_job_and_does_not_mutate_it(tmp_path, monkeypatch):
    from common_job_workspace import create, record, state
    from common_release_job import export_verified_job_sbom
    job = create(tmp_path/'Jobs', 'packpilot', '1.3.29')
    (job/'source'/'requirements.txt').write_text('requests==2.0.0\n')
    artifact = job/'output'/'PackPilot-1.3.29-64bit.exe'
    artifact.write_bytes(structured_pe())
    record(job,'build',{'artifact':artifact.name,'receipt':{'kind':'windows','sha256':_hash(artifact)}})
    before = state(job)
    # Fixture replaces only the independent managed proof reviewer. Export still
    # opens the real fixture artifact, hashes all bytes and holds the job lease.
    monkeypatch.setattr('managed_job_evidence.inspect_job', lambda *a, **k: {'verified_steps':['source','test','build','sign'],'issues':[]})
    dest = tmp_path/'sbom.json'
    result = export_verified_job_sbom(job, tmp_path/'key.pub', dest)
    doc = json.loads(dest.read_text())
    assert result['artifact_sha256'] == _hash(artifact)
    assert sp._packpilot_sbom_metadata(doc)['packpilot:receipt_sha256'] == _hash(artifact)
    assert 'packpilot' not in doc
    assert sp.validate_sbom_structure(doc) == []
    assert not result['publication_authorized'] and state(job) == before
    with pytest.raises(ValueError):
        export_verified_job_sbom(job,tmp_path/'key.pub',dest)
    monkeypatch.setattr('managed_job_evidence.inspect_job', lambda *a, **k: {'verified_steps':['source','test','build'],'issues':['missing signature']})
    with pytest.raises(ValueError):
        export_verified_job_sbom(job,tmp_path/'key.pub',tmp_path/'unsigned.json')
