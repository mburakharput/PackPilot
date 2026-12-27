from types import SimpleNamespace

import pytest

from release_notes import suggest_from_git


COMMIT = 'a' * 40


def test_suggested_notes_use_pinned_commit_subjects_and_are_editable(tmp_path):
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        if command[1] == 'rev-parse':
            return SimpleNamespace(returncode=0, stdout=COMMIT + '\n')
        return SimpleNamespace(returncode=0, stdout='Düzelt: açılış hatası\nYeni rapor görünümü\n')

    notes = suggest_from_git(tmp_path, COMMIT, runner=runner)
    assert '- Düzelt: açılış hatası' in notes
    assert '- Yeni rapor görünümü' in notes
    assert f'Kaynak commit: {COMMIT}' in notes
    assert calls[0][0:3] == ['git', 'rev-parse', '--verify']
    assert calls[1][0:3] == ['git', 'log', '--no-merges']


@pytest.mark.parametrize('stdout', ['', '   \n'])
def test_notes_reject_unverified_or_empty_commit_history(tmp_path, stdout):
    calls = 0

    def runner(command, **kwargs):
        nonlocal calls
        calls += 1
        if command[1] == 'rev-parse':
            return SimpleNamespace(returncode=0, stdout=COMMIT + '\n')
        return SimpleNamespace(returncode=0, stdout=stdout)

    if stdout:
        with pytest.raises(ValueError, match='önerisi bulunamadı'):
            suggest_from_git(tmp_path, COMMIT, runner=runner)
    else:
        with pytest.raises(ValueError, match='önerisi bulunamadı'):
            suggest_from_git(tmp_path, COMMIT, runner=runner)
    assert calls == 2


def test_notes_fail_if_requested_commit_does_not_resolve(tmp_path):
    runner = lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout='')
    with pytest.raises(ValueError, match='doğrulanamadı'):
        suggest_from_git(tmp_path, COMMIT, runner=runner)