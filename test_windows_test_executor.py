import json
from types import SimpleNamespace
import pytest
from build_receipt import sha256
from windows_test_executor import execute, validate_plan


def fixture(tmp_path):
    artifact = tmp_path/'RunDows-1.0.0-Setup-x64.exe'
    blob = bytearray(128)
    blob[:2] = b'MZ'
    blob[0x3c:0x40] = (64).to_bytes(4, 'little')
    blob[64:68] = b'PE\x00\x00'
    artifact.write_bytes(blob)
    # Registered applications use schema=2; legacy schema=1 is PackPilot-only.
    receipt = {
        'schema': 2, 'artifact': artifact.name, 'version': '1.0.0',
        'sha256': sha256(artifact), 'app': 'rundows', 'kind': 'windows',
        'delivery': {
            'app_id': 'rundows', 'name': 'RunDows', 'version': '1.0.0',
            'format': 'setup', 'architecture': 'x64',
        },
    }
    executable = tmp_path/'test.exe'
    executable.write_bytes(b'demo')
    return artifact, receipt, [{'check': 'install', 'command': [str(executable)]}]


def test_requires_consent(tmp_path):
    a,r,s = fixture(tmp_path)
    with pytest.raises(PermissionError):
        execute(a,r,s,tmp_path/'log.json',platform='win32')
    assert not (tmp_path/'log.json').exists()


def test_rejects_non_windows(tmp_path):
    a,r,s = fixture(tmp_path)
    with pytest.raises(OSError):
        execute(a,r,s,tmp_path/'log.json',confirmed=True,platform='linux')


def test_rejects_invalid_command(tmp_path):
    a,r,s = fixture(tmp_path)
    s[0]['command'] = ['cmd.exe', '/c', 'echo ok']
    with pytest.raises(ValueError):
        validate_plan(a,r,s)


def test_records_execution_without_claiming_test_pass(tmp_path):
    a,r,s = fixture(tmp_path)
    commands = []
    def fake(cmd, **kwargs):
        commands.append(kwargs)
        return SimpleNamespace(returncode=0,stdout='ok',stderr='')
    result = execute(a,r,s,tmp_path/'log.json',confirmed=True,platform='win32',runner=fake)
    assert result['checks']['install']['status'] == 'command_succeeded'
    assert not result['publish_allowed'] and not result['independently_verified']
    assert json.loads((tmp_path/'log.json').read_text()) == result
    assert commands[0]['shell'] is False


def test_stops_on_first_failure(tmp_path):
    a,r,s = fixture(tmp_path)
    s.append({'check':'upgrade','command':s[0]['command']})
    result = execute(a,r,s,tmp_path/'log.json',confirmed=True,platform='win32',runner=lambda *a,**k: SimpleNamespace(returncode=2,stdout='',stderr='no'))
    assert list(result['checks']) == ['install']
    assert result['checks']['install']['status'] == 'command_failed'


def test_does_not_overwrite_logs(tmp_path):
    a,r,s = fixture(tmp_path)
    log = tmp_path/'log.json'
    log.write_text('old')
    with pytest.raises(FileExistsError):
        execute(a,r,s,log,confirmed=True,platform='win32')
    assert log.read_text() == 'old'


def test_snapshot_error_is_recorded_and_stops_before_running_command(tmp_path, monkeypatch):
    a, r, steps = fixture(tmp_path)
    steps[0]['assertions'] = [{'kind': 'exists', 'path': str(tmp_path/'expected.exe')}]
    import windows_test_executor
    def broken_snapshot(_):
        raise OSError('cannot inspect')
    monkeypatch.setattr(windows_test_executor, 'snapshot', broken_snapshot)
    called = []
    log = tmp_path/'log.json'
    result = execute(a, r, steps, log, confirmed=True, platform='win32',
                     runner=lambda *args, **kwargs: called.append(True))
    assert called == []
    assert result['checks']['install']['status'] == 'command_failed'
    assert 'cannot inspect' in result['checks']['install']['error']
    assert json.loads(log.read_text(encoding='utf-8')) == result
    assert result['publish_allowed'] is False


def test_install_can_produce_verified_executable_for_launch(tmp_path):
    from hashlib import sha256

    artifact, receipt, steps = fixture(tmp_path)
    installed = tmp_path / 'installed.exe'
    payload = b'installed executable'
    steps[0]['assertions'] = [{'kind': 'sha256', 'path': str(installed),
                               'value': sha256(payload).hexdigest()}]
    steps.append({'check': 'launch', 'command': [str(installed)]})
    commands = []

    def fake(command, **kwargs):
        commands.append(command)
        if len(commands) == 1:
            installed.write_bytes(payload)
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    result = execute(artifact, receipt, steps, tmp_path / 'log.json', confirmed=True,
                     platform='win32', runner=fake)
    assert commands[-1] == [str(installed)]
    assert result['checks']['install']['status'] == 'observations_passed'
    assert result['checks']['launch']['status'] == 'command_succeeded'


def test_verified_install_output_changed_before_launch_is_rejected(tmp_path):
    from hashlib import sha256

    artifact, receipt, steps = fixture(tmp_path)
    installed = tmp_path / 'installed.exe'
    probe = tmp_path / 'probe.exe'
    probe.write_bytes(b'probe executable')
    payload = b'installed executable'
    steps[0]['assertions'] = [{'kind': 'sha256', 'path': str(installed),
                               'value': sha256(payload).hexdigest()}]
    steps.extend([
        {'check': 'program_files', 'command': [str(probe)]},
        {'check': 'launch', 'command': [str(installed)]},
    ])
    commands = []

    def fake(command, **kwargs):
        commands.append(command)
        installed.write_bytes(payload if len(commands) == 1 else b'changed executable')
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    result = execute(artifact, receipt, steps, tmp_path / 'log.json', confirmed=True,
                     platform='win32', runner=fake)
    assert len(commands) == 2
    assert result['checks']['launch']['status'] == 'command_failed'
    assert 'SHA-256' in result['checks']['launch']['error']
