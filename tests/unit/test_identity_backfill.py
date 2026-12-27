"""Bounded GitHub identity backfill for cards with incomplete primary evidence."""
import base64
import json
import github_repository_preview as github

SHA = 'a' * 40


def emulate(monkeypatch, files):
    calls = []
    def api(endpoint, **kwargs):
        calls.append(endpoint)
        if endpoint == 'repos/fixture/product':
            return {'full_name': 'fixture/product', 'default_branch': 'main'}
        if '/commits/' in endpoint:
            return {'sha': SHA}
        if '/git/trees/' in endpoint:
            return {'tree': [{'path': name, 'type': 'blob', 'mode': '100644'}
                             for name in files]}
        if '/contents/' in endpoint:
            name = endpoint.split('/contents/', 1)[1].split('?ref=', 1)[0]
            raw = files[name].encode()
            return {'type': 'file', 'encoding': 'base64', 'size': len(raw),
                    'content': base64.b64encode(raw).decode()}
        raise AssertionError(endpoint)
    monkeypatch.setattr(github, '_api', api)
    return calls


def test_large_workspace_without_version_can_read_late_installer(monkeypatch):
    # Unlike r256 the fallback is permitted beyond the first 20, but cannot
    # grow without bound. Every field still goes through the common resolver.
    files = {'package.json': json.dumps({'name': 'frontend-root', 'dependencies': {'vite': '*'}})}
    for i in range(35):
        files[f'projects/module{i:02d}.csproj'] = '<Project><PropertyGroup><AssemblyName>Library</AssemblyName></PropertyGroup></Project>'
    files['tools/build/app.iss'] = '[Setup]\nAppName=Demo\nAppVersion=7.6.5\n'
    calls = emulate(monkeypatch, files)
    profile = github.preview_repository('fixture/product')
    # A workspace containing many independent csproj candidates is ambiguous;
    # assert the late setup was actually read, not that a version is guessed.
    assert profile['version'] == ''
    assert profile['_card_read_limit'] == 'time_and_bytes'
    from source_card_manifest_schedule import identity_backfill_candidates, card_manifest_priority
    paths = set(files)
    extra = identity_backfill_candidates(paths, already=set(card_manifest_priority(paths)[:20]),
                                         missing={'version'})
    assert extra[0] == 'tools/build/app.iss'
    assert profile['_card_metadata_bytes'] <= github.CARD_METADATA_BYTE_BUDGET
    assert sum('/git/trees/' in c for c in calls) == 1


def test_source_with_complete_card_does_not_fetch_installers(monkeypatch):
    files = {'pyproject.toml': '[project]\nname="example"\nversion="1.2.3"\nauthors=[{name="Example Publisher"}]\n',
             'tools/setup.iss': '[Setup]\nAppVersion=999.0\n'}
    calls = emulate(monkeypatch, files)
    profile = github.preview_repository('fixture/product')
    assert profile['version'] == '1.2.3'
    assert not any('/contents/tools/setup.iss' in call for call in calls)


def test_finite_budget_preserves_explicit_partial_state(monkeypatch):
    files = {'package.json': json.dumps({'name': 'frontend'})}
    files.update({f'projects/module{i:03d}.csproj': '<Project></Project>' for i in range(100)})
    calls = emulate(monkeypatch, files)
    profile = github.preview_repository('fixture/product')
    assert profile['version'] == ''  # Missing evidence must never invent a version.
    assert profile['_card_metadata_bytes'] <= github.CARD_METADATA_BYTE_BUDGET
    assert len([c for c in calls if '/contents/' in c]) == profile['_card_manifest_reads']
