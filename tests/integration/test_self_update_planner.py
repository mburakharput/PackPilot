from pathlib import Path

import pytest

from self_update_planner import plan_self_update


def _put(root, name, content):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content)


def test_resource_only_delta_candidate_remains_non_authorizing(tmp_path):
    old, new = tmp_path / 'old', tmp_path / 'new'
    _put(old, 'resources/theme.json', b'one')
    _put(new, 'resources/theme.json', b'two')
    plan = plan_self_update(old, new)
    assert plan['strategy'] == 'resource-delta-candidate'
    assert plan['changed_count'] == 1
    assert plan['install_authorized'] is False
    assert plan['publish_authorized'] is False


@pytest.mark.parametrize('name', ['PackPilot.exe', 'bin/main.dll', 'package/app.py', 'resources/boot.exe'])
def test_executable_or_code_change_requires_full_setup(tmp_path, name):
    old, new = tmp_path / 'old', tmp_path / 'new'
    _put(old, name, b'old')
    _put(new, name, b'new')
    assert plan_self_update(old, new)['strategy'] == 'full-setup-required'


def test_added_or_deleted_files_fail_closed(tmp_path):
    old, new = tmp_path / 'old', tmp_path / 'new'
    _put(old, 'resources/existing.json', b'v')
    _put(new, 'resources/added.json', b'v')
    assert plan_self_update(old, new)['strategy'] == 'full-setup-required'


def test_same_content_no_change(tmp_path):
    old, new = tmp_path / 'old', tmp_path / 'new'
    _put(old, 'PackPilot.exe', b'same')
    _put(new, 'PackPilot.exe', b'same')
    assert plan_self_update(old, new)['strategy'] == 'no-change'


def test_reject_symlink_snapshot(tmp_path):
    old, new = tmp_path / 'old', tmp_path / 'new'
    _put(old, 'resources/x.json', b'old')
    _put(new, 'resources/x.json', b'new')
    (new / 'resources' / 'link.json').symlink_to(new / 'resources' / 'x.json')
    with pytest.raises(ValueError):
        plan_self_update(old, new)


def test_reject_casefold_collision(tmp_path, monkeypatch):
    import os
    import self_update_planner as planner
    old, new = tmp_path / 'old', tmp_path / 'new'
    _put(old, 'resources/X.json', b'old')
    _put(new, 'resources/X.json', b'new')
    if (new / 'resources' / 'x.json').exists():
        # Windows filesystems cannot create two case-only-distinct files.
        # Simulate an untrusted inventory containing both names instead.
        original_walk = os.walk
        def duplicate_inventory(path, *args, **kwargs):
            for current, dirs, files in original_walk(path, *args, **kwargs):
                if str(current).casefold() == str(new / 'resources').casefold():
                    files = list(files) + ['x.json']
                yield current, dirs, files
        monkeypatch.setattr(planner.os, 'walk', duplicate_inventory)
    else:
        _put(new, 'resources/x.json', b'two')
    with pytest.raises(ValueError, match='çakışması'):
        plan_self_update(old, new)


def test_reject_nested_sources(tmp_path):
    old = tmp_path / 'old'
    _put(old, 'resources/x.json', b'a')
    with pytest.raises(ValueError):
        plan_self_update(old, old / 'nested')


def test_cli_outputs_readonly_plan(tmp_path, capsys):
    from tools.plan_self_update import main
    old, new = tmp_path / 'old', tmp_path / 'new'
    _put(old, 'PackPilot.exe', b'1')
    _put(new, 'PackPilot.exe', b'2')
    assert main(['--installed', str(old), '--target', str(new)]) == 0
    assert 'full-setup-required' in capsys.readouterr().out
