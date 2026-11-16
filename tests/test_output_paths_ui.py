from ui_contract_sources import read_ui_contract
from pathlib import Path
import pytest
from output_paths import default_output, output_location
from workflow import commands


def test_desktop_default_is_not_source_checkout(tmp_path):
    actual = default_output('izrota', tmp_path / 'Desktop')
    assert actual == tmp_path / 'Desktop' / 'Package-Pilotage-Ciktilar' / 'izrota'


def test_output_override(tmp_path):
    custom = tmp_path / 'Dışa aktar'
    assert output_location('izrota', str(custom)) == custom.resolve()


def test_invalid_app_identifier_is_rejected():
    with pytest.raises(ValueError):
        default_output('../bad')


def test_build_uses_persistent_output(tmp_path):
    destination = tmp_path / 'appdata' / 'workspace' / 'izrota'
    output = tmp_path / 'Desktop' / 'Paketleme Merkezi' / 'izrota'
    steps = commands('izrota', destination, output=output)
    assert steps[-1][1][-2:] == ['--output', str(output)]
    assert str(output) not in steps[0][1]


def test_check_only_does_not_create_output_stage(tmp_path):
    stages = commands('izrota', tmp_path, package=False)
    assert len(stages) == 2
    assert not any('--output' in cmd for _, cmd in stages)


def test_ui_has_output_access_and_combo_popup_theme():
    src = read_ui_contract(Path(__file__).resolve().parents[1])
    assert 'Çıktı Klasörünü Aç' in src
    assert 'Konumu Değiştir' in src
    assert 'QComboBox QAbstractItemView' in src
    assert "'--output', str(self._output_destination(app))" in src
