"""Source previews stay isolated across archives; serialized inspection cannot deadlock on Qt-style reentry."""
import io
import json
import tarfile
import threading
from zipfile import ZipFile

import pytest

from source_inspection_worker import start_source_inspection
from expert_project_profile import inspect_profile


def _archive_members():
    for name, version in [('desktop', '1.2.3'), ('api', '8.1.0')]:
        yield f'apps/{name}/package.json', json.dumps({
            'name': f'Product {name}', 'version': version,
            'author': f'Author {name}', 'dependencies': {'runtime-' + name: '1.0'}
        }).encode()


@pytest.mark.parametrize('format', ['zip', 'tar'])
def test_component_archive_isolation_and_identity(tmp_path, format):
    path = tmp_path / f'multi.{format}'
    if format == 'zip':
        with ZipFile(path, 'w') as archive:
            for name, data in _archive_members():
                archive.writestr(name, data)
    else:
        with tarfile.open(path, 'w') as archive:
            for name, data in _archive_members():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
    preview = inspect_profile(path, component='apps/desktop', include_icon=True)
    assert preview['name'] == 'Product desktop'
    assert preview['version'] == '1.2.3'
    assert preview['publisher'] == 'Author desktop'
    assert preview['_selected_component'] == 'apps/desktop'
    assert 'Product api' not in str(preview)
    assert preview['_source_intelligence']['execution_authorized'] is False


def test_completed_signal_reentrant_submission_does_not_deadlock():
    lock, shutdown, active = threading.Lock(), threading.Event(), set()
    completed = threading.Event()
    calls = []

    class Signals:
        def __init__(self):
            self.completed = self
        def emit(self, rid, *_args):
            calls.append(rid)
            if rid == 1:
                assert submit(2)
            else:
                completed.set()

    signals = Signals()
    def submit(rid):
        return start_source_inspection(signals=signals, shutdown=shutdown,
            threads=active, threads_lock=lock, request_id=rid,
            context=('app', 'github', str(rid)),
            inspect_profile=lambda source, **kw: {'name': source},
            field_names=('name',))
    assert submit(1)
    assert completed.wait(5), 'Reentrant callback should not block the queue'
    for worker in list(active):
        worker.join(5)
    assert calls == [1, 2]
    assert not active


def test_corrupt_optional_icon_manifest_falls_through_to_valid_explicit_config():
    from project_icon_discovery import discover
    names = {'packpilot-package.json', 'pilotage-package.json', 'package.json',
             'resources/real.ico', 'assets/icon.svg'}
    contents = {
        'packpilot-package.json': b'{broken',
        'pilotage-package.json': b'{"icon":"resources/real.ico"}',
        'package.json': b'{"name":"demo"}',
    }
    assert discover(names, contents.__getitem__) == 'resources/real.ico'


def test_corrupt_package_json_does_not_hide_literal_inno_icon():
    from project_icon_discovery import discover
    names = {'package.json', 'setup.iss', 'assets/app.ico', 'assets/logo.svg'}
    contents = {
        'package.json': b'{bad',
        'setup.iss': b'[Setup]\nAppName=One App\nSetupIconFile=assets/app.ico\n',
    }
    assert discover(names, contents.__getitem__) == 'assets/app.ico'


def test_large_generated_dependency_tree_does_not_hide_source(tmp_path):
    from source_intelligence import inspect_local_identity
    root = tmp_path / 'product'
    root.mkdir()
    (root / 'package.json').write_text('{"name":"genuine","version":"1.0.0"}')
    deps = root / 'node_modules' / 'arbitrary'
    deps.mkdir(parents=True)
    for i in range(180):
        (deps / f'{i}.json').write_text('{"name":"ignored"}')
    result = inspect_local_identity(root)
    assert result['identity']['name'] == 'genuine'
    assert not any('node_modules' in str(e) for e in result['evidence'])


def test_local_component_symlink_does_not_expose_other_project(tmp_path):
    from source_intelligence import inspect_local_component_identity
    root = tmp_path / 'workspace'
    (root / 'apps' / 'ui').mkdir(parents=True)
    (root / 'apps' / 'ui' / 'package.json').write_text('{"name":"UI","version":"3.0.0"}')
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'package.json').write_text('{"name":"SECRET"}')
    link = root / 'apps' / 'ui' / 'linked'
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('Platform does not permit symlink creation')
    result = inspect_local_component_identity(root, 'apps/ui')
    assert result['identity']['name'] == 'UI'
    assert 'SECRET' not in str(result)
