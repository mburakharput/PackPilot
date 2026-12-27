"""GitHub display hints and registry grouping never authorize a build."""
from tests.helpers.legacy_card_expectations import legacy_card

import base64
import json
from pathlib import Path

import github_repository_preview as preview
from github_logo_cache import choose_icon
from registered_project_sync import source_facts


def test_icon_discovery_works_without_project_specific_paths():
    paths = {'package.json', 'src/assets/product-logo.png', 'docs/screenshot.png'}
    facts = legacy_card('someone/tool', paths, lambda _: {'name': 'tool'})
    assert facts['icon'] == 'src/assets/product-logo.png'
    assert choose_icon(paths) == 'src/assets/product-logo.png'


def test_manifest_icon_wins_over_generic_fallback():
    paths = {'pilotage-package.json', 'images/logo.png', 'resources/company.ico'}
    facts = legacy_card('someone/tool', paths,
                                         lambda _: {'icon': 'resources/company.ico'})
    assert facts['icon'] == 'resources/company.ico'


def test_preview_reads_extension_type_and_icon_at_commit(monkeypatch):
    sha = 'b' * 40
    manifest = {'manifest_version': 3, 'name': 'My Extension', 'version': '1.2',
                'icons': {'128': 'images/icon.png'}}
    img = b'\x89PNG\r\n\x1a\n' + b'\0' * 20
    def api(endpoint, **kwargs):
        if endpoint == 'repos/me/addon':
            return {'full_name': 'me/addon', 'default_branch': 'main', 'private': True}
        if endpoint.endswith('commits/main'):
            return {'sha': sha}
        if endpoint.endswith('git/trees/' + sha + '?recursive=1'):
            return {'truncated': False, 'tree': [
                {'path': 'manifest.json', 'type': 'blob'},
                {'path': 'images/icon.png', 'type': 'blob'}]}
        if endpoint.endswith('releases/latest'):
            return {}
        if '/contents/manifest.json?' in endpoint:
            payload = json.dumps(manifest).encode()
        elif '/contents/images/icon.png?' in endpoint:
            payload = img
        else:
            raise AssertionError(endpoint)
        return {'type': 'file', 'encoding': 'base64', 'size': len(payload),
                'content': base64.b64encode(payload).decode()}
    monkeypatch.setattr(preview, '_api', api)
    got = preview.preview_repository('me/addon', include_icon=True)
    assert got['kind'] == 'extension'
    assert got['technology'] == 'Tarayıcı eklentisi'
    assert got['icon'] == 'images/icon.png'
    assert got['_icon_bytes'] == img
    assert got['verified'] is False
    saved = source_facts(got, got['commit_sha'])
    assert saved['kind'] == 'extension'
    assert saved['commit_sha'] == sha


def test_compact_grouped_registry_uses_no_baked_in_apps():
    source = (Path(__file__).resolve().parents[2] / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    assert "p['name'].casefold()" in source
    assert "title = 'Eklentiler' if group_key == 'extension' else 'Windows uygulamaları'" in source
    assert 'heading.setFlags(Qt.NoItemFlags)' in source
    assert 'self.projects.setSpacing(2)' in source
    assert 'self._queue_metadata_warmup()' in source
