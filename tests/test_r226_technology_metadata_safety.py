"""Regression: bounded metadata readers and truthful technology labels."""
import json
import pytest
from project_technology_label import local_label, electron_packager
from source_intelligence_catalog import catalogue


@pytest.mark.parametrize("raw", ['{broken json', '[]', 'null', '"value"', '{"build":null}', '{"build":{"win":{"target":47}}}'])
def test_bad_or_odd_package_json_never_crashes_local_technology_label(tmp_path, raw):
    (tmp_path / 'package.json').write_text(raw, encoding='utf-8')
    assert isinstance(local_label(tmp_path, 'node'), str)
    assert isinstance(electron_packager(tmp_path), str)


def test_oversized_package_json_is_not_read_for_labels(tmp_path):
    (tmp_path / 'package.json').write_text('{"name":"x", "padding":"' + 'A'*140000 + '"}')
    assert local_label(tmp_path, 'node') == 'Node.js'


def test_node_manifest_reports_only_bounded_paths_and_engine_constraints():
    data = {'name':'Example', 'main':'https://token@private/main.js',
            'engines':{'node':'>=20','SECRET\nVALUE':'token@private', 'npm':'^10'},
            'exports':{'.':'./index.mjs'},
            'bin':{'cli':'../escape.js'},
            'files':['dist/*', '../outside'], 'private': True}
    report = catalogue({'package.json':data}, {'package.json':data}.__getitem__)
    fields = report['groups']['architecture']
    assert not any(x['field']=='entry' and 'private' in str(x['value']) for x in fields)
    assert any(x['field']=='export_entry' and x['value']=='./index.mjs' for x in fields)
    assert 'SECRET' not in str(report) and 'token@private' not in str(report)
    assert any(x['field']=='runtime_engine' and x['value']=='node@>=20' for x in report['groups']['dependencies'])


def test_python_label_precedes_installer_helper(tmp_path):
    (tmp_path/'requirements.txt').write_text('PySide6==6.9\n')
    (tmp_path/'setup.iss').write_text('[Setup]\nAppName=Example\n')
    assert local_label(tmp_path, 'python') == 'Python + PySide6'
