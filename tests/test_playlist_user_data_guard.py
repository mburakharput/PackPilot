import pytest
from playlist_user_data_guard import snapshot, compare, main


def test_snapshot_and_compare(tmp_path):
    d = tmp_path / 'data'; d.mkdir(); (d/'a.db').write_bytes(b'abc')
    before = snapshot(d)
    assert before['files']['a.db']['size'] == 3
    after = snapshot(d)
    assert compare(before, after)['unchanged'] == 1
    (d/'a.db').write_bytes(b'def')
    assert compare(before, snapshot(d))['modified'] == ['a.db']


def test_symlink_rejected(tmp_path):
    d = tmp_path/'d'; d.mkdir()
    (d/'shortcut').symlink_to(tmp_path/'elsewhere')
    with pytest.raises(ValueError): snapshot(d)


def test_output_never_overwritten(tmp_path):
    d = tmp_path/'d'; d.mkdir()
    o = tmp_path/'output.json'; o.write_text('original')
    with pytest.raises(SystemExit): main(['snapshot', '--data-dir', str(d), '--output', str(o)])
    assert o.read_text() == 'original'


def test_removed_file_is_reported(tmp_path):
    d = tmp_path/'d'; d.mkdir(); (d/'f').write_text('x')
    before = snapshot(d); (d/'f').unlink()
    assert compare(before, snapshot(d))['removed'] == ['f']
