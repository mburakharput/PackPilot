"""Stage 3: isolate preference IO without changing MainWindow's public API."""
import json
from pathlib import Path

import pytest

from config_persistence import read_preferences, save_preferences


def test_missing_and_malformed_configuration_are_safe(tmp_path):
    path = tmp_path / 'preferences.json'
    assert read_preferences(path) == {}
    path.write_text('{broken', encoding='utf-8')
    assert read_preferences(path) == {}


@pytest.mark.parametrize('payload', ['[]', 'null', '"not a map"', '123'])
def test_non_object_configuration_is_rejected(tmp_path, payload):
    path = tmp_path / 'preferences.json'
    path.write_text(payload, encoding='utf-8')
    assert read_preferences(path) == {}


def test_preferences_save_and_reload_unicode(tmp_path):
    path = tmp_path / 'folder' / 'preferences.json'
    values = {'theme': 'dark', 'publisher': 'Öğretmen Asistanı', 'usage_mode': 'automatic'}
    save_preferences(path, values)
    assert read_preferences(path) == values
    assert json.loads(path.read_text(encoding='utf-8')) == values


def test_atomic_write_failure_preserves_previous_preferences(tmp_path, monkeypatch):
    path = tmp_path / 'preferences.json'
    save_preferences(path, {'theme': 'light'})
    import recovery_storage
    def fail_replace(src, dst):
        raise OSError('simulated replace failure')
    monkeypatch.setattr(recovery_storage.os, 'replace', fail_replace)
    with pytest.raises(OSError, match='simulated'):
        save_preferences(path, {'theme': 'dark'})
    assert read_preferences(path) == {'theme': 'light'}
    assert not list(tmp_path.glob('.record-*'))


def test_mainwindow_entrypoints_remain_present_without_loading_qt():
    import ast
    source = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    main_window = next(item for item in tree.body if isinstance(item, ast.ClassDef) and item.name == 'MainWindow')
    methods = {item.name: item for item in main_window.body if isinstance(item, ast.FunctionDef)}
    assert '_load_config' in methods and '_save_config' in methods
    load_source = ast.get_source_segment(source, methods['_load_config'])
    save_source = ast.get_source_segment(source, methods['_save_config'])
    assert 'read_preferences(CONFIG_PATH)' in load_source
    assert 'save_preferences(CONFIG_PATH, self.config)' in save_source
    assert "self.log.appendPlainText(f'Ayar kaydedilemedi: {exc}')" in save_source
