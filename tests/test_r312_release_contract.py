"""Release candidate must not gain a publishable route from a layout alone."""
import hashlib
import json

import release_from_result


def _setup(tmp_path, name):
    folder = tmp_path / 'job'
    folder.mkdir()
    setup = folder / name
    setup.write_bytes(b'not-executed-fixture')
    receipts = tmp_path / '.pilotage-receipts'
    receipts.mkdir()
    (receipts / 'job.json').write_text(json.dumps({
        'schema': 2, 'artifact': name,
        'sha256': hashlib.sha256(setup.read_bytes()).hexdigest(),
        'source_sha256': 'a' * 64, 'version': '1.0.17',
        'tests_passed': True,
        'delivery': {'url': 'https://github.com/example/source',
                     'format': 'setup', 'name': 'Example'},
    }), encoding='utf-8')
    return setup


def test_unsupported_registered_updater_never_offers_universal_release(tmp_path, monkeypatch):
    path = _setup(tmp_path, 'Teacher-1.0.17-Setup-x64.exe')
    from common_application_identity import ApplicationIdentity
    monkeypatch.setattr('common_application_identity.find_identity',
                        lambda *_: ApplicationIdentity('ogretmen-asistani', 'teacher-id', 'example/source', None))
    result = release_from_result.inspect_setup(path)
    assert result['tested'] is True  # Historic receipt, not executed test proof.
    assert 'güncelleyici sözleşmesi' in result['problem']
    assert result['destination'] is None
    assert result['universal_available'] is False


def test_supported_registered_updater_retains_existing_layout(tmp_path, monkeypatch):
    path = _setup(tmp_path, 'RunDows-1.0.17-Setup-x64.exe')
    from common_application_identity import ApplicationIdentity
    monkeypatch.setattr('common_application_identity.find_identity',
                        lambda *_: ApplicationIdentity('rundows', 'rundows', 'example/source', 'rundows'))
    from types import SimpleNamespace
    import common_release_layout
    monkeypatch.setattr(common_release_layout, 'layout',
                        lambda app, version: SimpleNamespace(release_repository='owner/releases', tag='RunDows-v' + version))
    result = release_from_result.inspect_setup(path)
    assert result['problem'] == ''
    assert result['destination'] is not None
    assert result['universal_available'] is True
