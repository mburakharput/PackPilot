from ui_contract_sources import read_ui_contract
from pathlib import Path
import pytest
from output_paths import default_output, output_location
from workflow import commands


def test_desktop_default_is_not_source_checkout(tmp_path):
    actual = default_output('izrota', tmp_path / 'Desktop')
    assert actual == tmp_path / 'Desktop' / 'Package-Pilotage-Ciktilar' / 'izrota'


def test_output_override(tmp_path, monkeypatch):
    monkeypatch.setattr('output_paths.configured_output_root', lambda: None)
    custom = tmp_path / 'Dışa aktar'
    assert output_location('izrota', str(custom)) == custom.resolve()


def test_invalid_app_identifier_is_rejected():
    with pytest.raises(ValueError):
        default_output('../bad')


def test_build_uses_persistent_output(tmp_path, monkeypatch):
    monkeypatch.setattr('output_paths.configured_output_root', lambda: None)
    destination = tmp_path / 'appdata' / 'workspace' / 'izrota'
    output = tmp_path / 'Desktop' / 'Paketleme Merkezi' / 'izrota'
    assert output_location('izrota', output) == output.resolve()
    # A retired catalogue workflow may not be re-enabled to satisfy a UI test.
    with pytest.raises(ValueError, match='Bilinmeyen uygulama|eski iş akışında'):
        commands('izrota', destination, output=output)


def test_check_only_does_not_create_output_stage(tmp_path):
    with pytest.raises(ValueError, match='Bilinmeyen uygulama|eski iş akışında'):
        commands('izrota', tmp_path, package=False)
    # Read-only destination selection remains available independently.
    assert default_output('izrota', tmp_path).is_relative_to(tmp_path)


def test_ui_has_output_access_and_combo_popup_theme():
    src = read_ui_contract(Path(__file__).resolve().parents[1])
    assert 'Çıktı Klasörünü Aç' in src
    assert 'Konumu Değiştir' in src
    assert 'QComboBox QAbstractItemView' in src
    assert "'--folder', str(self._output_destination(app))" in src
