"""Generic publishing binds project identity, signature and final user approval."""
from hashlib import sha256
import json
from types import SimpleNamespace
from pathlib import Path

import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, PrivateFormat, NoEncryption

import universal_release


@pytest.mark.parametrize('app,technology', [('sample-python','python'), ('sample-node','electron'),
                                            ('sample-dotnet','dotnet'), ('packpilot','source-windows-setup')])
def test_generic_manifest_signed_for_application_and_tampering_rejected(tmp_path, monkeypatch, capsys, app, technology):
    setup = tmp_path / f'Öğretmen Asistanı {app}-1.2.3-Setup-x64.exe'
    setup.write_bytes(b'synthetic setup')
    key = Ed25519PrivateKey.generate()
    public = key.public_key()
    public_path = tmp_path / 'trusted.pem'
    public_path.write_bytes(public.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
    private_path = tmp_path / 'local-signing-key.pem'
    private_path.write_bytes(key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
    pin = sha256(public.public_bytes(Encoding.Raw, PublicFormat.Raw)).hexdigest()
    config = tmp_path / 'keys.json'
    config.write_text(json.dumps({'keys': {app: {'path': str(private_path), 'fingerprint': pin}}}))
    target = SimpleNamespace(release_repository='owner/releases', source_repository=f'owner/{app}',
                             tag=f'{app}-v1.2.3')
    product = app
    if app == 'packpilot':
        from common_release_layout import layout
        import secure_update
        target = layout(app, '1.2.3')
        product = 'PackPilot'
        policy = {'app': product, 'repository': target.release_repository, 'key_sha256': pin}
        monkeypatch.setattr(secure_update, 'load_policy', lambda _: (policy, public))
    digest = sha256(setup.read_bytes()).hexdigest()
    package = {'app': app, 'version': '1.2.3', 'artifact': setup, 'sha256': digest, 'destination': target}
    receipt = {'delivery': {'app_id': f'net.example.{app}', 'architecture': 'x64'}, 'technology': technology}
    normalized = {'sha256': digest}
    monkeypatch.setattr(universal_release, 'package_evidence', lambda _: (package, receipt, normalized, tmp_path))
    profile = tmp_path / 'profile.json'
    entry = {'app_id': receipt['delivery']['app_id'], 'repository': target.release_repository,
             'trusted_fingerprint': pin, 'manifest_app': product,
             'release_tag': target.tag.replace('1.2.3', '{version}'),
             'manifest_name_pattern': f'{product}-{{version}}-manifest.json'}
    profile.write_text(json.dumps({'schema': 1, 'applications': {app: entry}}))
    plan = universal_release.prepare(setup, tmp_path / 'staging', config, profile, public_path)
    if app == 'packpilot':
        assert plan['files'][0]['name'] == 'PackPilot-1.2.3-64bit.exe'
        assert plan['files'][0]['sha256'] == digest
        assert setup.is_file()
    assert universal_release.recheck(plan) == plan
    assert len(plan['files']) == 4
    if app == 'sample-python':
        import common_release_draft
        calls = []

        def upload(data, *, notes, api, before_verify):
            assert data['files'] == plan['files']
            calls.append('upload')
            before_verify()
            calls.append('verify')
            return {'verified': True, 'draft': True}

        monkeypatch.setattr(common_release_draft, '_upload_verified_plan', upload)
        result = universal_release.main([
            'draft', '--artifact', str(setup), '--staging', str(tmp_path / 'staging'),
            '--config', str(config), '--profile', str(profile), '--key', str(public_path), '--approve-draft',
        ])
        messages = capsys.readouterr().out.splitlines()
        assert result == 0 and calls == ['upload', 'verify']
        assert [line for line in messages if line.startswith('[')] == [
            f'[{index}] {name}' for index, name in enumerate(universal_release.DRAFT_STAGES, 1)]
        assert any('SHA-256:' in line for line in messages)
        assert any('Ed25519 anahtarı' in line for line in messages)
        assert all(str(private_path) not in line for line in messages)
    checksum = Path(plan['files'][3]['path'])
    original = checksum.read_bytes()
    checksum.write_bytes(original.replace(b'  ', b'  \xff', 1))
    plan['files'][3] = universal_release.file_record(checksum)
    with pytest.raises(UnicodeDecodeError):
        universal_release.recheck(plan)
    checksum.write_bytes(original)
    plan['files'][3] = universal_release.file_record(checksum)
    sig = Path(plan['files'][2]['path'])
    sig.write_bytes(b'0' * 128)
    plan['files'][2] = universal_release.file_record(sig)
    with pytest.raises(ValueError, match='manifest imzası geçersiz'):
        universal_release.recheck(plan)


def test_draft_and_publish_fail_before_any_network_without_approval(monkeypatch):
    def network(*_):
        pytest.fail('network used without user approval')
    with pytest.raises(ValueError, match='açık onay'):
        universal_release.stage({}, authorized=False, api=network)
    import common_release_final
    monkeypatch.setattr(common_release_final, 'approval_text', lambda _: 'exact-approval')
    with pytest.raises(ValueError, match='Son yayın onayı'):
        universal_release.publish({}, approval='wrong', api=network)
def test_wrong_public_key_cannot_establish_publisher_trust(tmp_path):
    first = Ed25519PrivateKey.generate().public_key()
    second = Ed25519PrivateKey.generate().public_key()
    path = tmp_path / 'wrong.pem'
    path.write_bytes(second.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
    pin = sha256(first.public_bytes(Encoding.Raw, PublicFormat.Raw)).hexdigest()
    with pytest.raises(ValueError, match='parmak iziyle eşleşmiyor'):
        universal_release.trusted_public(path, pin)


def test_setup_without_execution_job_stays_blocked(tmp_path, monkeypatch):
    import release_from_result
    import generic_test_receipt
    import generic_job_evidence

    record_path = tmp_path / 'paket.json'
    record_path.write_text('{}')
    monkeypatch.setattr(release_from_result, 'inspect_setup', lambda _: {
        'app': 'demo', 'destination': object(), 'artifact': tmp_path / 'Setup.exe', 'receipt': record_path,
        'tested': True})
    monkeypatch.setattr(generic_test_receipt, 'normalize', lambda *args: {})
    def no_job(*args, required):
        assert required
        raise ValueError('Ortak iş kaydı eksik')
    monkeypatch.setattr(generic_job_evidence, 'verify_delivery', no_job)
    with pytest.raises(ValueError, match='Ortak iş kaydı eksik'):
        universal_release.package_evidence(tmp_path / 'Setup.exe')

def test_release_trust_is_user_scoped_and_does_not_depend_on_bundled_app_keys(tmp_path):
    from release_preparation_dialog import resolve_release_trust
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    import hashlib

    app = 'ogretmen-asistani'
    assert resolve_release_trust(tmp_path, {}, app) == {'profile': '', 'key': ''}
    settings = tmp_path / 'settings.json'
    trust_dir = tmp_path / '.package-pilotage' / 'release-trust' / app
    trust_dir.mkdir(parents=True)
    pem = Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    fp = hashlib.sha256(__import__('cryptography.hazmat.primitives.serialization', fromlist=['load_pem_public_key']).load_pem_public_key(pem).public_bytes(Encoding.Raw, PublicFormat.Raw)).hexdigest()
    (trust_dir / 'publisher-public.pem').write_bytes(pem)
    (trust_dir / 'release-profile.json').write_text(json.dumps({'schema': 1, 'applications': {app: {'trusted_fingerprint': fp}}}), encoding='utf-8')
    trust = resolve_release_trust(tmp_path, {}, app, settings=settings)
    universal_release.trusted_public(trust['key'], fp)
    assert Path(trust['profile']).is_file()
    assert resolve_release_trust(tmp_path, {}, 'another-app', settings=settings) == {'profile': '', 'key': ''}

@pytest.mark.parametrize('previous_release', [False, True])
def test_first_release_key_provisioning(tmp_path, monkeypatch, previous_release):
    from common_release_layout import layout
    from release_preparation_dialog import provision_release_trust, resolve_release_trust
    from signing_manager import key_status

    app = 'playlist-studio'
    version = '1.2.3'
    target = layout(app, version)
    setup = tmp_path / 'RunDows-1.2.3-Setup-x64.exe'
    package = dict(app=app, version=version, sha256='1' * 64,
                   destination=target, artifact=setup)
    receipt = {'delivery': {'app_id': 'net.example.rundows'}}
    monkeypatch.setattr(universal_release, 'package_evidence', lambda _: (package, receipt, {}, None))
    settings = tmp_path / 'signing.json'

    def api(*args):
        return json.dumps([{'tag_name': target.tag, 'draft': False}] if previous_release else [])

    if previous_release:
        with pytest.raises(ValueError, match='yayın geçmişi var'):
            provision_release_trust(tmp_path, settings, package, api=api)
        assert key_status(settings, app) is None
    else:
        chosen = tmp_path / 'chosen-keys'
        chosen.mkdir()
        trust = provision_release_trust(tmp_path, settings, package, key_directory=chosen, api=api)
        entry = json.loads(Path(trust['profile']).read_text(encoding='utf-8'))['applications'][app]
        assert entry['release_tag'].replace('{version}', version) == target.tag
        assert trust == resolve_release_trust(tmp_path, {}, app, settings=settings)
        record = key_status(settings, app)
        assert Path(record['path']).parent == chosen
        assert Path(record['path']).with_suffix('.pub.pem').is_file()
        universal_release.trusted_public(trust['key'], record['fingerprint'])
        with pytest.raises(ValueError, match='mevcut yayın anahtarı kullanılmalı|zaten var'):
            provision_release_trust(tmp_path, settings, package, api=api)
        assert key_status(settings, app) == record


@pytest.mark.parametrize('selection', ['cancel', 'create', 'select'])
def test_first_release_continues_with_same_setup_after_key_folder_selection(
        tmp_path, monkeypatch, selection):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from PySide6.QtWidgets import QFileDialog
    from common_release_layout import layout
    import release_preparation_dialog as release

    setup = tmp_path / 'Existing-Setup.exe'
    package = {'app': 'playlist-studio', 'destination': layout('playlist-studio', '1.2.3'),
               'artifact': setup}
    settings = tmp_path / 'signing.json'
    chosen = str(tmp_path / 'keys')
    context = {}
    host = SimpleNamespace()
    provision = Mock(side_effect=AssertionError('Anahtar işlemi arayüzde çalıştırıldı.'))
    start = Mock(return_value=True)
    private = str(tmp_path / 'existing.key')
    monkeypatch.setattr(release, 'choose_signing_action', lambda *args: 'select' if selection == 'select' else 'create')
    monkeypatch.setattr(QFileDialog, 'getExistingDirectory', lambda *args: chosen if selection == 'create' else '')
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda *args: (private, ''))
    monkeypatch.setattr(release, 'provision_release_trust', provision)
    monkeypatch.setattr(release, 'start_universal', start)

    assert release.provision_and_start_draft(host, tmp_path, settings, package, context,
                                             after_build=True) == (selection != 'cancel')
    provision.assert_not_called()
    if selection != 'cancel':
        picked = (chosen, None) if selection == 'create' else (None, private)
        start.assert_called_once_with(host, tmp_path, settings, package, context, 'universal-draft',
                                      draft_approved=True, signing_choice=picked)
    else:
        start.assert_not_called()


def test_universal_draft_rejects_changed_setup_before_enrolling_key(tmp_path, monkeypatch, capsys):
    import release_preparation_dialog as dialog
    from operation_result_summary import stage_summary

    target = SimpleNamespace(release_repository='owner/releases', tag='Demo-v1.2.3')
    artifact = tmp_path / 'Demo.exe'
    package = dict(artifact=artifact, sha256='b' * 64, app='demo', version='1.2.3', destination=target)
    monkeypatch.setattr(universal_release, 'package_evidence', lambda _: (package, {}, {}, tmp_path))
    monkeypatch.setattr(dialog, 'prepare_signing_choice',
                        lambda *args: pytest.fail('Değişen paket için anahtar kaydedildi.'))
    code = universal_release.main([
        'draft', '--artifact', str(artifact), '--staging', str(tmp_path), '--config', str(tmp_path / 'keys'),
        '--approve-draft', '--prepare-signing-key', '--expected-sha256', 'a' * 64,
        '--expected-app', 'demo', '--expected-version', '1.2.3', '--expected-repository',
        'owner/releases', '--expected-tag', 'Demo-v1.2.3',
    ])
    messages = capsys.readouterr().out.splitlines()
    assert code == 1
    assert any('Onaylanan Setup veya yayın hedefi değişti' in line for line in messages)
    stages = stage_summary(messages, code, universal_release.DRAFT_STAGES, preserve_titles=True)
    assert stages[1]['status'] == 'Başarısız'
    assert all(stage['status'].startswith('Başlamadı') for stage in stages[2:])


@pytest.mark.parametrize('step,stages', [('universal-draft', universal_release.DRAFT_STAGES),
                                         ('universal-publish', universal_release.PUBLISH_STAGES)])
def test_release_launcher_supplies_the_journal_plan(tmp_path, step, stages):
    from unittest.mock import Mock
    from release_preparation_dialog import launch

    host = SimpleNamespace(thread=object(), _launch=Mock())
    assert launch(host, tmp_path, {'app': 'demo', 'version': '1.2.3'},
                  step, ['universal_release.py', 'action'], 'Yayın')
    assert host._launch.call_args.kwargs == {'release_app': 'demo', 'workflow_stages': stages}


def test_resume_uses_saved_setup_after_restart_and_rejects_a_changed_digest(tmp_path, monkeypatch):
    from unittest.mock import Mock
    from PySide6.QtWidgets import QDialog, QMessageBox
    from common_release_layout import layout
    import release_from_result
    import release_preparation_dialog as release

    setup = tmp_path / 'PackPilot-1.3.25-64bit.exe'
    target = layout('packpilot', '1.3.25')
    pending = {'artifact': str(setup), 'app': 'packpilot', 'sha256': 'a' * 64, 'automatic': True}
    package = {'artifact': setup, 'name': 'PackPilot', 'app': 'packpilot',
               'destination': target, 'sha256': pending['sha256'],
               'managed_job': 'existing-job', 'universal_available': True, 'problem': ''}
    host = SimpleNamespace(thread=None, config={'pending_release_setup': pending},
                           _release_preparation_context={}, _release_session={},
                           expert_package_output_folder=SimpleNamespace(text=lambda: ''),
                           selected_application_id=lambda: None, _save_config=Mock(),
                           _refresh_pending_release_button=Mock())
    reader = Mock(return_value=package)
    warning = Mock()
    dialog = Mock()
    dialog.return_value.exec.return_value = QDialog.Rejected
    monkeypatch.setattr(release_from_result, 'inspect_setup', reader)
    monkeypatch.setattr(release, 'inspect_in_background', lambda _host, task: task())
    monkeypatch.setattr(release, 'ReleasePreparationDialog', dialog)
    monkeypatch.setattr(QMessageBox, 'warning', warning)

    settings = tmp_path / 'settings.json'
    release.open_preparation(host, tmp_path, settings, {}, resume=pending)
    reader.assert_called_once_with(str(setup))
    dialog.assert_called_once()
    assert host._release_preparation_context['automatic_publication']
    package['sha256'] = 'b' * 64
    release.open_preparation(host, tmp_path, settings, {}, resume=pending)
    warning.assert_called_once()
    dialog.assert_called_once()


def test_pending_release_candidates_keep_other_apps_and_versions():
    from pending_release import candidates, finish, remember

    first = {'artifact': 'First.exe', 'app': 'demo', 'sha256': 'a' * 64}
    second = {'artifact': 'Second.exe', 'app': 'demo', 'sha256': 'b' * 64}
    config = {'pending_release_setup': first}
    assert remember(config, second)
    assert candidates(config) == [second, first]
    assert finish(config, 'demo', second['sha256'])
    assert candidates(config) == [first]
def test_existing_mediasist_checks_version_before_key_enrollment(tmp_path, monkeypatch):
    import release_preparation_dialog as dialog
    import release_version_guard as guard
    app = 'gh-mburakharput-mediasist'
    target = SimpleNamespace(tag='MediAsist-v10.29.0', release_repository='owner/releases')
    package = dict(app=app, version='10.29.0', destination=target, sha256='a'*64,
                   artifact=tmp_path/'Setup.exe', updater_contract='mediasist')
    receipt = {'delivery': {'app_id': 'sample'}}
    (tmp_path/'source').mkdir()
    (tmp_path/'source'/'release-config.json').write_text(json.dumps(dict(
        asset_prefix='MediAsist', tag_prefix='MediAsist-v', repository='owner/releases',
        signing_public_key='01'*32)), encoding='utf-8')
    monkeypatch.setattr(universal_release, 'package_evidence', lambda _: (package, receipt, {}, tmp_path))
    def existing(*args, **kwargs):
        raise guard.ExistingReleaseError('existing')
    monkeypatch.setattr(guard, 'require_first_release', existing)
    monkeypatch.setattr(guard, 'layout', lambda *_: SimpleNamespace(tag='MediAsist-v0.0.0',
                                                                    release_repository='owner/releases'))
    api = lambda *_: json.dumps([dict(tag_name='MediAsist-v2026.10.28.2', draft=False, prerelease=False)])
    settings = tmp_path/'settings.json'
    with pytest.raises(ValueError, match='ileri olmalı'):
        dialog.provision_release_trust(tmp_path, settings, package, api=api)
    assert not settings.exists()


def test_trust_only_never_starts_draft(tmp_path, monkeypatch):
    from unittest.mock import Mock
    from types import SimpleNamespace
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    import release_preparation_dialog as release
    from common_release_layout import layout
    package = dict(app='playlist-studio', artifact=tmp_path / 'Setup.exe',
                   destination=layout('playlist-studio', '1.2.3'))
    context = {}
    trust = {'profile': 'profile.json', 'key': 'public.pem'}
    provision = Mock(return_value=trust)
    start = Mock(side_effect=AssertionError('Unexpected draft'))
    monkeypatch.setattr(release, 'choose_signing_action', lambda *a: 'create')
    monkeypatch.setattr(QFileDialog, 'getExistingDirectory', lambda *a: str(tmp_path))
    monkeypatch.setattr(QMessageBox, 'information', lambda *a: None)
    monkeypatch.setattr(release, 'inspect_in_background', lambda host, task, message: task())
    monkeypatch.setattr(release, 'provision_release_trust', provision)
    monkeypatch.setattr(release, 'start_universal', start)
    assert release.provision_and_start_draft(SimpleNamespace(), tmp_path,
        tmp_path / 'signing.json', package, context, trust_only=True)
    assert context == trust
    provision.assert_called_once()
    start.assert_not_called()
