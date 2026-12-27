from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_builder_sources, read_window_sources
import json
from pathlib import Path
from zipfile import ZipFile
from source_candidates import discover_candidates
from generic_build_plan import plan_candidate


def test_dotnet_directory_keeps_relative_path_and_requires_explicit_selection(tmp_path):
    for name in ('src/App.csproj', 'other/Another.csproj'):
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text('<Project Sdk="Microsoft.NET.Sdk"/>')
    result = discover_candidates(tmp_path)
    assert result['dotnet_projects'] == ['other/Another.csproj', 'src/App.csproj']
    assert result['selection_required']
    assert not plan_candidate(tmp_path, tmp_path / 'out')['steps']
    chosen = plan_candidate(tmp_path, tmp_path / 'out', selected_recipe='src/App.csproj')
    assert chosen['steps'][0][:2] == ['dotnet', 'publish']
    assert Path(chosen['steps'][0][2]) == tmp_path / 'src' / 'App.csproj'


def test_zip_wrap_is_stripped_for_preview_only(tmp_path):
    zip_path = tmp_path / 'app.zip'
    with ZipFile(zip_path, 'w') as z:
        z.writestr('myapp/src/main.py', 'pass')
        z.writestr('myapp/app.py', 'pass')
        z.writestr('myapp/pyproject.toml', '[project]')
    found = discover_candidates(zip_path)
    assert found['python_entries'] == ['app.py', 'src/main.py']
    assert found['selection_required']


def test_never_follow_symlinks(tmp_path):
    real = tmp_path / 'actual'; real.mkdir()
    (real / 'main.py').write_text('pass')
    link = tmp_path / 'link'
    try:
        link.symlink_to(real, target_is_directory=True)
    except (OSError, NotImplementedError):
        return
    result = discover_candidates(tmp_path)
    assert 'link/main.py' not in result['python_entries']


def test_no_candidates_for_unknown_source(tmp_path):
    result = discover_candidates(tmp_path / 'missing')
    assert not result['selection_required']


def test_backend_receives_selected_dotnet_recipe():
    source = read_builder_sources(contract_anchor(__file__))
    assert "selected_recipe=getattr(args, 'recipe', None)" in source or 'selected_recipe=getattr(args, "recipe", None)' in source
    assert "parser.add_argument('--recipe'" in source
    gui = ("\n".join((
    read_window_sources(contract_anchor(__file__)),
    read_builder_sources(contract_anchor(__file__)),
    Path(__file__).parents[2].joinpath('src/ui/main_workflow_actions.py').read_text(encoding='utf-8'),
)))
    assert "command.extend(['--recipe', selected_recipe])" in gui
    assert "len(options['dotnet_projects']) > 1 and not selected_recipe" in gui
