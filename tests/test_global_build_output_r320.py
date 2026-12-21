"""R320: selected shared output root is authoritative in every production entrypoint."""
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
import output_paths


def test_one_saved_output_target_is_used_by_all_modes(tmp_path, monkeypatch):
    prefs = tmp_path / 'prefs.json'
    monkeypatch.setattr(output_paths, 'OUTPUT_PREFERENCES', prefs)
    target = tmp_path / 'My EXE Builds'
    target.mkdir()
    saved = output_paths.save_output_root(target)
    assert saved == target.resolve()
    assert json.loads(prefs.read_text('utf-8'))['directory'] == str(target.resolve())
    assert output_paths.configured_output_root() == target.resolve()
    # Explicit old source/project-specific preferences must not override shared target.
    assert output_paths.default_output('packpilot') == saved
    assert output_paths.output_location('packpilot', tmp_path / 'legacy') == saved
    assert output_paths.default_output('rundows') == saved
    assert output_paths.output_location('rundows', tmp_path / 'somewhere') == saved
    try:
        from package_customization_panel import load
    except ModuleNotFoundError as exc:
        if exc.name != 'PySide6':
            raise
        return  # Qt integration is checked by the Windows runner.
    host = SimpleNamespace(config={
        'package_profiles': {'packpilot': {'output': str(tmp_path / 'old')}}},
        _expert_profile_context=lambda: ('packpilot', 'github', 'mburakharput/PackPilot'),
        selected_source_component=lambda: None,
        selected_application_id=lambda: 'packpilot')
    assert load(host)['output'] == str(saved)


def test_switching_saved_folder_redirects_subsequent_builds(tmp_path, monkeypatch):
    prefs = tmp_path / 'prefs.json'
    monkeypatch.setattr(output_paths, 'OUTPUT_PREFERENCES', prefs)
    first, second = tmp_path / 'First', tmp_path / 'Second'
    first.mkdir(); second.mkdir()
    output_paths.save_output_root(first)
    snapshot = output_paths.default_output('packpilot')
    output_paths.save_output_root(second)
    assert snapshot == first.resolve()  # existing job snapshot remains stable
    assert output_paths.default_output('packpilot') == second.resolve()
    assert output_paths.output_location('packpilot') == second.resolve()


def test_missing_preference_keeps_desktop_default(tmp_path, monkeypatch):
    monkeypatch.setattr(output_paths, 'OUTPUT_PREFERENCES', tmp_path / 'no-file.json')
    expected = tmp_path / 'Desktop' / 'Package-Pilotage-Ciktilar' / 'packpilot'
    assert output_paths.default_output('packpilot', tmp_path / 'Desktop') == expected
    assert output_paths.configured_output_root() is None


def test_invalid_destination_is_refused(tmp_path):
    for target in (tmp_path / 'missing', tmp_path / 'fake.txt', Path(tmp_path.anchor), Path.home()):
        with pytest.raises(ValueError):
            output_paths.validate_output_root(target)
    fake = tmp_path / 'fake.txt'
    fake.write_text('no', encoding='utf-8')
    with pytest.raises(ValueError):
        output_paths.validate_output_root(fake)


def test_missing_or_corrupt_preference_fails_closed(tmp_path, monkeypatch):
    file = tmp_path / 'prefs.json'
    monkeypatch.setattr(output_paths, 'OUTPUT_PREFERENCES', file)
    file.write_text('{bad', encoding='utf-8')
    with pytest.raises(ValueError, match='okunamadı'):
        output_paths.default_output('packpilot')
    file.write_text(json.dumps({'schema': 1, 'directory': str(tmp_path / 'missing')}), encoding='utf-8')
    assert output_paths.configured_output_root() is None
    assert output_paths.default_output('packpilot') == output_paths.desktop_path() / 'Package-Pilotage-Ciktilar' / 'packpilot'


def test_symlink_to_another_directory_rejected(tmp_path):
    real = tmp_path / 'real'; real.mkdir()
    link = tmp_path / 'link'
    try:
        link.symlink_to(real, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('Symlink creation not permitted here')
    with pytest.raises(ValueError, match='bağlantı|junction'):
        output_paths.validate_output_root(link)


def test_shared_output_is_wired_into_build_entrypoints():
    root = Path(__file__).resolve().parents[1]
    # On-screen editor construction is resilient to deleted build folders,
    # while real build entry points retain strict configured_output_root.
    assert 'startup_output_root' in (root / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    assert 'startup_output_root' in (root / 'src/packaging/generic_package_page.py').read_text(encoding='utf-8')
    assert 'configured_output_root' in (root / 'src/ui/main_workflow_actions.py').read_text(encoding='utf-8')
    assert 'configured_output_root' in (root / 'src/ui/package_customization_panel.py').read_text(encoding='utf-8')
    assert 'default_output(app)' in (root / 'src/runner/queue_local_runner.py').read_text(encoding='utf-8')
    assert 'default_output(app)' in (root / 'src/publishing/workflow.py').read_text(encoding='utf-8')
    assert 'settingsBuildOutputDirectory' in (root / 'src/ui/main_page_builders.py').read_text(encoding='utf-8')
