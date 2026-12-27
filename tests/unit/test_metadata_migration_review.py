import json
import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
from metadata_migration_review import assess
from common_release_layout import layout


def snapshots(tmp_path, app='rundows', version='0.9.32'):
    info = layout(app, version)
    for filename, data in [('latest.json', {'version':'0.9.31','url':'old'}),
                           ('versions.json', [{'version':'0.9.31'}]),
                           ('latest.candidate.json', {'app':app, 'version':version, 'tag':info.tag,
                              'repository': info.release_repository,
                              'metadata_directory':info.metadata_directory,
                              'status':'candidate', 'sha256':'a'*64})]:
        (tmp_path / filename).write_text(json.dumps(data), encoding='utf8')
    return tmp_path


def test_review_is_read_only_and_explicitly_not_authorized(tmp_path):
    root = snapshots(tmp_path)
    before = {p.name:p.read_bytes() for p in root.iterdir()}
    result = assess('rundows', '0.9.32', root)
    assert result['candidate_matches_layout']
    assert result['existing_shapes']['versions.json']['root_type'] == 'list'
    assert result['read_only'] and not result['activation_authorized']
    assert {p.name:p.read_bytes() for p in root.iterdir()} == before


def test_wrong_candidate_identity_fails_closed(tmp_path):
    root = snapshots(tmp_path)
    p = root / 'latest.candidate.json'
    candidate = json.loads(p.read_text())
    candidate['repository'] = 'other/repo'
    p.write_text(json.dumps(candidate))
    result = assess('rundows', '0.9.32', root)
    assert not result['candidate_matches_layout']
    assert not result['activation_authorized']


def test_missing_malformed_and_oversized_snapshots_are_rejected(tmp_path):
    root = snapshots(tmp_path)
    (root/'versions.json').unlink()
    with pytest.raises(ValueError): assess('rundows','0.9.32',root)
    (root/'versions.json').write_text('null')
    with pytest.raises(ValueError): assess('rundows','0.9.32',root)
    (root/'versions.json').write_bytes(b' '* (4*1024*1024+1))
    with pytest.raises(ValueError): assess('rundows','0.9.32',root)


def test_symlink_is_rejected(tmp_path):
    root = snapshots(tmp_path)
    (root/'latest.json').unlink()
    (root/'latest.json').symlink_to(root/'versions.json')
    with pytest.raises(ValueError): assess('rundows','0.9.32',root)


def test_downgrade_and_duplicate_versions_detected(tmp_path):
    root = snapshots(tmp_path, version='0.9.32')
    (root/'latest.json').write_text(json.dumps({'version':'0.9.33','url':'old'}))
    (root/'versions.json').write_text(json.dumps([{'version':'0.9.32'}]))
    report = assess('rundows', '0.9.32', root)
    assert any('ileri değil' in x for x in report['problems'])
    assert any('zaten mevcut' in x for x in report['problems'])
    assert not report['activation_authorized']


def test_legacy_url_contract_is_reported_not_silently_accepted(tmp_path):
    report = assess('rundows', '0.9.32', snapshots(tmp_path))
    assert any('url alanını' in x for x in report['problems'])
    assert report['candidate_matches_layout']


def test_unknown_existing_version_does_not_count_as_compatible(tmp_path):
    root = snapshots(tmp_path)
    (root/'latest.json').write_text(json.dumps({'version': {'unknown': True}}))
    report = assess('rundows', '0.9.32', root)
    assert any('karşılaştırılamıyor' in x for x in report['problems'])
