"""Stage 1: identity evidence, ambiguity and safety tests."""
import json

import pytest

from source_intelligence import inspect_identity
from source_manifest_readers import decode_manifest


def inspect(files):
    return inspect_identity(files, lambda path: decode_manifest(path, files[path].encode('utf8')))


def test_electron_name_and_conflict_are_explainable():
    result = inspect({'package.json': json.dumps({
        'name': 'technical-package', 'version': '1.2.3',
        'build': {'productName': 'Güzel Uygulama'},
    }, ensure_ascii=False)})
    assert result['identity']['name'] == 'Güzel Uygulama'
    assert result['provenance']['name']['rule'] == 'productName'
    assert result['conflicts']['name'] == ['Güzel Uygulama', 'technical-package']
    assert result['execution_authorized'] is False


def test_inno_provenance_without_executing_build():
    files = {
        'requirements.txt': 'PySide6',
        'installer/App.iss': '[Setup]\nAppName=Video Rip Studio\nAppVersion=0.3.1\nAppPublisher=mburakharput\n',
    }
    result = inspect(files)
    assert result['identity']['name'] == 'Video Rip Studio'
    assert result['provenance']['name']['source'] == 'installer/App.iss'
    assert result['identity']['publisher'] == 'mburakharput'


def test_conflicting_installers_are_not_chosen_arbitrarily():
    result = inspect({
        'a.iss': '[Setup]\nAppName=First\n',
        'b.iss': '[Setup]\nAppName=Second\n',
    })
    assert 'name' not in result['identity']


def test_missing_identity_is_reported_not_invented():
    result = inspect({'requirements.txt': 'PySide6'})
    assert 'name' in result['unknown']
    assert result['identity'] == {}


def test_unsafe_paths_are_ignored():
    result = inspect({'../package.json': '{"name":"unsafe"}', 'requirements.txt': 'PySide6'})
    assert 'name' not in result['identity']


def test_tree_limit_is_enforced():
    with pytest.raises(ValueError, match='sınırı'):
        inspect_identity([str(i) for i in range(20001)], lambda _: {})


def test_local_and_zip_share_same_identity_evidence(tmp_path):
    from zipfile import ZipFile
    from source_intelligence import inspect_local_identity, inspect_zip_identity
    root = tmp_path / 'app'
    root.mkdir()
    (root / 'package.json').write_text(json.dumps({
        'name': 'technical-name', 'build': {'productName': 'Uygulama Adı'},
        'version': '2.0.0',
    }), encoding='utf8')
    source_zip = tmp_path / 'app.zip'
    with ZipFile(source_zip, 'w') as archive:
        archive.write(root / 'package.json', 'package.json')
    local = inspect_local_identity(root)
    zipped = inspect_zip_identity(source_zip)
    assert local['identity'] == zipped['identity']
    assert local['provenance'] == zipped['provenance']
