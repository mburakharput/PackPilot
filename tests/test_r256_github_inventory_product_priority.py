"""Regression: one full Git tree; product manifests survive crowded monorepos."""
import json
from source_card_manifest_schedule import card_manifest_priority
import github_repository_preview as github

SHA = 'a' * 40


def test_complete_recursive_tree_is_not_repeated(monkeypatch):
    files={'package.json':json.dumps({'name':'root','version':'2.3.0'}),
           'desktop/package.json':json.dumps({'name':'desktop','version':'3.0.0'})}
    calls=[]
    def api(endpoint, **kwargs):
        calls.append(endpoint)
        if endpoint == 'repos/test/product':
            return {'full_name':'test/product','default_branch':'main'}
        if '/commits/' in endpoint: return {'sha':SHA}
        if '/git/trees/' in endpoint:
            return {'tree':[{'path':'desktop','type':'tree','mode':'040000'},
                            *[{'path':p,'type':'blob','mode':'100644'} for p in files]]}
        if '/contents/' in endpoint:
            import base64
            path=endpoint.split('/contents/')[1].split('?')[0]
            raw=files[path].encode()
            return {'type':'file','encoding':'base64','size':len(raw),'content':base64.b64encode(raw).decode()}
        raise AssertionError(endpoint)
    monkeypatch.setattr(github,'_api',api)
    result=github.preview_repository('test/product')
    assert result['version']
    assert [x for x in calls if '/git/trees/' in x] == [f'repos/test/product/git/trees/{SHA}?recursive=1']


def test_product_manifest_prioritized_over_unrelated_workspace_packages():
    files={'package.json','desktop/electron-builder.yml','desktop/package.json',
           *{f'packages/lib{i:03d}/package.json' for i in range(60)}}
    order=card_manifest_priority(files)
    assert 'desktop/electron-builder.yml' in order[:20]
    assert 'desktop/package.json' in order[:20]
    assert 'package.json' in order[:20]


def test_setup_manifest_remains_deferred_when_primary_exists():
    files={'package.json','installer/product.iss'}
    assert 'installer/product.iss' not in card_manifest_priority(files)


def test_missing_primary_version_reads_setup_only_when_needed(tmp_path, monkeypatch):
    from zipfile import ZipFile
    from expert_project_profile import inspect_profile
    import base64
    files = {
        'package.json': json.dumps({'name':'sample-app','dependencies':{'electron':'30'}}),
        'installer/sample.iss': '[Setup]\nAppName=Sample App\nAppVersion=4.5.6\nAppPublisher=Example\n',
    }
    root=tmp_path/'folder'; root.mkdir()
    for name, content in files.items():
        target=root/name; target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(content,encoding='utf-8')
    calls=[]
    def api(endpoint, **kwargs):
        calls.append(endpoint)
        if endpoint=='repos/test/product': return {'full_name':'test/product','default_branch':'main'}
        if '/commits/' in endpoint: return {'sha':SHA}
        if '/git/trees/' in endpoint:
            return {'tree':[{'path':p,'type':'blob','mode':'100644'} for p in files]}
        if '/contents/' in endpoint:
            name=endpoint.split('/contents/')[1].split('?')[0]
            raw=files[name].encode()
            return {'type':'file','encoding':'base64','size':len(raw),
                    'content':base64.b64encode(raw).decode()}
        raise AssertionError(endpoint)
    monkeypatch.setattr(github,'_api',api)
    local=inspect_profile(str(root))
    remote=github.preview_repository('test/product')
    assert local['version']==remote['version']=='4.5.6'
    assert sum('/contents/installer/sample.iss' in x for x in calls)==1
    assert len([x for x in calls if '/git/trees/' in x])==1


def test_crowded_workspace_keeps_declared_desktop_product(monkeypatch):
    """A real desktop product must outrank unrelated nested library packages."""
    import base64
    files={
        'package.json':json.dumps({'name':'frontend','version':'0.1.0',
            'dependencies':{'next':'15'},'devDependencies':{'electron':'30','electron-builder':'25'}}),
        'desktop/electron-builder.yml':'productName: Teacher Desktop\nappId: tr.example.desktop\ndirectories:\n  app: desktop\n',
        'desktop/package.json':json.dumps({'name':'desktop-runtime','version':'2.7.3',
                                            'main':'main.js','author':'Example Publisher'}),
        'desktop/main.js':'',
    }
    files.update({f'packages/lib{i:03d}/package.json':json.dumps({'name':f'lib{i}','version':'0.0.1'})
                  for i in range(80)})
    calls=[]
    def api(endpoint, **kwargs):
        calls.append(endpoint)
        if endpoint=='repos/test/product': return {'full_name':'test/product','default_branch':'main'}
        if '/commits/' in endpoint: return {'sha':SHA}
        if '/git/trees/' in endpoint:
            return {'tree':[{'path':n,'type':'blob','mode':'100644'} for n in files]}
        if '/contents/' in endpoint:
            path=endpoint.split('/contents/')[1].split('?')[0]
            raw=files[path].encode()
            return {'type':'file','size':len(raw),'encoding':'base64',
                    'content':base64.b64encode(raw).decode()}
        raise AssertionError(endpoint)
    monkeypatch.setattr(github,'_api',api)
    profile=github.preview_repository('test/product')
    assert profile['version']=='2.7.3'
    assert profile['name']=='Teacher Desktop'
    assert profile['app_id']=='tr.example.desktop'
    assert profile['_card_metadata_bytes'] <= github.CARD_METADATA_BYTE_BUDGET
