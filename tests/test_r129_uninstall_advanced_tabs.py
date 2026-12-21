"""r129: removing/rearranging package configuration tabs must not alter contracts."""
from pathlib import Path
import ast

ROOT=Path(__file__).resolve().parents[1]
SOURCE=(ROOT/'src/ui/package_customization_panel.py').read_text(encoding='utf-8')
RULES=(ROOT/'src/packaging/package_customization_rules.py').read_text(encoding='utf-8')


def test_tabs_are_separate_and_correctly_ordered():
    ast.parse(SOURCE)
    assert "removal=tab('Kaldırma')" in SOURCE
    assert "advanced=tab('Gelişmiş')" in SOURCE
    assert "tab('Kaldırma ve ileri')" not in SOURCE
    assert SOURCE.index("removal=tab('Kaldırma')") < SOURCE.index("advanced=tab('Gelişmiş')")


def test_options_are_in_correct_tabs_with_same_setting_keys():
    removal=SOURCE.split("removal=tab('Kaldırma')",1)[1].split("advanced=tab('Gelişmiş')",1)[0]
    advanced=SOURCE.split("advanced=tab('Gelişmiş')",1)[1].split("status=QLabel",1)[0]
    assert "fields['uninstall_data']=uninstall" in removal
    assert "fields['compression']=compression" in advanced
    assert 'Kullanıcı verilerini' in removal
    assert "'compression'" not in removal
    assert "'uninstall_data'" not in advanced


def test_existing_saving_validation_and_fail_closed_uninstall_preserved():
    assert 'values=read_values()' in SOURCE
    assert 'save(host, saved_values)' in SOURCE
    assert 'validate_settings(values, adapter=adapter)' in SOURCE
    assert "'uninstall_data': 'recipe'" in RULES
    assert "'uninstall_data'" not in RULES.split('INNO_SUPPORTED = ',1)[1].split('def validate_settings',1)[0]
    from package_customization_rules import validate_settings
    assert validate_settings({'uninstall_data': 'remove'}, adapter='inno')
    assert not validate_settings({'uninstall_data': 'remove'}, adapter='inno-payload')
