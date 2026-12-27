"""Regression: Inno must not parse an application name as a braced constant."""
from common_setup_template import generate_setup

def test_app_id_is_literal_and_not_unknown_constant():
    script = generate_setup('Package Pilotage', '1.1.8', 'Package Pilotage.exe')
    app_id = next(line for line in script.splitlines() if line.startswith('AppId='))
    assert app_id == 'AppId=Package Pilotage'
    assert '{Package Pilotage}' not in script
    assert 'AppName={#AppName}' in script
