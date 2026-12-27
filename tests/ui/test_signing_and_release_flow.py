"""r442: Stage 7 (signing & first-time key provisioning) and Stage 8 (GitHub release) safety tests."""
import os
from pathlib import Path
import pytest


def test_signing_and_release_actions_never_crash_with_keyerror_when_no_catalog_app_selected(monkeypatch):
    """Dropping a local source clears app_choice to placeholder index 0; signing and release
    actions must show a clean warning instead of crashing with KeyError."""
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QMessageBox
    import main

    app = QApplication.instance() or QApplication([])
    warnings = []
    monkeypatch.setattr(QMessageBox, 'warning', lambda _p, title, text, *a, **k: warnings.append((title, text)))

    win = main.MainWindow()
    try:
        win.app_choice.setCurrentIndex(0)
        assert win.selected_application_id() is None

        win._register_key()
        win._export_public_key()
        win._verify_registered_key()
        win._copy_signing_fingerprint()
        win._sign_reviewed_candidate()
        assert win._select_release_job() is None
        win._sign_mizansen_bridge()
        assert len(warnings) >= 6
    finally:
        win.close()
        app.processEvents()


def test_ensure_or_provision_signing_key_creates_key_and_public_only_companion_pem(tmp_path, monkeypatch):
    """Guided first-time Ed25519 key creation requires explicit user approval, enrolls the key,
    and writes a companion public-only .pub.pem (never private key material)."""
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QMessageBox
    import packpilot_core.ui.signing_actions_mixin as sam
    import signing_key_directory
    import main

    app = QApplication.instance() or QApplication([])
    cfg = tmp_path / 'signing.json'
    key_dir = tmp_path / 'keys'
    key_dir.mkdir()
    monkeypatch.setattr(sam, 'SIGNING_SETTINGS', cfg)
    monkeypatch.setattr(signing_key_directory, 'key_directory', lambda _c: key_dir)
    monkeypatch.setattr(sam, 'configured_signing_directory', lambda _c: key_dir)

    win = main.MainWindow()
    try:
        # 1. User declines -> no key created
        monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: QMessageBox.StandardButton.No)
        assert win._ensure_or_provision_signing_key('demo-app') is None
        assert not (key_dir / 'demo-app.key').exists()

        # 2. User approves -> key created + public-only .pub.pem written
        infos = []
        monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: QMessageBox.StandardButton.Yes)
        monkeypatch.setattr(QMessageBox, 'information', lambda _p, t, m, *a, **k: infos.append((t, m)))
        record = win._ensure_or_provision_signing_key('demo-app')
        assert record is not None
        assert record.get('fingerprint')
        pub_pem = key_dir / 'demo-app.pub.pem'
        assert pub_pem.is_file()
        pub_text = pub_pem.read_text(encoding='utf-8')
        assert 'BEGIN PUBLIC KEY' in pub_text
        assert 'PRIVATE KEY' not in pub_text
        assert any('Yeni anahtar hazır' in title for title, _ in infos)
    finally:
        win.close()
        app.processEvents()


def test_release_public_key_picker_opens_configured_signing_directory(tmp_path, monkeypatch):
    """_release_public_key opens the PEM picker directly in the configured signing directory."""
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QFileDialog
    import release_workflow_actions as rwa
    import signing_key_directory
    import main

    app = QApplication.instance() or QApplication([])
    cfg = tmp_path / 'signing.json'
    key_dir = tmp_path / 'my-signing-keys'
    key_dir.mkdir()
    monkeypatch.setattr(rwa, 'SIGNING_SETTINGS', cfg)
    monkeypatch.setattr(signing_key_directory, 'key_directory', lambda _c: key_dir)

    seen_dirs = []
    monkeypatch.setattr(QFileDialog, 'getOpenFileName', lambda _p, _t, folder, _f: (seen_dirs.append(folder) or '', ''))

    win = main.MainWindow()
    try:
        win._release_session['trusted_key'] = None
        assert win._release_public_key() is None
        assert seen_dirs == [str(key_dir)]
    finally:
        win.close()
        app.processEvents()


def test_stage5_owns_build_and_package_while_stage6_is_verification_only():
    """Stage 5 (Derleme Merkezi) holds output format/folder + 'Derle ve Paketi Hazırla';
    Stage 6 (Paketleme Merkezi) is strictly output & evidence verification without re-compiling."""
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QPushButton
    import main

    app = QApplication.instance() or QApplication([])
    win = main.MainWindow()
    try:
        build_stage = win._expert_stage_sections[3]
        verify_stage = win._expert_stage_sections[4]

        # Stage 5 owns the output format selector & primary build+package button
        assert 'package_format_choice' in build_stage
        assert verify_stage.get('package_format_choice') is build_stage['package_format_choice']
        stage5_buttons = build_stage['primary'].parentWidget().findChildren(QPushButton)
        assert any(b.text() == 'Derle ve Paketi Hazırla' for b in stage5_buttons)

        # Stage 6 has verification, open folder, and proceed-to-sign (no duplicate compile button)
        stage6_buttons = verify_stage['primary'].parentWidget().findChildren(QPushButton)
        stage6_texts = {b.text() for b in stage6_buttons}
        assert 'Derle ve Paketi Hazırla' not in stage6_texts
        assert 'Paket ve kanıt durumunu incele' in stage6_texts
        assert 'Çıktı klasörünü aç' in stage6_texts
        assert 'İmza aşamasına geç' in stage6_texts

        # Clicking 'İmza aşamasına geç' jumps straight to Stage 7 (index 5)
        go_sign = next(b for b in stage6_buttons if b.text() == 'İmza aşamasına geç')
        go_sign.click()
        app.processEvents()
        assert win.stage_stack.currentIndex() == 5
    finally:
        win.close()
        app.processEvents()


def test_workspace_uses_short_names_to_prevent_windows_max_path_lnk1104(tmp_path):
    """Disposable build workspaces must use compact names (pp-<8hex>) so nested
    MSVC link.exe / Cargo target paths stay well below Windows 260-char MAX_PATH."""
    import generic_exe

    with generic_exe.workspace(tmp_path) as work:
        assert work.parent == tmp_path
        assert work.name.startswith('pp-')
        assert len(work.name) <= 12
        assert work.is_dir()
    assert not work.exists()


def test_local_package_review_verifies_current_local_build_without_catalog_selection(tmp_path, monkeypatch):
    """Clicking 'Paket ve kanıt durumunu incele' on Stage 6 for a local source build
    must verify and report the built artifact + SHA-256 without demanding a catalog dropdown pick."""
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QMessageBox
    import expert_verified_signing
    import main

    app = QApplication.instance() or QApplication([])
    built = tmp_path / 'MediAsist-0.1.1-Setup-x64.exe'
    built.write_bytes(b'MZ' + b'\x00' * 1024)
    fake_receipt = {'version': '0.1.1', 'sha256': 'a' * 64, 'name': 'MediAsist'}

    monkeypatch.setattr(expert_verified_signing, 'verified_current_build',
                        lambda _win: (built, fake_receipt, ('', 'computer', str(tmp_path))))
    infos = []
    warnings = []
    monkeypatch.setattr(QMessageBox, 'information', lambda _p, title, text, *a, **k: infos.append((title, text)))
    monkeypatch.setattr(QMessageBox, 'warning', lambda _p, title, text, *a, **k: warnings.append((title, text)))

    win = main.MainWindow()
    try:
        win.app_choice.setCurrentIndex(0)
        assert win.selected_application_id() is None
        win._open_local_package_review()
        assert not warnings
        assert len(infos) == 1
        assert 'Paket ve kanıt doğrulandı' in infos[0][0]
        assert 'MediAsist-0.1.1-Setup-x64.exe' in infos[0][1]
        assert 'a' * 64 in infos[0][1]
    finally:
        win.close()
        app.processEvents()


def test_recovery_build_succeeds_on_empty_session_even_when_stale_version_text_present(tmp_path, monkeypatch):
    """Selecting 'Önceki derlemeyi seç' right after reopening PackPilot (no source/app selected)
    must adopt the receipt's verified version even if host.version still shows a default/stale value."""
    import expert_verified_signing
    import generic_exe
    from types import SimpleNamespace

    exe = tmp_path / 'MediAsist-0.1.1-Setup-x64.exe'
    exe.write_bytes(b'MZ' + b'\x00' * 128)
    fake_receipt = {
        'version': '0.1.1',
        'sha256': 'b' * 64,
        'source_sha256': 'c' * 64,
        'delivery': {
            'name': 'MediAsist',
            'version': '0.1.1',
            'app_id': 'com.mediasist.desktop.next',
            'identity_origin': 'local',
        },
    }
    monkeypatch.setattr(generic_exe, 'verified_result_receipt', lambda res, **kw: (exe, fake_receipt))

    host = SimpleNamespace(
        version=SimpleNamespace(text=lambda: '1.3.29'),
        selected_application_id=lambda: None,
        _expert_profile_context=lambda: ('', 'computer', ''),
        registered_projects={},
        expert_profile_inputs={},
    )
    actual, receipt, _ctx, result = expert_verified_signing.verified_recovery_build(
        host, str(exe), allow_unselected=True
    )
    assert actual == exe
    assert receipt['version'] == '0.1.1'
    assert result['recovery_app'] == 'mediasist'
    assert result['recovery_local_unregistered'] is True


def test_local_github_pr_stages_approved_paths_with_force_for_nested_gitignore(monkeypatch):
    """Approved PR paths must be staged with --force so nested .gitignore rules
    (such as Tauri 2 src-tauri/gen/schemas/*.json) never cause git add exit 1."""
    import local_github_pr

    recorded = []
    monkeypatch.setattr(local_github_pr, 'run', lambda *args, **kw: recorded.append(args) or '')
    local_github_pr.stage_git_paths(
        Path('.'),
        [Path('desktop-next/src-tauri/.gitignore'), Path('desktop-next/src-tauri/gen/schemas/acl-manifests.json')],
        force=True,
    )
    assert recorded
    assert recorded[0][:4] == ('git', 'add', '--force', '--')
    assert 'desktop-next/src-tauri/gen/schemas/acl-manifests.json' in recorded[0]


def test_project_registry_explicit_app_id_migration_requires_opt_in(tmp_path):
    """By default save_project keeps app_id immutable; with explicit user approval
    (allow_app_id_migration=True) a technology rewrite (e.g. Python -> Rust/Tauri)
    can cleanly migrate the registered app_id and source_facts."""
    import project_registry

    reg = tmp_path / 'projects.json'
    initial = {
        'id': 'mediasist',
        'name': 'MediAsist',
        'source_type': 'github',
        'repository': 'owner/MediAsist',
        'kind': 'windows',
        'app_id': '56a9ea1b-5e25-4c9b-acf3-b576dda217d8',
        'enabled': True,
    }
    project_registry.save_project(reg, initial, replace=False)

    migrated = {
        **initial,
        'app_id': 'com.mediasist.desktop.next',
        'source_facts': {'app_id': 'com.mediasist.desktop.next', 'technology': 'Rust + Tauri', 'version': '0.1.1'},
    }
    # Without explicit approval -> still rejected!
    with pytest.raises(ValueError, match='değiştirilemez'):
        project_registry.save_project(reg, migrated, replace=True)

    # With explicit user approval -> cleanly updated!
    saved = project_registry.save_project(reg, migrated, replace=True, allow_app_id_migration=True)
    assert saved['app_id'] == 'com.mediasist.desktop.next'
    assert saved['source_facts']['technology'] == 'Rust + Tauri'


def test_approved_binding_contract_fail_closed_and_valid(tmp_path):
    """Explicit operator updater_binding resolves a known contract only when
    approved=True AND both app_id and repository match exactly (fail closed)."""
    import project_registry
    from common_application_identity import approved_binding_contract, contract_for

    base = {
        'id': 'gh-owner-app',
        'name': 'SampleApp',
        'source_type': 'github',
        'repository': 'owner/SampleApp',
        'kind': 'windows',
        'app_id': 'com.example.desktop.next',
        'enabled': True,
    }
    valid_binding = {
        'approved': True,
        'contract': 'mediasist',
        'app_id': 'com.example.desktop.next',
        'repository': 'owner/SampleApp',
    }
    project_ok = {**base, 'updater_binding': valid_binding}
    assert approved_binding_contract(project_ok, 'com.example.desktop.next') == 'mediasist'
    assert contract_for('gh-owner-app', 'com.example.desktop.next', records=[project_ok]) == 'mediasist'

    # Fail-closed cases:
    assert approved_binding_contract({**base, 'updater_binding': {**valid_binding, 'approved': False}},
                                     'com.example.desktop.next') is None
    assert approved_binding_contract({**base, 'updater_binding': {**valid_binding, 'app_id': 'com.other.app'}},
                                     'com.example.desktop.next') is None
    assert approved_binding_contract({**base, 'updater_binding': {**valid_binding, 'repository': 'other/repo'}},
                                     'com.example.desktop.next') is None
    assert approved_binding_contract({**base, 'updater_binding': {**valid_binding, 'contract': 'nonexistent'}},
                                     'com.example.desktop.next') is None
    assert approved_binding_contract(base, 'com.example.desktop.next') is None

    # project_registry.validate rejects malformed updater_binding
    reg = tmp_path / 'projects.json'
    saved = project_registry.save_project(reg, project_ok, replace=False)
    assert saved['updater_binding']['contract'] == 'mediasist'
    with pytest.raises(ValueError, match='sözleşme'):
        project_registry.validate({**base, 'updater_binding': 'bad'})
    with pytest.raises(ValueError, match='onayı'):
        project_registry.validate({**base, 'updater_binding': {**valid_binding, 'approved': 'yes'}})
    with pytest.raises(ValueError, match='eksik'):
        project_registry.validate({**base, 'updater_binding': {**valid_binding, 'contract': ''}})


def test_offer_updater_contract_binding_approval_and_cancel(tmp_path, monkeypatch):
    """offer_updater_contract_binding persists binding only on explicit Yes
    and re-inspects the Setup to universal_available=True."""
    import hashlib
    import json
    import github_sync
    import common_release_layout
    import project_registry
    import release_from_result
    import release_preparation_dialog
    from PySide6.QtWidgets import QInputDialog, QMessageBox

    reg = tmp_path / 'projects.json'
    project_registry.save_project(reg, {
        'id': 'gh-mburakharput-mediasist',
        'name': 'MediAsist',
        'source_type': 'github',
        'repository': 'mburakharput/MediAsist',
        'kind': 'windows',
        'app_id': 'com.mediasist.desktop.next',
        'enabled': True,
    }, replace=False)
    monkeypatch.setattr(project_registry, 'registry_path', lambda *a, **kw: reg)
    monkeypatch.setattr(github_sync, 'registry_path', lambda *a, **kw: reg)
    monkeypatch.setattr(release_from_result, 'registry_path', lambda *a, **kw: reg)
    monkeypatch.setattr(release_preparation_dialog, 'registry_path', lambda *a, **kw: reg)
    monkeypatch.setattr(common_release_layout, 'target_for', lambda *a, **kw: 'mburakharput/Software-Releases')

    out_dir = tmp_path / 'out'
    out_dir.mkdir()
    setup_exe = out_dir / 'MediAsist-0.1.1-any.exe'
    setup_exe.write_bytes(b'MZ' + b'\x00' * 128)
    exe_sha = hashlib.sha256(setup_exe.read_bytes()).hexdigest()
    receipt = out_dir / 'paket-kaydi.json'
    receipt.write_text(json.dumps({
        'schema': 2,
        'artifact': setup_exe.name,
        'sha256': exe_sha,
        'source_sha256': 'a' * 64,
        'version': '0.1.1',
        'tests_passed': True,
        'delivery': {
            'format': 'setup',
            'name': 'MediAsist',
            'url': 'https://github.com/mburakharput/MediAsist',
            'app_id': 'com.mediasist.desktop.next',
        },
    }), encoding='utf-8')

    initial_pkg = release_from_result.inspect_setup(setup_exe)
    assert initial_pkg['updater_contract'] is None
    assert initial_pkg['universal_available'] is False
    assert 'güncelleyici sözleşmesi' in initial_pkg['problem']

    # Case 1: User cancels -> stays blocked, registry untouched
    monkeypatch.setattr(QInputDialog, 'getItem', lambda *a, **kw: ('', False))
    cancelled = release_preparation_dialog.offer_updater_contract_binding(None, initial_pkg, reg_path=reg)
    assert cancelled['universal_available'] is False
    assert project_registry.load(reg)[0].get('updater_binding') is None

    # Case 2: User selects MediAsist (mediasist) and explicitly confirms Yes
    monkeypatch.setattr(QInputDialog, 'getItem', lambda *a, **kw: ('MediAsist (mediasist)', True))
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **kw: QMessageBox.Yes)
    bound = release_preparation_dialog.offer_updater_contract_binding(None, initial_pkg, reg_path=reg)
    assert bound['updater_contract'] == 'mediasist'
    assert bound['universal_available'] is True
    assert bound['problem'] == ''
    assert bound['destination'].tag == 'MediAsist-v0.1.1'
    saved_binding = project_registry.load(reg)[0]['updater_binding']
    assert saved_binding == {
        'approved': True,
        'contract': 'mediasist',
        'app_id': 'com.mediasist.desktop.next',
        'repository': 'mburakharput/MediAsist',
    }


def test_offer_trust_profile_app_id_migration(tmp_path, monkeypatch):
    """offer_trust_profile_app_id_migration updates ONLY app_id in release-profile.json
    after explicit Yes approval, and only when the registered project already matches."""
    import json
    import project_registry
    import release_preparation_dialog
    import universal_release
    from common_release_layout import ReleaseLayout
    from PySide6.QtWidgets import QMessageBox

    reg = tmp_path / 'projects.json'
    project_registry.save_project(reg, {
        'id': 'gh-mburakharput-mediasist',
        'name': 'MediAsist',
        'source_type': 'github',
        'repository': 'mburakharput/MediAsist',
        'kind': 'windows',
        'app_id': 'com.mediasist.desktop.next',
        'enabled': True,
    }, replace=False)

    pin = 'b' * 64
    profile_path = tmp_path / 'release-profile.json'
    profile_path.write_text(json.dumps({
        'schema': 1,
        'applications': {
            'gh-mburakharput-mediasist': {
                'app_id': '56a9ea1b-5e25-4c9b-acf3-b576dda217d8',
                'repository': 'mburakharput/Software-Releases',
                'release_tag': 'MediAsist-v{version}',
                'manifest_app': 'MediAsist',
                'manifest_name_pattern': 'MediAsist-{version}-manifest.json',
                'trusted_fingerprint': pin,
            }
        }
    }), encoding='utf-8')

    package = {'app': 'gh-mburakharput-mediasist', 'app_id': 'com.mediasist.desktop.next'}
    context = {'profile': str(profile_path)}

    # Case 1: Foreign app_id not in registry -> never prompts, never modifies
    prompted = {'count': 0}
    def fake_no(*a, **kw):
        prompted['count'] += 1
        return QMessageBox.No
    monkeypatch.setattr(QMessageBox, 'question', fake_no)
    assert release_preparation_dialog.offer_trust_profile_app_id_migration(
        None, {'app': 'gh-mburakharput-mediasist', 'app_id': 'com.foreign.other'}, context, reg_path=reg
    ) is True
    assert prompted['count'] == 0

    # Case 2: Matching migrated project, user clicks No -> returns False, profile unchanged
    assert release_preparation_dialog.offer_trust_profile_app_id_migration(
        None, package, context, reg_path=reg
    ) is False
    assert prompted['count'] == 1
    assert json.loads(profile_path.read_text(encoding='utf-8'))['applications']['gh-mburakharput-mediasist']['app_id'] == '56a9ea1b-5e25-4c9b-acf3-b576dda217d8'

    # Case 3: User clicks Yes -> ONLY app_id updated, fingerprint preserved, load_profile succeeds
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **kw: QMessageBox.Yes)
    assert release_preparation_dialog.offer_trust_profile_app_id_migration(
        None, package, context, reg_path=reg
    ) is True
    updated = json.loads(profile_path.read_text(encoding='utf-8'))['applications']['gh-mburakharput-mediasist']
    assert updated['app_id'] == 'com.mediasist.desktop.next'
    assert updated['trusted_fingerprint'] == pin
    assert updated['repository'] == 'mburakharput/Software-Releases'

    dest = ReleaseLayout('gh-mburakharput-mediasist', 'mburakharput/MediAsist',
                         'mburakharput/Software-Releases', 'uygulamalar/gh-mburakharput-mediasist',
                         'MediAsist-v0.1.1')
    loaded = universal_release.load_profile(
        profile_path, 'gh-mburakharput-mediasist', '0.1.1',
        destination=dest, delivery={'app_id': 'com.mediasist.desktop.next'},
        setup_name='MediAsist-0.1.1-any.exe',
    )
    assert loaded['manifest_name'] == 'MediAsist-0.1.1-manifest.json'

# This suite controls repository startup and project registration itself.
OWNS_PROJECT_SETUP = True
