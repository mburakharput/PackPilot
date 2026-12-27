"""Static manifest evidence cannot authorize a build or installation."""
import json
from source_intelligence_catalog import catalogue


def _rows(result, group):
    return result['groups'].get(group, [])


def test_extension_manifest_reads_identity_permissions_and_safe_icons():
    data = {'manifest_version': 3, 'name': 'Sample', 'version': '1.2.3',
            'icons': {'16': 'icons/app16.png', '128': 'icons/app128.png',
                      '32': '../escape.png', '48': 'https://example.com/a.png'},
            'action': {'default_icon': 'icons/action.png'},
            'permissions': ['storage', 'tabs']}
    result = catalogue({'extension/manifest.json'}, lambda _: json.dumps(data))
    assert any(x['field'] == 'extension_name' and x['value'] == 'Sample' for x in _rows(result, 'architecture'))
    assert any(x['field'] == 'extension_version' and x['value'] == '1.2.3' for x in _rows(result, 'architecture'))
    icons = {x['value'] for x in _rows(result, 'visuals') if x['rule'].startswith('extension.manifest.')}
    assert icons == {'icons/app16.png', 'icons/app128.png', 'icons/action.png'}
    assert {x['value'] for x in _rows(result, 'security') if x['field'] == 'declared_permission'} == {'storage', 'tabs'}
    assert result['execution_authorized'] is False


def test_generic_root_manifest_does_not_claim_browser_extension():
    result = catalogue({'manifest.json'}, lambda _: json.dumps({'manifest_version':3, 'name':'Not an Extension'}))
    assert not any(x['rule'] == 'extension.manifest.name' for x in _rows(result, 'architecture'))


def test_invalid_extension_manifest_falls_back_to_filename_evidence():
    result = catalogue({'extension/manifest.json'}, lambda _: '{')
    assert result['execution_authorized'] is False
    assert not any(x['field'] == 'extension_name' for x in _rows(result, 'architecture'))


def test_extension_manifest_requires_known_version():
    result = catalogue({'extension/manifest.json'}, lambda _: json.dumps({'manifest_version': 999, 'name':'Fake'}))
    assert not any(x['field'] == 'extension_name' for x in _rows(result, 'architecture'))
