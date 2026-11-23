"""Uniform test contract name / selected registered identity checks."""
import json
from pathlib import Path
import pytest
from test_recipes import describe


def _project(root, name='Desk App', app_id='app-123'):
    root.mkdir()
    (root / 'tests').mkdir()
    (root / 'tests' / 'test_ok.py').write_text('def test_ok(): assert True\n')
    (root / 'packpilot-package.json').write_text(json.dumps({'name': name, 'app_id': app_id}))
    spec = {'schema': 1, 'commands': [['python', '-m', 'pytest', 'tests']],
            'inputs': ['tests/test_ok.py']}
    (root / 'packpilot-tests.json').write_text(json.dumps(spec))
    return spec


def test_optional_app_with_real_selected_identity(tmp_path):
    root = tmp_path / 'one'
    _project(root)
    assert describe(root, 'app-123', '1')['mode'] == 'project-declared-tests'
    assert describe(root, 'generic-project', '1')['mode'] == 'project-declared-tests'


def test_visible_name_is_accepted_with_different_app_id(tmp_path):
    root = tmp_path / 'two'
    spec = _project(root, name='My Application', app_id='gh-owner-id')
    spec['app'] = 'My Application'
    (root / 'packpilot-tests.json').write_text(json.dumps(spec))
    assert describe(root, 'gh-owner-id', '1')['mode'] == 'project-declared-tests'


def test_misleading_visible_name_rejected(tmp_path):
    root = tmp_path / 'three'
    spec = _project(root)
    spec['app'] = 'Other App'
    (root / 'packpilot-tests.json').write_text(json.dumps(spec))
    with pytest.raises(ValueError, match='uyuşmuyor'):
        describe(root, 'app-123', '1')


def test_wrong_selected_identity_rejected_even_without_app(tmp_path):
    root = tmp_path / 'four'
    _project(root)
    with pytest.raises(ValueError, match='kimliğiyle'):
        describe(root, 'wrong-app', '1')


def test_extra_contract_fields_fail_closed(tmp_path):
    root = tmp_path / 'five'
    spec = _project(root)
    spec['app_id'] = 'fake'
    (root / 'packpilot-tests.json').write_text(json.dumps(spec))
    with pytest.raises(ValueError, match='şeması'):
        describe(root, 'app-123', '1')


def test_recipe_changes_when_name_or_contract_changes(tmp_path):
    root = tmp_path / 'six'
    spec = _project(root)
    first = describe(root, 'app-123', '1')['fingerprints']
    spec['app'] = 'Desk App'
    (root / 'packpilot-tests.json').write_text(json.dumps(spec))
    second = describe(root, 'app-123', '1')['fingerprints']
    assert first != second
