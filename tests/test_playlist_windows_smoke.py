import pytest
from playlist_windows_smoke import snapshot, compare, main


def test_snapshot_does_not_copy_contents(tmp_path):
    data = tmp_path/'data'; data.mkdir()
    (data/'token.txt').write_text('PRIVATE_SECRET')
    result = snapshot(data)
    assert result['file_count'] == 1
    assert 'PRIVATE_SECRET' not in str(result)
    assert not result['release_authorized']


def test_compare_flags_changes_without_automatic_approval(tmp_path):
    data = tmp_path/'data'; data.mkdir()
    (data/'settings.ini').write_text('before')
    before = snapshot(data)
    (data/'settings.ini').write_text('after')
    (data/'extra.txt').write_text('extra')
    after = snapshot(data)
    result = compare(before, after)
    assert result['modified'] == ['settings.ini']
    assert result['added'] == ['extra.txt']
    assert not result['automatic_pass']


def test_symlink_refused(tmp_path):
    folder = tmp_path/'folder'; folder.mkdir()
    target = tmp_path/'secret'; target.write_text('secret')
    link = folder/'link'
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip('Symlink unavailable')
    with pytest.raises(ValueError):
        snapshot(folder)


def test_does_not_overwrite_evidence(tmp_path):
    data = tmp_path/'data'; data.mkdir()
    out = tmp_path/'evidence.json'; out.write_text('important')
    with pytest.raises(ValueError):
        main(['snapshot', '--data-dir', str(data), '--output', str(out)])
    assert out.read_text() == 'important'


def test_invalid_evidence_blocked():
    with pytest.raises(ValueError):
        compare({'files': {}}, {'files': {}})
