from types import SimpleNamespace
import pytest
from playlist_review_checkout import checkout
from workflow import commands


def test_review_inserts_stage_before_validation(tmp_path):
    stages = commands('playlist-studio', tmp_path, '4.3.4', playlist_review=True)
    assert len(stages) == 5
    assert 'playlist_review_checkout.py' in ' '.join(stages[1][1])
    assert '--expected-version' in stages[2][1]
    assert 'profile_test_cli.py' in ' '.join(stages[3][1])
    assert 'playlist_standard_build.py' in ' '.join(stages[4][1])


def test_review_refused_for_other_apps(tmp_path):
    with pytest.raises(ValueError):
        commands('rundows', tmp_path, playlist_review=True)
    with pytest.raises(ValueError):
        commands('playlist-studio', tmp_path, package=False, playlist_review=True)


def test_checkout_pins_remote_sha(tmp_path):
    (tmp_path / '.git').mkdir()
    calls = []
    sha = '1' * 40
    def runner(cmd, **kwargs):
        calls.append(cmd)
        if cmd[1:4] == ['remote', 'get-url', 'origin']:
            return SimpleNamespace(stdout='https://github.com/mburakharput/Playlist-Studio.git\n')
        if cmd[1:3] == ['status', '--porcelain']:
            return SimpleNamespace(stdout='')
        if cmd[1:3] == ['rev-parse', '--verify'] or cmd[1:3] == ['rev-parse', 'HEAD']:
            return SimpleNamespace(stdout=sha+'\n')
        return SimpleNamespace(stdout='')
    assert checkout(tmp_path, runner=runner) == sha
    assert any(c[1:3] == ['checkout', '--detach'] and c[-1] == sha for c in calls)


def test_foreign_origin_stops_before_fetch(tmp_path):
    (tmp_path / '.git').mkdir()
    calls = []
    def runner(cmd, **kwargs):
        calls.append(cmd)
        return SimpleNamespace(stdout='https://github.com/attacker/Playlist-Studio')
    with pytest.raises(ValueError, match='GitHub'):
        checkout(tmp_path, runner=runner)
    assert len(calls) == 1


def test_dirty_checkout_stops_before_fetch(tmp_path):
    (tmp_path / '.git').mkdir()
    def runner(cmd, **kwargs):
        if cmd[1] == 'remote':
            return SimpleNamespace(stdout='git@github.com:mburakharput/Playlist-Studio.git')
        return SimpleNamespace(stdout=' M packaging/setup.iss')
    with pytest.raises(ValueError, match='temiz'):
        checkout(tmp_path, runner=runner)


def test_ui_review_mode_is_opt_in():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf8')
    assert "self.playlist_review.setChecked(False)" in source
    assert "command.append('--playlist-review')" in source
