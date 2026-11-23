import json
from source_product_component import preferred_desktop_component


def reader_factory(manifests):
    return lambda path: json.loads(manifests[path])


def test_authored_electron_product_auto_selected():
    manifests = {
        'package.json': json.dumps({'dependencies': {'next': '15.0'}}),
        'desktop/package.json': json.dumps({'devDependencies': {'electron': '32'},
                                            'build': {'productName': 'Öğretmen Asistanı', 'appId': 'tr.ogretmen'}}),
    }
    assert preferred_desktop_component(manifests, reader_factory(manifests)) == 'desktop'


def test_two_declared_desktop_products_stay_ambiguous():
    manifests = {
        'package.json': json.dumps({'dependencies': {'next': '15.0'}}),
        'desktop/package.json': json.dumps({'devDependencies': {'electron': '32'}, 'build': {'productName': 'A'}}),
        'admin/package.json': json.dumps({'dependencies': {'electron': '32'}, 'build': {'productName': 'B'}}),
    }
    assert preferred_desktop_component(manifests, reader_factory(manifests)) is None


def test_no_explicit_product_must_not_guess():
    manifests = {'package.json': '{"dependencies":{"next":"15"}}',
                 'desktop/package.json': '{"dependencies":{"electron":"32"}}'}
    assert preferred_desktop_component(manifests, reader_factory(manifests)) is None


def test_corrupt_nested_metadata_does_not_override_root():
    manifests = {'package.json': '{"dependencies":{"next":"15"}}',
                 'desktop/package.json': 'broken'}
    def read(path):
        return json.loads(manifests[path])
    assert preferred_desktop_component(manifests, read) is None


def test_local_profile_shows_explicit_nested_product_in_main_card(tmp_path):
    from expert_project_profile import inspect_profile
    (tmp_path / 'desktop').mkdir()
    (tmp_path / 'package.json').write_text('{"dependencies":{"next":"15"}}')
    (tmp_path / 'desktop' / 'package.json').write_text(json.dumps({
        'name': 'technical-shell', 'version': '1.0.3', 'author': 'mburakharput',
        'devDependencies': {'electron': '32'},
        'build': {'productName': 'Öğretmen Asistanı', 'appId': 'tr.ogretmenasistani.desktop'},
    }), encoding='utf-8')
    result = inspect_profile(str(tmp_path))
    assert result['name'] == 'Öğretmen Asistanı'
    assert result['version'] == '1.0.3'
    assert result['publisher'] == 'mburakharput'
    assert result['_auto_component'] == 'desktop'


def test_github_profile_prefers_nested_product_with_bounded_reads(monkeypatch):
    import base64
    import github_repository_preview as gh
    sha = 'a' * 40
    manifests = {
        'package.json': {'dependencies': {'next': '15'}},
        'desktop/package.json': {
            'name': 'technical-shell', 'version': '1.0.3', 'author': 'mburakharput',
            'devDependencies': {'electron': '32'},
            'build': {'productName': 'Öğretmen Asistanı', 'appId': 'tr.ogretmenasistani.desktop'},
        },
    }
    calls = []
    def fake_api(endpoint, **kwargs):
        calls.append(endpoint)
        if endpoint == 'repos/owner/repo':
            return {'full_name': 'owner/repo', 'default_branch': 'main'}
        if '/commits/' in endpoint:
            return {'sha': sha}
        if '/git/trees/' in endpoint:
            return {'tree': [{'path': path, 'type': 'blob', 'mode': '100644'} for path in manifests]}
        if '/contents/' in endpoint:
            path = endpoint.split('/contents/', 1)[1].split('?', 1)[0]
            payload = json.dumps(manifests[path]).encode()
            return {'type': 'file', 'encoding': 'base64', 'size': len(payload),
                    'content': base64.b64encode(payload).decode()}
        raise AssertionError(f'unexpected GitHub request: {endpoint}')
    monkeypatch.setattr(gh, '_api', fake_api)
    result = gh.preview_repository('owner/repo')
    assert result['name'] == 'Öğretmen Asistanı'
    assert result['version'] == '1.0.3'
    assert result['_auto_component'] == 'desktop'
    assert len(calls) <= 6


def test_zip_source_uses_same_single_product_profile(tmp_path):
    import zipfile
    from expert_project_profile import inspect_profile
    archive = tmp_path / 'product.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('project/package.json', '{"dependencies":{"next":"15"}}')
        z.writestr('project/desktop/package.json', json.dumps({
            'name': 'shell', 'version': '1.0.3', 'author': 'mburakharput',
            'devDependencies': {'electron': '32'},
            'build': {'productName': 'Öğretmen Asistanı', 'appId': 'tr.ogretmenasistani.desktop'},
        }))
    result = inspect_profile(str(archive))
    assert result['name'] == 'Öğretmen Asistanı'
    assert result['version'] == '1.0.3'
    assert result['_auto_component'] == 'desktop'
