"""Source-neutral card invariants; no real network, execution or Windows needed."""
import base64
import io
import json
from pathlib import Path
from zipfile import ZipFile

import github_repository_preview as github
from expert_project_profile import inspect_profile
from source_card_manifest_schedule import card_manifest_priority

SHA = 'a' * 40


def _github(monkeypatch, files):
    calls = []
    def api(endpoint, **kwargs):
        calls.append(endpoint)
        if endpoint == 'repos/test/product':
            return {'full_name':'test/product','default_branch':'main'}
        if '/commits/' in endpoint:
            return {'sha':SHA}
        if '/git/trees/' in endpoint:
            return {'tree':[{'path':name,'type':'blob','mode':'100644'} for name in files]}
        if '/contents/' in endpoint:
            name = endpoint.split('/contents/')[1].split('?')[0]
            raw=files[name]
            raw=raw.encode() if isinstance(raw,str) else raw
            return {'type':'file','encoding':'base64','size':len(raw),'content':base64.b64encode(raw).decode()}
        raise AssertionError(endpoint)
    monkeypatch.setattr(github,'_api',api)
    return calls


def test_single_desktop_profile_is_identical_across_folder_zip_and_github(tmp_path, monkeypatch):
    files={
      'package.json':json.dumps({'name':'frontend','version':'0.1.0','dependencies':{'next':'15'}}),
      'desktop/package.json':json.dumps({'name':'shell','version':'1.0.19','author':'Example',
                          'devDependencies':{'electron':'32'},
                          'build':{'productName':'Teacher App','appId':'org.example.teacher',
                                   'win':{'icon':'assets/app.ico'}}}),
      'desktop/assets/app.ico': b'\x00\x00\x01\x00' + b'\x00'*24,
    }
    root=tmp_path/'project';root.mkdir()
    archive=tmp_path/'source.zip'
    with ZipFile(archive,'w') as z:
        for name,value in files.items():
            raw=value.encode() if isinstance(value,str) else value
            target=root/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
            z.writestr(name,raw)
    calls=_github(monkeypatch,files)
    local=inspect_profile(str(root))
    zipped=inspect_profile(str(archive))
    remote=inspect_profile('test/product',mode='github')
    for field in ('name','version','publisher','app_id','technology'):
        assert local[field]==zipped[field]==remote[field],(field,local[field],zipped[field],remote[field])
    assert remote['version']=='1.0.19'
    assert remote['name']=='Teacher App'
    assert remote['icon']=='desktop/assets/app.ico'
    assert zipped['icon']=='desktop/assets/app.ico'
    assert len([call for call in calls if '/git/trees/' in call])==1


def test_large_repository_cache_never_fetches_same_manifest_twice(monkeypatch):
    files={'package.json':json.dumps({'name':'root-app','version':'2.3.4'})}
    files.update({f'packages/lib{i:03d}/package.json':json.dumps({'name':f'lib{i}'}) for i in range(180)})
    calls=_github(monkeypatch, files)
    profile=github.preview_repository('test/product')
    downloads=[call.split('/contents/')[1].split('?')[0] for call in calls if '/contents/' in call]
    assert len(downloads)==len(set(downloads))
    assert profile['_card_metadata_bytes'] <= github.CARD_METADATA_BYTE_BUDGET
    assert profile['_metadata_partial'] is True
    assert profile['_profile_complete'] is False
    assert profile['version']=='2.3.4'


def test_shared_schedule_not_github_private():
    assert callable(card_manifest_priority)
    assert not hasattr(github,'_card_manifest_priority')


def test_all_adapters_delegate_to_one_card_resolver():
    import archive_metadata
    import source_manifest_readers
    import source_profile_pipeline
    from pathlib import Path
    base=Path(__file__).resolve().parents[1]
    for filename in ('src/packaging/archive_metadata.py','src/packaging/source_manifest_readers.py','src/github/github_repository_preview.py'):
        source=(base/filename).read_text(encoding='utf-8')
        assert 'resolve_card_profile(' in source, filename
    expert=(base/'src/packaging/expert_project_profile.py').read_text(encoding='utf-8')
    assert 'inspect_selected_profile_for_auto(' not in expert
    assert 'preferred_desktop_component(' not in expert
    assert '_card_manifest_priority(' not in (base/'src/github/github_repository_preview.py').read_text(encoding='utf-8')
