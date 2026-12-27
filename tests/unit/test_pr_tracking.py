from pathlib import Path
import pytest
from pr_tracking import parse_pr_url, save_pr, recent_pr


def test_pr_url_only_expected_repo():
    assert parse_pr_url('https://github.com/mburakharput/Mizansen/pull/5', 'mburakharput/Mizansen') == 5
    with pytest.raises(ValueError):
        parse_pr_url('https://github.com/other/Mizansen/pull/5', 'mburakharput/Mizansen')
    with pytest.raises(ValueError):
        parse_pr_url('https://evil.test/mburakharput/Mizansen/pull/5', 'mburakharput/Mizansen')


def test_tracking_is_per_app_and_repo(tmp_path):
    state = tmp_path / 'recent-prs.json'
    save_pr('mizansen', 'mburakharput/Mizansen', 'https://github.com/mburakharput/Mizansen/pull/17', destination=state)
    assert recent_pr('mizansen', 'mburakharput/Mizansen', destination=state) == 17
    assert recent_pr('mizansen', 'somebody/Mizansen', destination=state) is None
    assert recent_pr('other-app', 'mburakharput/Mizansen', destination=state) is None


def test_corrupted_tracking_is_ignored(tmp_path):
    state = tmp_path / 'broken.json'
    state.write_text('{invalid', encoding='utf-8')
    assert recent_pr('mizansen', 'mburakharput/Mizansen', destination=state) is None
