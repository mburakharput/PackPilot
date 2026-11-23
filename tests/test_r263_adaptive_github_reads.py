"""r263: adaptive reads have no 20+12 ceiling; safe byte/time limits remain."""
import json

import github_repository_preview as github
from tests.test_r257_identity_backfill import emulate


def test_can_read_more_than_32_manifests_when_identity_remains_unresolved(monkeypatch):
    files = {'package.json': json.dumps({'name': 'web-frontend'})}
    files.update({f'projects/module{i:03d}.csproj':
                  '<Project><PropertyGroup><AssemblyName>Library</AssemblyName></PropertyGroup></Project>'
                  for i in range(42)})
    calls = emulate(monkeypatch, files)
    profile = github.preview_repository('fixture/product')
    assert profile['_card_manifest_reads'] > 32
    assert profile['version'] == ''  # No fabricated sibling version.
    assert len([name for name in calls if '/contents/' in name]) == profile['_card_manifest_reads']
    assert profile['_card_metadata_bytes'] <= github.CARD_METADATA_BYTE_BUDGET


def test_metadata_byte_ceiling_marks_partial_and_stops_fetching(monkeypatch):
    files = {'package.json': json.dumps({'name': 'web-frontend'})}
    files.update({f'projects/module{i:03d}.csproj':
                  '<Project><PropertyGroup><Description>' + ('x' * 110000) +
                  '</Description></PropertyGroup></Project>' for i in range(40)})
    calls = emulate(monkeypatch, files)
    profile = github.preview_repository('fixture/product')
    assert profile['_card_budget_exhausted'] is True
    assert profile['_metadata_partial'] is True
    assert profile['_profile_complete'] is False
    assert profile['_card_metadata_bytes'] <= github.CARD_METADATA_BYTE_BUDGET
    assert profile['_card_manifest_reads'] < 40


def test_provisional_updates_do_not_claim_final_profile(monkeypatch):
    files = {'package.json': json.dumps({'name': 'web-frontend'}),
             'pyproject.toml': '[project]\nname="demo"\nversion="4.5.6"\n'}
    emulate(monkeypatch, files)
    updates = []
    final = github.preview_repository('fixture/product', on_progress=updates.append)
    assert updates
    assert any(item.get('version') == '4.5.6' for item in updates)
    assert final['version'] == '4.5.6'
    assert all('verified' not in item and '_profile_complete' not in item for item in updates)
