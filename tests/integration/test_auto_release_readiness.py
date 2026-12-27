import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

import auto_release_readiness as readiness
from build_receipt import receipt, sha256
from github_sync import REPOSITORIES
from receipt_store import store


@pytest.fixture(autouse=True)
def _registered_readiness_projects(registered_sample_projects):
    """Only test-owned registry entries; never depend on a built-in app catalog."""
    return registered_sample_projects


def _git(source, *args):
    return subprocess.run(['git', *args], cwd=source, check=True, capture_output=True,
                          text=True, encoding='utf-8').stdout.strip()


def _candidate(tmp_path, monkeypatch, *, app='rundows'):
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'release-config.json').write_text('{"version":"1.2.3"}', encoding='utf-8')
    _git(source, 'init', '-b', 'main')
    _git(source, 'config', 'user.name', 'Readiness Test')
    _git(source, 'config', 'user.email', 'readiness@example.invalid')
    _git(source, 'remote', 'add', 'origin', f'https://github.com/{REPOSITORIES[app]}.git')
    _git(source, 'add', 'release-config.json')
    _git(source, 'commit', '-m', 'test source')
    commit = _git(source, 'rev-parse', 'HEAD')
    source_evidence = {'schema': 1, 'app': app, 'repository': REPOSITORIES[app],
                       'branch': 'main', 'commit_sha': commit, 'profile_files': []}
    monkeypatch.setattr(readiness, 'verify_source_receipt',
                        lambda _app, _source: dict(source_evidence))

    output = tmp_path / 'managed-output'
    artifact_dir = output / 'tekrar-001'
    artifact_dir.mkdir(parents=True)
    filename = ('OgretmenAsistani-1.2.3-Setup-x64.exe'
                if app == 'ogretmen-asistani' else 'RunDows-1.2.3-Setup-x64.exe')
    artifact = artifact_dir / filename
    from tests.fixtures.pe_structure_fixture import structured_pe
    payload = bytearray(structured_pe())
    artifact.write_bytes(payload)
    store(artifact, {
        'schema': 2, 'artifact': artifact.name, 'version': '1.2.3',
        'sha256': sha256(artifact), 'app': app, 'kind': 'windows',
        'delivery': {'app_id': app,
                     'name': 'OgretmenAsistani' if app == 'ogretmen-asistani' else 'RunDows',
                     'version': '1.2.3', 'format': 'setup', 'architecture': 'x64'},
    })
    signed = app != 'ogretmen-asistani'
    output_evidence = {'app': app, 'version': '1.2.3', 'signed': signed,
                       'artifact': str(artifact), 'sha256': sha256(artifact),
                       'output_root': str(output)}
    signing = {'app': app, 'status': 'verified', 'version': '1.2.3',
               'artifact_sha256': output_evidence['sha256'],
               'package_signature_verified': True,
               'manifest_signature_verified': True,
               'signed_receipt_signature_verified': True,
               'evidence_files': []} if signed else None
    builder = 'profile_build_cli.py' if app == 'ogretmen-asistani' else 'playlist_standard_build.py'
    build = [sys.executable, str(Path(readiness.__file__).resolve().parents[1] / 'packaging' / builder),
             '--app', app, '--source', str(source)]
    monkeypatch.setattr('automatic_signing.trusted_updater_public_pem', lambda _app: b'test public key')
    return source, output, artifact, source_evidence, output_evidence, signing, build, commit


def _api(app='rundows', *, release=None, ref=None, latest=None, owner='current-user',
         repository=None, downloaded_bytes=None):
    from common_release_layout import layout
    target = layout(app, '1.2.3')

    def api(*args):
        if args[:2] == ('api', f'repos/{target.release_repository}'):
            return json.dumps({'full_name': repository or target.release_repository,
                               'archived': False})
        if args[:2] == ('api', f'repos/{target.release_repository}/releases/tags/{target.tag}'):
            if release is None:
                raise subprocess.CalledProcessError(1, args, stderr='HTTP 404: Not Found')
            return json.dumps(release)
        if args[:2] == ('api', f'repos/{target.release_repository}/git/ref/tags/{target.tag}'):
            if ref is None:
                raise subprocess.CalledProcessError(1, args, stderr='HTTP 404: Not Found')
            return json.dumps(ref)
        if args[:2] == ('api', 'user'):
            return json.dumps({'login': owner})
        if len(args) > 1 and args[1] == '--paginate':
            return json.dumps(latest or [])
        if args[:2] == ('release', 'download'):
            directory = Path(args[args.index('--dir') + 1])
            name = release['assets'][0]['name']
            (directory / name).write_bytes(downloaded_bytes or b'')
            return ''
        pytest.fail(f'Unexpected non-read-only GitHub request: {args!r}')

    return api


def _review(tmp_path, monkeypatch, *, candidate=None, **changes):
    # Resolve publication configuration only from this fixture's isolated
    # profile, never from a developer's real GitHub repository mapping.
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    candidate = candidate or _candidate(tmp_path, monkeypatch)
    source, output, artifact, source_evidence, output_evidence, signing, build, commit = candidate
    signature_review = changes.pop('signature_review',
                                   lambda *_args, **_kwargs: {'verified': True})
    windows_review = changes.pop('windows_review',
                                 lambda *_args, **_kwargs: {
                                     'ready_to_publish': True, 'reasons': []})
    monkeypatch.setattr('common_release_signature_review.review', signature_review)
    monkeypatch.setattr('release_readiness.review', windows_review)
    values = {'app': 'rundows', 'source': source, 'output_evidence': output_evidence,
              'source_evidence': source_evidence, 'build_command': build,
              'test_runs': [{'name': 'unit tests', 'status': 'passed',
                             'source_commit': commit}],
              'signing_evidence': signing,
              'windows_test': {'evidence': 'test-evidence', 'signature': 'test-signature',
                               'trusted_key': 'test-key'},
              'api': _api()}
    values.update(changes)
    return readiness.assess_candidate(**values)


def test_valid_candidate_is_ready_for_explicit_approval_but_not_authorized(tmp_path, monkeypatch):
    report = _review(tmp_path, monkeypatch)
    assert report['ready_for_approval'] is True, report['checks']
    assert report['publication_authorized'] is False
    assert report['published'] is False
    assert all(item['status'] == 'verified' for item in report['checks'])


def test_missing_test_evidence_blocks_candidate(tmp_path, monkeypatch):
    report = _review(tmp_path, monkeypatch, test_runs=[])
    assert not report['ready_for_approval']
    assert any(item['key'] == 'tests' and item['status'] == 'missing'
               for item in report['checks'])


def test_wrong_source_commit_blocks_candidate(tmp_path, monkeypatch):
    candidate = _candidate(tmp_path, monkeypatch)
    source, _, _, evidence, *_ = candidate
    evidence['commit_sha'] = 'f' * 40
    report = _review(tmp_path, monkeypatch, candidate=candidate,
                     source=source, source_evidence=evidence)
    assert not report['ready_for_approval']
    assert 'Kaynak commit' in next(item['detail'] for item in report['checks']
                                   if item['key'] == 'source')


def test_temporary_source_change_blocks_candidate(tmp_path, monkeypatch):
    candidate = _candidate(tmp_path, monkeypatch)
    source, *_ = candidate
    (source / 'temporary-build-input.txt').write_text('uncommitted', encoding='utf-8')
    report = _review(tmp_path, monkeypatch, candidate=candidate, source=source)
    assert not report['ready_for_approval']
    assert 'çalışma ağacında geçici' in next(item['detail'] for item in report['checks']
                                              if item['key'] == 'source')


def test_setup_sha256_mismatch_blocks_candidate(tmp_path, monkeypatch):
    candidate = _candidate(tmp_path, monkeypatch)
    source, _, _, evidence, *_ = candidate
    evidence['sha256'] = '0' * 64
    report = _review(tmp_path, monkeypatch, candidate=candidate,
                     source=source, output_evidence=evidence)
    assert not report['ready_for_approval']
    assert any(item['key'] == 'artifact' and item['status'] == 'missing'
               for item in report['checks'])


def test_invalid_signature_blocks_candidate(tmp_path, monkeypatch):
    def reject(*_args, **_kwargs):
        raise ValueError('bad signature')
    report = _review(tmp_path, monkeypatch, signature_review=reject)
    assert not report['ready_for_approval']
    assert any('bad signature' in item['detail'] for item in report['checks']
               if item['key'] == 'signature')


def test_missing_updater_manifest_blocks_candidate(tmp_path, monkeypatch):
    def reject(*_args, **_kwargs):
        raise ValueError('manifest missing')
    report = _review(tmp_path, monkeypatch, signature_review=reject)
    assert not report['ready_for_approval']
    assert any(item['key'] == 'manifest' and item['status'] == 'missing'
               and 'manifest missing' in item['detail'] for item in report['checks'])


def test_missing_commit_bound_signed_receipt_blocks_candidate(tmp_path, monkeypatch):
    def reject(*_args, **_kwargs):
        raise ValueError('source commit signed receipt missing')
    report = _review(tmp_path, monkeypatch, signature_review=reject)
    assert not report['ready_for_approval']
    assert any(item['key'] == 'signature' and 'signed receipt missing' in item['detail']
               for item in report['checks'])


def test_wrong_application_identity_blocks_candidate(tmp_path, monkeypatch):
    candidate = _candidate(tmp_path, monkeypatch)
    source, _, _, evidence, *_ = candidate
    evidence['app'] = 'mediasist'
    report = _review(tmp_path, monkeypatch, candidate=candidate,
                     source=source, output_evidence=evidence)
    assert not report['ready_for_approval']
    assert any(item['key'] == 'identity' and item['status'] == 'missing'
               for item in report['checks'])


def test_wrong_source_repository_blocks_candidate(tmp_path, monkeypatch):
    candidate = _candidate(tmp_path, monkeypatch)
    source, _, _, evidence, *_ = candidate
    evidence['repository'] = 'wrong/repository'
    report = _review(tmp_path, monkeypatch, candidate=candidate,
                     source=source, source_evidence=evidence)
    assert not report['ready_for_approval']
    assert any(item['key'] == 'source' and item['status'] == 'missing'
               for item in report['checks'])


def test_wrong_github_release_repository_blocks_candidate(tmp_path, monkeypatch):
    from common_release_layout import ReleaseLayout
    target = ReleaseLayout('rundows', REPOSITORIES['rundows'], 'wrong/repository',
                           'apps/RunDows', 'RunDows-v1.2.3')
    monkeypatch.setattr(readiness, 'layout', lambda *_args, **_kwargs: target)
    report = _review(tmp_path, monkeypatch, api=lambda *_args: json.dumps({
        'full_name': 'wrong/repository', 'archived': False}))
    assert not report['ready_for_approval']
    assert report['remote']['target_verified'] is False


def test_existing_published_tag_blocks_candidate(tmp_path, monkeypatch):
    release = {'tag_name': 'RunDows-v1.2.3', 'draft': False,
               'prerelease': False, 'assets': []}
    report = _review(tmp_path, monkeypatch, api=_api(release=release))
    assert not report['ready_for_approval']
    assert report['remote']['tag_status'] == 'collision'


def test_same_version_with_different_published_setup_bytes_is_reported(tmp_path, monkeypatch):
    candidate = _candidate(tmp_path, monkeypatch)
    _, _, artifact, *_ = candidate
    release = {'tag_name': 'RunDows-v1.2.3', 'draft': False,
               'prerelease': False, 'assets': [{
                   'name': artifact.name, 'size': artifact.stat().st_size,
                   'digest': 'sha256:' + '0' * 64}]}
    report = _review(tmp_path, monkeypatch, candidate=candidate,
                     api=_api(release=release))
    assert not report['ready_for_approval']
    assert report['remote']['existing_setup_match'] == 'different'
    assert any('farklı içeriğe' in reason for reason in report['reasons'])


def test_existing_git_tag_without_release_blocks_candidate(tmp_path, monkeypatch):
    ref = {'ref': 'refs/tags/RunDows-v1.2.3'}
    report = _review(tmp_path, monkeypatch, api=_api(ref=ref))
    assert not report['ready_for_approval']
    assert report['remote']['tag_status'] == 'collision'


def test_version_downgrade_blocks_candidate(tmp_path, monkeypatch):
    newer = [{'tag_name': 'RunDows-v9.0.0', 'draft': False, 'prerelease': False}]
    report = _review(tmp_path, monkeypatch, api=_api(latest=newer))
    assert not report['ready_for_approval']
    assert report['remote']['version_status'] == 'downgrade'
    assert any('ileri olmalı' in reason for reason in report['reasons'])


def test_owned_partial_draft_requires_existing_asset_hash_match(tmp_path, monkeypatch):
    candidate = _candidate(tmp_path, monkeypatch)
    source, output, artifact, *_ = candidate
    release = {'tag_name': 'RunDows-v1.2.3', 'draft': True, 'prerelease': False,
               'author': {'login': 'current-user'},
               'assets': [{'name': artifact.name}]}
    report = _review(tmp_path, monkeypatch, candidate=candidate, source=source,
                     api=_api(release=release, downloaded_bytes=artifact.read_bytes()))
    assert report['remote']['partial_draft_verified'] is True
    assert report['remote']['tag_status'] == 'verified-draft'


def test_partial_draft_with_wrong_owner_is_not_accepted(tmp_path, monkeypatch):
    candidate = _candidate(tmp_path, monkeypatch)
    _, _, artifact, *_ = candidate
    release = {'tag_name': 'RunDows-v1.2.3', 'draft': True, 'prerelease': False,
               'author': {'login': 'other-user'}, 'assets': [{'name': artifact.name}]}
    report = _review(tmp_path, monkeypatch, candidate=candidate,
                     api=_api(release=release))
    assert report['remote']['partial_draft_verified'] is False
    assert report['remote']['tag_status'] == 'unowned-draft'


def test_partial_draft_with_wrong_asset_hash_is_not_accepted(tmp_path, monkeypatch):
    candidate = _candidate(tmp_path, monkeypatch)
    _, _, artifact, *_ = candidate
    release = {'tag_name': 'RunDows-v1.2.3', 'draft': True, 'prerelease': False,
               'author': {'login': 'current-user'}, 'assets': [{'name': artifact.name}]}
    report = _review(tmp_path, monkeypatch, candidate=candidate,
                     api=_api(release=release, downloaded_bytes=b'wrong bytes'))
    assert report['remote']['partial_draft_verified'] is False


def test_missing_windows_acceptance_evidence_blocks_candidate(tmp_path, monkeypatch):
    report = _review(tmp_path, monkeypatch, windows_test=None)
    assert not report['ready_for_approval']
    assert any(item['key'] == 'windows-test' and item['status'] == 'missing'
               for item in report['checks'])


def test_unverified_teacher_updater_chain_stays_blocked(tmp_path, monkeypatch):
    candidate = _candidate(tmp_path, monkeypatch, app='ogretmen-asistani')
    monkeypatch.setattr('windows_artifact_check.release_version', lambda *_args: '1.2.3')
    report = _review(tmp_path, monkeypatch, candidate=candidate)
    assert not report['ready_for_approval']
    assert any(item['key'] == 'signature' and item['status'] == 'missing'
               for item in report['checks'])
    assert any(item['key'] == 'manifest' and item['status'] == 'missing'
               for item in report['checks'])


def test_report_never_grants_publication_authority(tmp_path, monkeypatch):
    report = _review(tmp_path, monkeypatch)
    assert report['publication_authorized'] is False
    assert report['published'] is False


def test_manual_mode_does_not_request_auto_release_review():
    source = (Path(__file__).resolve().parents[2] / 'main.py').read_text(encoding='utf-8')
    expert = (Path(__file__).resolve().parents[2] / 'packpilot_core/ui/expert_source_mixin.py').read_text(encoding='utf-8')
    automatic = expert.split('    def _check_registered_source(self):', 1)[1].split('    def ', 1)[0]
    manual = source.split('    def _start(self):', 1)[1].split(
        '    def ', 1)[0]
    assert 'self._check_expert_source()' in automatic
    assert '--release-review' not in automatic
    assert '--release-review' not in manual


def test_publish_without_explicit_approval_is_rejected():
    import common_release_final

    with patch.object(common_release_final, 'approval_text', return_value='PUBLISH exact target'):
        with pytest.raises(ValueError, match='açık onay'):
            common_release_final.publish({}, 'trusted-key', approval='')
