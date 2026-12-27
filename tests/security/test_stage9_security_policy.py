import json
import pytest

from packpilot_core.errors import SecurityError
from packpilot_core.services import security_policy as sp
from packpilot_core.services import authenticode_candidate as ac


def _src(tmp_path):
    src = tmp_path / 'job' / 'source'
    src.mkdir(parents=True)
    (src / 'requirements.txt').write_text('requests==2.0.0\n', encoding='utf-8')
    return src


def test_unscanned_and_offline_are_never_clean():
    assert sp.classify({'offline': True, 'completed': False}) == 'not_scanned'
    assert sp.classify({}) == 'not_scanned'
    assert sp.classify({'completed': False, 'tools_run': ['pip-audit'], 'errors': [{'reason': 'URLError'}]}) == 'network_error'
    assert sp.classify({'completed': False, 'tools_run': [], 'errors': [{'reason': 'x adaptörü henüz desteklenmiyor'}]}) == 'unsupported_ecosystem'
    assert sp.classify({'completed': True, 'tools_run': ['pip-audit'], 'errors': [], 'vulnerabilities': [{'id': 'X'}]}) == 'vulnerable'
    assert sp.classify({'completed': True, 'tools_run': ['pip-audit'], 'errors': [], 'vulnerabilities': [], 'inputs': [1]}) == 'clean'
    assert sp.classify({'completed': True, 'tools_run': [], 'errors': [], 'inputs': []}) == 'missing_lockfile'


def test_scan_without_network_consent_is_not_clean(tmp_path):
    src = _src(tmp_path)
    verdict = sp.scan_and_record(src, allow_network=False, job_path=tmp_path / 'job')
    assert verdict['status'] == 'not_scanned' and verdict['clean'] is False
    assert len(verdict['source_dependency_sha256']) == 64
    assert (tmp_path / 'job' / sp.VERDICT_FILE).is_file()
    assert 'temiz sonuç değildir' in sp.format_verdict(verdict)


def test_online_cve_verdict_can_be_bound_to_matching_managed_job(tmp_path, monkeypatch):
    from common_job_workspace import create
    selected_source = _src(tmp_path)
    job = create(tmp_path / 'Jobs', 'packpilot', '1.3.29')
    job_source = job / 'source'
    (job_source / 'requirements.txt').write_text('requests==2.0.0\n', encoding='utf-8')
    (job / sp.POLICY_FILE).parent.mkdir(parents=True, exist_ok=True)
    (job / sp.POLICY_FILE).write_text('{"require_clean_cve":true}', encoding='utf-8')
    monkeypatch.setattr(sp.security, 'run_online_cve_audit', lambda *a, **k: {
        'completed': True, 'offline': False, 'tools_run': ['pip-audit'],
        'vulnerabilities': [], 'errors': [],
        'inputs': [{'path': 'requirements.txt', 'sha256': sp.security.streaming_sha256(job_source / 'requirements.txt')}],
        'audited_at': '2026-12-16T00:00:00+00:00', 'detail': 'complete',
    })
    verdict = sp.scan_and_record_for_job(selected_source, job, allow_network=True)
    assert verdict['status'] == 'clean'
    recorded = json.loads((job / sp.VERDICT_FILE).read_text(encoding='utf-8'))
    assert recorded['source_dependency_sha256'] == sp.dependency_inputs_digest(job_source)
    assert sp.security_gate(job, job_source, 'publish') is None


def test_cve_job_binding_rejects_different_dependency_inputs(tmp_path):
    from common_job_workspace import create
    selected_source = _src(tmp_path)
    job = create(tmp_path / 'Jobs', 'packpilot', '1.3.29')
    (job / 'source' / 'requirements.txt').write_text('requests==2.1.0\n', encoding='utf-8')
    with pytest.raises(SecurityError, match='güvenle bağlanamadı'):
        sp.validate_cve_job_binding(selected_source, job)


def _write(tmp_path, src, status, policy=None):
    job = tmp_path / 'job'
    (job / 'security').mkdir(exist_ok=True)
    (job / sp.VERDICT_FILE).write_text(json.dumps(
        {'status': status, 'source_dependency_sha256': sp.dependency_inputs_digest(src)}), encoding='utf-8')
    if policy is not None:
        (job / sp.POLICY_FILE).write_text(json.dumps(policy), encoding='utf-8')
    return job


def test_vulnerable_blocks_publication_only(tmp_path):
    src = _src(tmp_path)
    job = _write(tmp_path, src, 'vulnerable')
    for op in ('draft', 'publish'):
        with pytest.raises(SecurityError):
            sp.security_gate(job, src, op)
    sp.security_gate(job, src, 'build')


def test_policy_requires_clean_and_stale_verdict_is_not_scanned(tmp_path):
    src = _src(tmp_path)
    job = _write(tmp_path, src, 'clean', {'require_clean_cve': True})
    sp.security_gate(job, src, 'publish')
    (src / 'requirements.txt').write_text('requests==2.1.0\n', encoding='utf-8')
    with pytest.raises(SecurityError):
        sp.security_gate(job, src, 'publish')


def test_missing_verdict_passes_without_policy_but_blocks_with_policy(tmp_path):
    src = _src(tmp_path)
    sp.security_gate(tmp_path / 'job', src, 'publish')
    (tmp_path / 'job' / 'security').mkdir()
    (tmp_path / 'job' / sp.POLICY_FILE).write_text('{"require_clean_cve": true}', encoding='utf-8')
    with pytest.raises(SecurityError):
        sp.security_gate(tmp_path / 'job', src, 'publish')


def test_distribution_sbom_binds_files_and_detects_tampering(tmp_path):
    src = _src(tmp_path)
    dist = tmp_path / 'dist'
    (dist / 'lib').mkdir(parents=True)
    (dist / 'App.exe').write_bytes(b'MZ1')
    (dist / 'lib' / 'x.dll').write_bytes(b'dll')
    doc = sp.build_distribution_sbom(src, dist, app_name='A', version='1.0.0', architecture='x64')
    assert sp.validate_sbom_structure(doc) == []
    assert {f['path'] for f in sp._sbom_shipped_files(doc)} == {'App.exe', 'lib/x.dll'}
    assert sp._packpilot_sbom_metadata(doc)['packpilot:architecture'] == 'x64'
    assert 'packpilot' not in doc  # No non-standard CycloneDX top-level extension.
    assert sp.validate_distribution_sbom(doc, dist) == []
    (dist / 'lib' / 'x.dll').write_bytes(b'evil')
    (dist / 'extra.dll').write_bytes(b'x')
    problems = ' '.join(sp.validate_distribution_sbom(doc, dist))
    assert 'lib/x.dll' in problems and 'extra.dll' in problems



def test_spdx_sbom_uses_standard_files_and_annotation(tmp_path):
    src = _src(tmp_path)
    dist = tmp_path / 'dist-spdx'
    (dist / 'assets').mkdir(parents=True)
    (dist / 'App.exe').write_bytes(b'MZ')
    (dist / 'assets' / 'runtime.dll').write_bytes(b'dll')
    doc = sp.build_distribution_sbom(src, dist, app_name='A', version='1.0.2', architecture='x64', kind='spdx')
    assert sp.validate_sbom_structure(doc) == []
    assert 'packpilot' not in doc
    assert len(doc['files']) == 2
    assert {row['path'] for row in sp._sbom_shipped_files(doc)} == {'App.exe', 'assets/runtime.dll'}
    assert sp.validate_distribution_sbom(doc, dist, source=src, version='1.0.2', architecture='x64') == []
    doc['files'][0]['checksums'][0]['checksumValue'] = '0' * 64
    assert any('SPDX files ile PackPilot' in issue for issue in
               sp.validate_distribution_sbom(doc, dist, source=src))


def test_sbom_rejects_nonstandard_root_and_duplicate_packpilot_metadata(tmp_path):
    src = _src(tmp_path)
    dist = tmp_path / 'dist'
    dist.mkdir()
    (dist / 'App.exe').write_bytes(b'MZ')
    doc = sp.build_distribution_sbom(src, dist, app_name='A', version='1.0.0', architecture='x64')
    doc['packpilot'] = {'untrusted': True}
    assert any('üst düzey alan' in issue for issue in sp.validate_sbom_structure(doc))
    del doc['packpilot']
    props = doc['metadata']['properties']
    props.append(dict(props[0]))
    assert any('yineleniyor' in issue for issue in sp.validate_sbom_structure(doc))


def test_required_sbom_policy_blocks_missing_and_changed_evidence(tmp_path):
    from common_job_workspace import create, record, validate
    from tests.fixtures.pe_structure_fixture import structured_pe
    src_job = create(tmp_path / 'Jobs', 'packpilot', '1.3.29')
    source = src_job / 'source'
    (source / 'requirements.txt').write_text('requests==2.0.0\n', encoding='utf-8')
    artifact = src_job / 'output' / 'PackPilot-1.3.29-Setup-x64.exe'
    artifact.write_bytes(structured_pe())
    owner = validate(src_job)[1]
    receipt = {'kind': 'windows', 'sha256': __import__('hashlib').sha256(artifact.read_bytes()).hexdigest()}
    record(src_job, 'build', {'artifact': artifact.name, 'receipt': receipt})
    security = src_job / 'security'
    security.mkdir()
    (security / 'policy.json').write_text('{"require_sbom":true}', encoding='utf-8')
    with pytest.raises(SecurityError, match='SBOM dosyası eksik'):
        sp.security_gate(src_job, source, 'draft')
    doc = sp.build_distribution_sbom(source, artifact, app_name=owner['app'], version=owner['version'], architecture='x64')
    sp.set_packpilot_sbom_metadata(doc, {
        'packpilot:job_id': owner['id'], 'packpilot:receipt_sha256': receipt['sha256'],
        'packpilot:publication_authorized': False,
    })
    sidecar = artifact.with_name(artifact.name + '.sbom.json')
    sidecar.write_text(json.dumps(doc), encoding='utf-8')
    assert sp.security_gate(src_job, source, 'draft') is None
    artifact.write_bytes(structured_pe() + b'changed')
    with pytest.raises(SecurityError):
        sp.security_gate(src_job, source, 'publish')


def test_draft_preparation_creates_required_sbom_sidecar(tmp_path, monkeypatch):
    from common_job_workspace import create, record, validate
    from common_release_job import _prepare_required_job_sbom
    from tests.fixtures.pe_structure_fixture import structured_pe
    job = create(tmp_path / 'Jobs', 'packpilot', '1.3.29')
    source = job / 'source'
    (source / 'requirements.txt').write_text('requests==2.0.0\n', encoding='utf-8')
    artifact = job / 'output' / 'PackPilot-1.3.29-Setup-x64.exe'
    artifact.write_bytes(structured_pe())
    owner = validate(job)[1]
    receipt = {'kind': 'windows', 'sha256': __import__('hashlib').sha256(artifact.read_bytes()).hexdigest()}
    record(job, 'build', {'artifact': artifact.name, 'receipt': receipt})
    security = job / 'security'; security.mkdir()
    (security / 'policy.json').write_text('{"require_sbom":true}', encoding='utf-8')
    fake_report = {'verified_steps': ['source', 'test', 'build', 'sign'], 'issues': []}
    monkeypatch.setattr('managed_job_evidence.inspect_job', lambda *a, **k: fake_report)
    sidecar = _prepare_required_job_sbom(job, 'trusted-public-key-placeholder')
    assert sidecar.is_file() and sidecar.name.endswith('.sbom.json')
    assert sp.validate_distribution_sbom(json.loads(sidecar.read_text()), artifact, source=source,
                                         version=owner['version'], architecture='x64') == []
    assert sp._packpilot_sbom_metadata(json.loads(sidecar.read_text()))['packpilot:job_id'] == owner['id']

def test_sbom_rejects_bad_arch_and_empty_distribution(tmp_path):
    src = _src(tmp_path)
    (tmp_path / 'empty').mkdir()
    with pytest.raises(SecurityError):
        sp.build_distribution_sbom(src, tmp_path / 'empty', app_name='A', version='1', architecture='x64')
    (tmp_path / 'd').mkdir()
    (tmp_path / 'd' / 'a.exe').write_bytes(b'1')
    with pytest.raises(SecurityError):
        sp.build_distribution_sbom(src, tmp_path / 'd', app_name='A', version='1', architecture='mips')


def test_required_authenticode_fails_closed_for_unsigned_file(tmp_path):
    exe = tmp_path / 'a.exe'
    exe.write_bytes(b'MZ not signed')
    with pytest.raises(SecurityError):
        ac.require_authenticode(exe)


def test_signing_requires_authenticode_before_receipt(monkeypatch, tmp_path):
    from packpilot_core.modules import automatic_signing as sign
    import inspect
    params = inspect.signature(sign.sign_candidate).parameters
    assert params['authenticode'].default == 'not-required'
    src = inspect.getsource(sign.sign_candidate)
    assert src.index('require_authenticode') < src.index('create(')


def test_workflow_exposes_authenticode_flags():
    import inspect
    import workflow
    assert 'authenticode' in inspect.signature(workflow.execute).parameters
    assert '--require-authenticode' in inspect.getsource(workflow.main)


def test_signtool_discovery_finds_windows_sdk_without_path_edit(tmp_path, monkeypatch):
    sdk = tmp_path / 'ProgramFilesX86' / 'Windows Kits' / '10' / 'bin'
    tool = sdk / '10.0.26100.0' / 'x64' / 'signtool.exe'
    tool.parent.mkdir(parents=True)
    tool.write_bytes(b'MZ test fixture')
    monkeypatch.setenv('ProgramFiles(x86)', str(tmp_path / 'ProgramFilesX86'))
    monkeypatch.delenv('ProgramFiles', raising=False)
    monkeypatch.delenv('WindowsSdkDir', raising=False)
    monkeypatch.setattr('shutil.which', lambda *_: None)
    assert tool in ac.discover_signtool_candidates()


def test_authenticode_verifier_prefers_pwsh_then_uses_windows_fallback(tmp_path, monkeypatch):
    pwsh = tmp_path / 'pwsh.exe'
    pwsh.write_bytes(b'MZ')
    system_root = tmp_path / 'Windows'
    legacy = system_root / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    legacy.parent.mkdir(parents=True)
    legacy.write_bytes(b'MZ')
    monkeypatch.setenv('SystemRoot', str(system_root))
    monkeypatch.setattr(ac.shutil, 'which', lambda name: str(pwsh) if name == 'pwsh.exe' else None)
    assert ac._powershell_executable() == pwsh
    monkeypatch.setattr(ac.shutil, 'which', lambda *_: None)
    assert ac._powershell_executable() == legacy


def test_code_signing_certificate_enumerator_validates_store_records(monkeypatch, tmp_path):
    cert = {'store': 'CurrentUser', 'thumbprint': 'a' * 40, 'subject': 'CN=Test Code Signing', 'not_after': '2027-01-01T00:00:00Z'}
    monkeypatch.setattr(ac, '_windows_available', lambda: True)
    monkeypatch.setattr(ac, '_powershell_executable', lambda: tmp_path / 'pwsh.exe')
    monkeypatch.setattr(ac, '_checked_run', lambda *_args, **_kwargs: json.dumps(cert))
    assert ac.enumerate_code_signing_certificates() == [{**cert, 'thumbprint': 'A' * 40}]
    monkeypatch.setattr(ac, '_checked_run', lambda *_args, **_kwargs: '')
    assert ac.enumerate_code_signing_certificates() == []


def test_authenticode_command_selects_machine_certificate_store(tmp_path):
    tool = tmp_path / 'signtool.exe'; tool.write_bytes(b'MZ')
    exe = tmp_path / 'candidate.exe'; exe.write_bytes(b'MZ')
    cmd = sp.security.build_authenticode_sign_command(
        tool, exe, cert_thumbprint='A' * 40, certificate_store='LocalMachine')
    assert '/sm' in cmd and cmd[cmd.index('/sha1') + 1] == 'A' * 40
    current = sp.security.build_authenticode_sign_command(tool, exe, cert_thumbprint='A' * 40)
    assert '/sm' not in current
    with pytest.raises(SecurityError):
        sp.security.build_authenticode_sign_command(tool, exe, certificate_store='other')


def test_osv_scans_resolved_python_lock_packages_after_consent(tmp_path, monkeypatch):
    import io
    import urllib.request
    from packpilot_core.services import security_service
    lock = tmp_path / 'poetry.lock'
    lock.write_text('[[package]]\nname = "direct"\nversion = "1.0.0"\n\n'
                    '[[package]]\nname = "transitive"\nversion = "2.0.0"\n', encoding='utf-8')
    seen = {}
    def fake_urlopen(request, *, timeout):
        assert request.full_url == 'https://api.osv.dev/v1/querybatch'
        assert timeout == 17
        assert request.get_header('Content-type') == 'application/json'
        payload = json.loads(request.data)
        seen['queries'] = payload['queries']
        return io.BytesIO(json.dumps({'results': [{}, {'vulns': [{'id': 'CVE-2026-12345'}]}]}).encode())
    monkeypatch.setattr(security_service, 'urlopen', fake_urlopen)
    report = security_service.run_online_cve_audit(tmp_path, allow_network=True, timeout=17)
    assert report['completed'] is True
    assert len(seen['queries']) == 2
    assert report['coverage'][0]['resolved_count'] == 2
    assert report['coverage'][0]['transitive_scope'] == 'complete lockfile package set'
    assert report['vulnerabilities'][0]['id'] == 'CVE-2026-12345'
    assert sp.classify(report) == 'vulnerable'
    verdict = sp.verdict_from_report(report, tmp_path)
    assert 'Kapsam poetry.lock (OSV): çözümlenen=2' in sp.format_verdict(verdict)


def test_osv_missing_batch_result_is_never_clean(tmp_path, monkeypatch):
    import io
    from packpilot_core.services import security_service
    (tmp_path / 'packages.lock.json').write_text(
        '{"dependencies":{"net8.0":{"Direct":{"type":"Direct","resolved":"1.0.0"}}}}', encoding='utf-8')
    monkeypatch.setattr(security_service, 'urlopen', lambda *a, **k: io.BytesIO(b'{"results":[]}'))
    report = security_service.run_online_cve_audit(tmp_path, allow_network=True)
    assert report['completed'] is False
    assert report['errors']
    assert sp.classify(report) != 'clean'


def test_osv_lockfile_does_not_contact_network_without_consent(tmp_path, monkeypatch):
    from packpilot_core.services import security_service
    (tmp_path / 'poetry.lock').write_text('[[package]]\nname="demo"\nversion="1.0.0"\n', encoding='utf-8')
    monkeypatch.setattr(security_service, 'urlopen', lambda *a, **k: pytest.fail('network called without consent'))
    report = security_service.run_online_cve_audit(tmp_path, allow_network=False)
    assert report['offline'] is True and report['completed'] is False


def test_osv_scans_go_sum_and_binds_go_mod_context(tmp_path, monkeypatch):
    import io
    from packpilot_core.services import security_service
    (tmp_path / 'go.mod').write_text('module example.test/app\ngo 1.23\nrequire example.test/lib v1.2.0\n', encoding='utf-8')
    lock = tmp_path / 'go.sum'
    lock.write_text('example.test/lib v1.2.0 h1:abc\nexample.test/lib v1.2.0/go.mod h1:def\n', encoding='utf-8')
    seen = {}
    def fake_urlopen(request, *, timeout):
        seen['queries'] = json.loads(request.data)['queries']
        return io.BytesIO(b'{"results":[{}]}')
    monkeypatch.setattr(security_service, 'urlopen', fake_urlopen)
    report = security_service.run_online_cve_audit(tmp_path, allow_network=True)
    assert report['completed'] is True
    assert seen['queries'] == [{'package': {'name': 'example.test/lib', 'ecosystem': 'Go'}, 'version': 'v1.2.0'}]
    assert {item['path'] for item in report['inputs']} == {'go.sum', 'go.mod'}


def test_npm_workspaces_with_incomplete_lock_fail_closed(tmp_path, monkeypatch):
    from unittest.mock import Mock
    from packpilot_core.services import security_service
    (tmp_path / 'package.json').write_text('{"workspaces":["packages/*"]}', encoding='utf-8')
    (tmp_path / 'package-lock.json').write_text(
        '{"lockfileVersion":3,"packages":{"":{"workspaces":["packages/*"]},'
        '"node_modules/example":{"link":true,"resolved":"packages/missing"}}}',
        encoding='utf-8')
    monkeypatch.setattr('shutil.which', lambda *_: 'npm')
    run = Mock(side_effect=AssertionError('workspace audit must be fail-closed'))
    monkeypatch.setattr(security_service.subprocess, 'run', run)
    report = security_service.run_online_cve_audit(tmp_path, allow_network=True)
    assert report['completed'] is False
    assert 'henüz desteklenmiyor' in report['errors'][0]['reason']
    assert sp.classify(report) == 'unsupported_ecosystem'
    run.assert_not_called()


def test_npm_workspaces_are_reconstructed_from_complete_lock(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace
    from packpilot_core.services import security_service
    (tmp_path / 'package.json').write_text(
        '{"name":"root","private":true,"workspaces":["packages/*"]}', encoding='utf-8')
    lock = {'lockfileVersion': 3, 'packages': {
        '': {'name': 'root', 'version': '1.0.0', 'workspaces': ['packages/*'], 'dependencies': {'plain': '^2.0.0'}},
        'node_modules/@demo/core': {'resolved': 'packages/core', 'link': True},
        'packages/core': {'name': '@demo/core', 'version': '1.2.0', 'dependencies': {'plain': '2.1.0'}},
        'node_modules/plain': {'version': '2.1.0'},
    }}
    (tmp_path / 'package-lock.json').write_text(json.dumps(lock), encoding='utf-8')
    monkeypatch.setattr('shutil.which', lambda *_: 'npm')
    def run(command, *, cwd, **kwargs):
        assert '--ignore-scripts' in command and '--package-lock-only' in command
        assert '--no-workspaces' not in command
        root_manifest = json.loads((cwd / 'package.json').read_text(encoding='utf-8'))
        workspace_manifest = json.loads((cwd / 'packages/core/package.json').read_text(encoding='utf-8'))
        assert root_manifest['workspaces'] == ['packages/core']
        assert workspace_manifest['name'] == '@demo/core'
        assert workspace_manifest['dependencies'] == {'plain': '2.1.0'}
        return SimpleNamespace(stdout=json.dumps({'vulnerabilities': {}, 'metadata': {
            'dependencies': {'total': 2}, 'vulnerabilities': {'total': 0}}}), returncode=0)
    monkeypatch.setattr(security_service.subprocess, 'run', run)
    report = security_service.run_online_cve_audit(tmp_path, allow_network=True)
    assert report['completed'] is True
    assert report['coverage'][0]['resolved_count'] == 2
    assert {row['path'] for row in report['inputs']} == {'package-lock.json', 'package.json'}


def test_sbom_inventory_includes_osv_supported_lockfiles(tmp_path):
    from packpilot_core.services.security_service import generate_cyclonedx_sbom
    (tmp_path / 'pubspec.lock').write_text(
        'packages:\n  demo:\n    dependency: transitive\n    description:\n      name: demo\n'
        '    source: hosted\n    version: "1.0.0"\n', encoding='utf-8')
    (tmp_path / 'gradle.lockfile').write_text('org.example:library:2.0=runtimeClasspath\n', encoding='utf-8')
    document = generate_cyclonedx_sbom(tmp_path, app_name='Demo', version='1.0.0')
    assert {(item['name'], item['version']) for item in document['components']} == {
        ('demo', '1.0.0'), ('org.example:library', '2.0')}


@pytest.mark.parametrize(('filename', 'contents', 'ecosystem'), [
    ('uv.lock', '[[package]]\nname="demo"\nversion="1.0.0"\n', 'PyPI'),
    ('Pipfile.lock', '{"default":{"demo":{"version":"==1.0.0"}}}', 'PyPI'),
    ('pubspec.lock', 'packages:\n  demo:\n    dependency: transitive\n    description:\n      name: demo\n    source: hosted\n    version: "1.0.0"\n', 'Pub'),
    ('gradle.lockfile', 'org.example:demo:1.0.0=runtimeClasspath\n', 'Maven'),
    ('pnpm-lock.yaml', 'lockfileVersion: "9.0"\npackages:\n  demo@1.0.0:\n    resolution: {integrity: sha512-abc}\n  "@scope/lib@2.0.0":\n    resolution: {integrity: sha512-def}\n', 'npm'),
    ('yarn.lock', 'demo@^1.0.0:\n  version "1.2.3"\n  resolved "https://registry.yarnpkg.com/demo/-/demo-1.2.3.tgz"\n', 'npm'),
    ('yarn.lock', '__metadata:\n  version: 8\n"demo@npm:^1.0.0":\n  version: 1.2.3\n  resolution: "demo@npm:1.2.3"\n', 'npm'),
    ('bun.lock', '{"lockfileVersion":1,"workspaces":{"":{"dependencies":{"demo":"^1"}}},"packages":{"demo@1.2.3":["demo@1.2.3","",{},"sha512-abc"]}}', 'npm'),
])
def test_osv_lock_adapters_require_resolved_versions(tmp_path, filename, contents, ecosystem):
    from packpilot_core.services.security_service import _osv_lock_packages
    lock = tmp_path / filename
    lock.write_text(contents, encoding='utf-8')
    rows = _osv_lock_packages(lock, lock.read_bytes())
    if ecosystem == 'Maven':
        assert rows == [{'ecosystem': ecosystem, 'name': 'org.example:demo', 'version': '1.0.0'}]
    elif filename == 'pnpm-lock.yaml':
        assert rows == [{'ecosystem': 'npm', 'name': '@scope/lib', 'version': '2.0.0'},
                        {'ecosystem': 'npm', 'name': 'demo', 'version': '1.0.0'}]
    else:
        version = '1.2.3' if filename in ('yarn.lock', 'bun.lock') else '1.0.0'
        assert rows == [{'ecosystem': ecosystem, 'name': 'demo', 'version': version}]


def test_required_sbom_is_automatically_added_to_signed_draft_plan(tmp_path, monkeypatch):
    from common_job_workspace import create, record
    import common_release_job as release_job
    from tests.fixtures.pe_structure_fixture import structured_pe
    job = create(tmp_path / 'Jobs', 'packpilot', '1.3.29')
    (job / 'source' / 'requirements.txt').write_text('requests==2.0.0\n', encoding='utf-8')
    artifact = job / 'output' / 'PackPilot-1.3.29-Setup-x64.exe'
    artifact.write_bytes(structured_pe())
    digest = __import__('hashlib').sha256(artifact.read_bytes()).hexdigest()
    record(job, 'build', {'artifact': artifact.name, 'receipt': {'kind': 'windows', 'sha256': digest}})
    security = job / 'security'; security.mkdir()
    (security / 'policy.json').write_text('{"require_sbom":true}', encoding='utf-8')
    monkeypatch.setattr('managed_job_evidence.inspect_job', lambda *a, **k: {
        'verified_steps': ['source', 'test', 'build', 'sign'], 'issues': []})
    monkeypatch.setattr('packpilot_core.services.execution_engine.require_local_evidence', lambda *a, **k: None)
    seen = {}
    def fake_plan(path, additional):
        seen['additional'] = list(additional)
        return {'schema': 1, 'files': []}
    monkeypatch.setattr(release_job, 'release_plan', fake_plan)
    monkeypatch.setattr(release_job, 'create', lambda *a, **k: {'verified': True, 'draft': True})
    result = release_job.draft.__wrapped__(job, (), 'trusted-key-placeholder', authorized=True)
    assert result['verified'] is True
    assert len(seen['additional']) == 1
    assert seen['additional'][0].name == artifact.name + '.sbom.json'
    assert (job / 'output' / seen['additional'][0].name).is_file()
