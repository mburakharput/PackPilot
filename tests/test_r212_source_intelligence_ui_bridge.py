"""Read-only intelligence results share existing background source profile flow."""
from pathlib import Path
import json
import zipfile
from source_inspection_worker import inspect_source_safely


def test_local_source_intelligence_joins_profile_without_promoting_build(tmp_path):
    (tmp_path / 'pyproject.toml').write_text('[project]\nname="project-slug"\nversion="1.2.3"\n', encoding='utf-8')
    def profile(_source, *, mode, include_icon):
        return {'name': 'Existing display name', 'version': '1.2.3'}
    actual = inspect_source_safely(('a', 'computer', str(tmp_path)), profile, ('name', 'version'))
    assert actual['name'] == 'Existing display name'
    assert actual['_source_intelligence']['identity']['version'] == '1.2.3'
    assert actual['_source_intelligence']['execution_authorized'] is False
    assert actual['_source_intelligence']['capabilities']['execution_authorized'] is False


def test_zip_source_intelligence_joins_profile(tmp_path):
    archive = tmp_path / 'project.zip'
    with zipfile.ZipFile(archive, 'w') as dest:
        dest.writestr('package.json', json.dumps({'name':'technical-name','version':'1.0.0','build':{'productName':'True App'}}))
    actual = inspect_source_safely(('a','computer',str(archive)), lambda *_args,**_kw:{'name':'Kept'}, ('name',))
    assert actual['name'] == 'Kept'
    assert actual['_source_intelligence']['identity']['name'] == 'True App'


def test_optional_intelligence_failure_does_not_discard_profile(tmp_path):
    (tmp_path / 'package.json').write_text('{broken', encoding='utf-8')
    actual = inspect_source_safely(('a','computer',str(tmp_path)), lambda *_args,**_kw:{'name':'Kept'}, ('name',))
    assert actual['name'] == 'Kept'
    assert actual.get('_inspection_error') is None


def test_github_mock_never_causes_network_enrichment():
    calls=[]
    def profile(_source, *, mode, include_icon):
        calls.append(mode)
        return {'name':'GitHub App'}
    result=inspect_source_safely(('a','github','org/private'), profile, ('name',))
    assert result == {'name':'GitHub App'} and calls == ['github']


def test_ui_guards_stale_context_and_does_not_persist_intelligence_as_trust():
    source=(Path(__file__).resolve().parents[1]/'src/packaging/expert_profile_actions.py').read_text(encoding='utf-8')
    callback=source.split('def _on_profile_inspected(',1)[1].split('def _sync_registered_project_facts(',1)[0]
    assert 'request_id != self._profile_inspection_id' in callback
    assert 'context != self._expert_profile_context()' in callback
    assert "detected.pop('_source_intelligence', None)" in callback
    assert 'self._source_intelligence_context = context' in callback
    assert 'current_source_intelligence' in source
    assert '_source_intelligence_current = None' in source
