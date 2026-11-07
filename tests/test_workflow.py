from pathlib import Path
from types import SimpleNamespace
import subprocess
import pytest
from workflow import commands, execute


def test_verified_has_four_stages(tmp_path):
    stages = commands('izrota', tmp_path)
    assert len(stages) == 4
    assert '--package' in stages[-1][1]
    assert not any('publish' in ' '.join(command).lower() for _, command in stages)


def test_unverified_requires_check_only(tmp_path):
    with pytest.raises(ValueError):
        commands('video-rip-studio', tmp_path)
    assert len(commands('video-rip-studio', tmp_path, package=False)) == 2


def test_failure_stops_later_steps(tmp_path):
    called = []
    def runner(cmd, **kwargs):
        called.append(cmd)
        return SimpleNamespace(returncode=7, stdout='', stderr='error')
    assert execute('izrota', tmp_path, runner=runner, emit=lambda x: None) == 7
    assert len(called) == 1


def test_success_executes_all(tmp_path):
    import json
    import zipfile
    (tmp_path / 'manifest.json').write_text(json.dumps({'version': '1.0.0'}))
    output = tmp_path / 'output'
    output.mkdir()
    called = []
    def runner(cmd, **kwargs):
        called.append(cmd)
        if '--package' in cmd:
            with zipfile.ZipFile(output / 'Izrota-1.0.0-Chrome-Edge-TEST.zip', 'w') as archive:
                archive.writestr('manifest.json', json.dumps({'manifest_version': 3, 'version': '1.0.0'}))
        return SimpleNamespace(returncode=0, stdout='ok', stderr='')
    assert execute('izrota', tmp_path, runner=runner, emit=lambda x: None, output=output,
                   source_verifier=lambda app, source: {'commit_sha': 'a' * 40}) == 0
    assert len(called) == 4


def test_source_receipt_is_verified_before_following_stage(tmp_path):
    called = []
    events = []

    def runner(command, **kwargs):
        called.append(command)
        events.append('stage')
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    def verify(app, source):
        assert app == 'izrota'
        assert 1 <= len(called) <= 2
        events.append('verify')
        return {'commit_sha': 'b' * 40}

    assert execute('izrota', tmp_path, package=False, runner=runner, emit=lambda _: None,
                   source_verifier=verify) == 0
    assert events == ['stage', 'verify', 'stage']


def test_invalid_source_receipt_stops_before_validation_or_build(tmp_path):
    called = []

    def runner(command, **kwargs):
        called.append(command)
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    def verify(app, source):
        raise ValueError('Kaynak commit uyuşmuyor')

    messages = []
    assert execute('izrota', tmp_path, runner=runner, emit=messages.append,
                   source_verifier=verify) == 1
    assert len(called) == 1
    assert any('sonraki aşama başlatılmadı' in message for message in messages)


def test_version_on_check_and_package(tmp_path):
    stages = commands('izrota', tmp_path, '2.3.6')
    assert all('--expected-version' in c for _, c in stages[1:])


def test_local_entrypoint_is_copied_verified_and_handed_to_next_stage(tmp_path):
    source = tmp_path / 'original'
    source.mkdir()
    entry = source / 'manifest.json'
    entry.write_text('{"manifest_version":3,"name":"Izrota","version":"1.0.0"}', encoding='utf-8')
    (source / 'popup.html').write_text('<html>ok</html>', encoding='utf-8')
    destination = tmp_path / 'managed' / 'izrota'
    destination.parent.mkdir()
    calls = []
    messages = []

    def runner(command, **kwargs):
        calls.append(command)
        if command[1].endswith('local_source_prepare.py'):
            return subprocess.run(command, **kwargs)
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    result = execute('izrota', destination, package=False, runner=runner, emit=messages.append,
                     local_source=source, local_entrypoint=entry)
    assert result == 0
    assert calls[0][1].endswith('local_source_prepare.py')
    assert '--entrypoint' in calls[0] and str(entry) in calls[0]
    assert str(destination) in calls[1]
    assert str(source) not in calls[1]
    assert (destination.with_name(destination.name + '.local-source.json')).is_file()
    assert any(line.startswith('LOCAL_SOURCE_VERIFIED=') for line in messages)
    assert entry.read_text(encoding='utf-8').startswith('{')


def test_local_workflow_commands_keep_builds_on_managed_copy(tmp_path):
    source = tmp_path / 'original'
    entry = source / 'main.py'
    stages = commands('rundows', tmp_path / 'managed', package=False,
                      local_source=source, local_entrypoint=entry)
    assert '--app' in stages[0][1]
    assert 'rundows' in stages[0][1]
    assert '--entrypoint' in stages[0][1]
    assert str(entry) in stages[0][1]
    assert str(tmp_path / 'managed') in stages[1][1]


def test_tampered_local_copy_blocks_the_next_workflow_stage(tmp_path):
    source = tmp_path / 'original'
    source.mkdir()
    entry = source / 'manifest.json'
    entry.write_text('{"manifest_version":3,"name":"Izrota","version":"1.0.0"}', encoding='utf-8')
    (source / 'popup.html').write_text('<html>ok</html>', encoding='utf-8')
    destination = tmp_path / 'managed'
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        result = subprocess.run(command, **kwargs)
        if command[1].endswith('local_source_prepare.py'):
            (destination / 'popup.html').write_text('<html>changed</html>', encoding='utf-8')
        return result

    assert execute('izrota', destination, package=False, runner=runner, emit=lambda _: None,
                   local_source=source, local_entrypoint=entry) == 1
    assert len(calls) == 1
