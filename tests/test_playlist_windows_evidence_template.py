import json
from playlist_windows_evidence_template import template, main
from playlist_windows_evidence_gate import TESTS, main as review_main


def test_template_marks_every_test_not_run():
    data = template()
    assert set(data['tests']) == set(TESTS)
    assert all(t['status'] == 'not_run' for t in data['tests'].values())
    assert data['authenticode_status'] == 'NotChecked'


def test_template_is_created_without_overwriting(tmp_path):
    output = tmp_path / 'evidence.json'
    assert main(['--output', str(output)]) == 0
    assert json.loads(output.read_text())['installer_sha256'] == ''
    import pytest
    with pytest.raises(SystemExit):
        main(['--output', str(output)])


def test_invalid_evidence_returns_nonzero_status(tmp_path, capsys):
    output = tmp_path / 'release'
    output.mkdir()
    evidence = tmp_path / 'evidence.json'
    evidence.write_text(json.dumps(template()))
    assert review_main(['--output', str(output), '--evidence', str(evidence)]) == 1
    assert 'release_authorized' in capsys.readouterr().out


def test_oversize_evidence_is_rejected(tmp_path):
    from playlist_windows_evidence_gate import review
    evidence = tmp_path / 'large.json'
    evidence.write_bytes(b' ' * (1024 * 1024 + 1))
    result = review(tmp_path, evidence)
    assert any('büyük' in x for x in result['issues'])
