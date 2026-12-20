from generic_build_plan import plan_candidate, check_plan_tools

def test_python_multiple_requires_selection(tmp_path):
    (tmp_path / 'pyproject.toml').write_text('[project]')
    for n in ('a.spec','b.spec'): (tmp_path / n).write_text('# spec')
    x = plan_candidate(tmp_path, tmp_path / 'out')
    assert x['selection_required'] and not x['steps']
    assert x['recipe_candidates'] == ['a.spec','b.spec']
    y = plan_candidate(tmp_path, tmp_path / 'out', selected_recipe='b.spec')
    assert y['steps'][0][-1].endswith('b.spec') and not y['release_eligible']
    assert not plan_candidate(tmp_path, tmp_path / 'out', selected_recipe='../bad.spec')['steps']

def test_dotnet_multiple_requires_selection(tmp_path):
    for n in ('App.csproj','OtherApp.csproj'): (tmp_path/n).write_text('<Project Sdk="Microsoft.NET.Sdk"/>')
    assert plan_candidate(tmp_path,tmp_path/'out')['selection_required']
    y=plan_candidate(tmp_path,tmp_path/'out',selected_recipe='App.csproj')
    assert y['engine']=='dotnet' and any('App.csproj' in v for v in y['steps'][0])

def test_check_tools_uses_only_selected_plan():
    r=check_plan_tools({'steps':[['npm.cmd','ci'],['npm.cmd','run','build']]},locator=lambda n:'C:/npm.cmd' if n=='npm.cmd' else None)
    assert r['ready'] and len(r['found'])==1
    r=check_plan_tools({'steps':[['dotnet','publish']]},locator=lambda n:None)
    assert not r['ready'] and r['missing']==[{'tool':'dotnet','stage':1}]
    assert not check_plan_tools({'steps':[],'issues':['ambiguity']})['ready']
