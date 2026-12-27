import pytest
from tests.security.test_portable_distribution_integrity import managed
from packpilot_core.services.job_review import review_managed_job
from generic_job_evidence import finish, verify_delivery
from packpilot_core.services.execution_engine import reconcile_interrupted_remote_release
from packpilot_core.errors import ValidationError

@pytest.mark.parametrize('field', ['artifact','sha256','tests_passed'])
def test_receipt_cannot_claim_other_artifact_or_test(tmp_path, field):
    staged, receipt, ctx, _ = managed(tmp_path)
    artifact = staged['target_exe']
    job = finish(ctx, artifact, receipt, tested=False)
    receipt.update(managed_job=str(job))
    assert review_managed_job(job)['job_identity']['application_id'] == 'demo'
    receipt[field] = True if field == 'tests_passed' else 'a'*64
    with pytest.raises(ValueError):
        verify_delivery(artifact, receipt, required=True)

def test_input_technology_tamper(tmp_path):
    staged, receipt, ctx, _ = managed(tmp_path)
    job = finish(ctx, staged['target_exe'], receipt, tested=False)
    path = job / 'generic-inputs.json'
    path.write_bytes(path.read_bytes().replace(b'"rust"', b'"other"'))
    assert review_managed_job(job)['verified_steps'] == []

def test_malformed_listing_cannot_permit_creation():
    with pytest.raises(ValidationError):
        reconcile_interrupted_remote_release(expected_tag='v1', expected_assets={'a':'a'*64}, remote_releases=[{}])

def test_conflicting_remote_digest():
    result = reconcile_interrupted_remote_release(expected_tag='v1', expected_assets={'a':'a'*64},
        remote_releases=[dict(tag_name='v1', draft=True, assets=[dict(name='a', digest='invalid', sha256='a'*64)])])
    assert result['mismatched_assets'] == ['a']

from tests.security.test_secure_update import bundle
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as ser
from cryptography.exceptions import InvalidSignature
import secure_update as update
from packpilot_core.services.security_service import create_key_rotation_attestation
from packpilot_core.services.release_manager import resolve_repository_by_id
from packpilot_core.errors import ReleaseError, CacheError
from packpilot_core.services.build_cache import compute_cache_key

def test_bridge_rotation_replay_rollback_and_staging(bundle, tmp_path):
    new = Ed25519PrivateKey.generate()
    def sign(old, target, seq, version):
        keyfile = tmp_path / 'temporary.key'
        keyfile.write_bytes(old.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()))
        pem = target.public_key().public_bytes(ser.Encoding.PEM, ser.PublicFormat.SubjectPublicKeyInfo)
        return create_key_rotation_attestation(keyfile, pem, app_id=bundle.policy['app'],
                                               sequence=seq, bridge_version=version)
    def apply(doc, version='1.3.19', approved=True):
        return update.approve_manifest_rotation(bundle.path, doc, installed_version=version, approved=approved)
    doc = sign(bundle.key, new, 1, '1.3.19')
    with pytest.raises(ValueError):
        apply(doc, approved=False)
    with pytest.raises(ValueError):
        apply(doc, '1.3.18')
    apply(doc)
    snapshot = bundle.path.read_bytes()
    from packpilot_core.errors import SecurityError
    with pytest.raises(SecurityError):
        apply(doc)
    with pytest.raises(ValueError):
        apply(sign(new, bundle.key, 2, '1.3.20'), '1.3.20')
    assert snapshot == bundle.path.read_bytes()
    with pytest.raises(InvalidSignature):
        update.verify_manifest(bundle.raw, bundle.signature, *update.load_policy(bundle.path), '1.3.19')
    candidate = dict(raw=bundle.raw, signature=new.sign(bundle.raw).hex().encode())
    folder = update.stage(bundle.path, '1.3.19', tmp_path / 'stage', candidate, fetch=lambda *_: bundle.payload)
    assert update.verify_staged(bundle.path, '1.3.19', folder).read_bytes() == bundle.payload

def test_ambiguous_repository():
    with pytest.raises(ReleaseError):
        resolve_repository_by_id(5, [dict(id=5, full_name='a/b'), dict(id=5, full_name='a/c')])

def test_bad_cache_digest():
    with pytest.raises(CacheError):
        compute_cache_key(ecosystem='cargo', source_sha256='invalid')


def test_signing_must_revalidate_test_before_key_use(tmp_path, monkeypatch):
    import common_job_sign
    from common_job_workspace import create, record
    job = create(tmp_path / 'Jobs', 'packpilot', '1.3.29')
    record(job, 'build', {'receipt': {'kind': 'windows'}, 'artifact': 'x.exe'})
    monkeypatch.setattr(common_job_sign, 'sign', lambda *args: pytest.fail('key use'))
    with pytest.raises(ValueError, match='kanıt'):
        common_job_sign.execute(job, None, None)


def test_foreign_or_missing_lease_cannot_start_gate(tmp_path):
    from common_job_workspace import create
    from packpilot_core.services.execution_engine import require_local_evidence
    from job_lock import locked
    a, b = [create(tmp_path / 'Jobs', 'packpilot', '1.3.29') for _ in range(2)]
    with locked(a, operation='sign'), pytest.raises(ValueError, match='kilit'):
        require_local_evidence(b, 'sign')

def test_multiple_ecosystems_and_transitive_locks(tmp_path):
    from packpilot_core.services.security_service import generate_cyclonedx_sbom
    (tmp_path / 'uv.lock').write_text('[[package]]\nname="demo"\nversion="1.0"')
    (tmp_path / 'packages.lock.json').write_text('{"dependencies":{"net8.0":{"Core":{"resolved":"2.1","type":"Transitive"}}}}')
    (tmp_path / 'go.sum').write_text('example.com/pkg v1.0.0/go.mod h1:abc\nexample.com/pkg v1.0.0 h1:def\n')
    components = generate_cyclonedx_sbom(tmp_path, app_name='app', version='1')['components']
    assert sorted(item['name'] for item in components) == ['Core','demo','example.com/pkg']


def test_node_runtime_never_claims_other_arch(monkeypatch):
    from types import SimpleNamespace
    from packpilot_core.services import toolchain_center as tc
    monkeypatch.setattr(tc, 'probe_tool', lambda *a, **k: SimpleNamespace(installed=True, healthy=True, path='node'))
    monkeypatch.setattr(tc.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=0, stdout='arm64'))
    assert not tc.check_architecture_compatibility('node', 'x64')['compatible']
    assert tc.check_architecture_compatibility('node', 'arm64')['compatible']

def test_composite_desktop_graph_and_blocked_workspace_escape(tmp_path):
    from packpilot_core.services.dependency_graph import analyze_project_graph
    for folder in ('desktop', 'native-messaging', 'prism-engine', 'extension'):
        (tmp_path / folder).mkdir()
    (tmp_path / 'desktop' / 'main.py').write_text('pass')
    (tmp_path / 'extension' / 'manifest.json').write_text('{"manifest_version":3,"name":"Add-on"}')
    (tmp_path / 'Cargo.toml').write_text('[workspace]\nmembers=["../outside"]')
    graph = analyze_project_graph(tmp_path)
    assert {'desktop','Add-on'} <= set(graph.delivery_units)
    assert {'helper-engine','native-module'} <= {node.role for node in graph.nodes}
    assert any('Cargo' in warning for warning in graph.warnings)

def test_cache_refuses_multiple_links_and_preserves_external_file(tmp_path):
    from packpilot_core.services.build_cache import SmartBuildCache, CacheError
    cache = SmartBuildCache(tmp_path / "cache")
    src = tmp_path / "binary"
    src.write_bytes(b"ok")
    key = "a" * 64
    cache.put_verified_artifact(key=key, ecosystem="cargo", artifact_path=src)
    obj = cache.get_verified_artifact(key)
    alias = tmp_path / "external"
    try:
        alias.hardlink_to(obj)
    except PermissionError:
        pytest.skip("Hard link creation denied by host")
    assert cache.get_verified_artifact(key) is None
    with pytest.raises(CacheError):
        cache.put_verified_artifact(key=key, ecosystem="cargo", artifact_path=alias)
    cache.clear()
    assert obj.read_bytes() == alias.read_bytes() == b"ok"


def test_cache_invalid_quota_and_schema(tmp_path):
    from packpilot_core.services.build_cache import SmartBuildCache, CacheError
    with pytest.raises(CacheError):
        SmartBuildCache(tmp_path, max_bytes=0)
    cache = SmartBuildCache(tmp_path)
    cache.index_path.write_text('{"schema":99,"entries":{}}')
    with pytest.raises(CacheError):
        cache.clear()
