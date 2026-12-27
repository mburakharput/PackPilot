from pathlib import Path
import pytest
from project_build_inputs import validate_selected_config
from generic_build_plan import plan_candidate, check_plan_tools


def test_retry_file_checks_fields_without_exposing_values(tmp_path):
    config = tmp_path / '.env.local'
    config.write_text('NEXT_PUBLIC_API_URL=https://localhost\nSECRET_TOKEN=not-for-logs\n', encoding='utf-8')
    assert validate_selected_config(config, ['NEXT_PUBLIC_API_URL']) == ('NEXT_PUBLIC_API_URL',)
    with pytest.raises(ValueError, match='NEXT_PUBLIC_OTHER') as error:
        validate_selected_config(config, ['NEXT_PUBLIC_OTHER'])
    assert 'not-for-logs' not in str(error.value)


def test_retry_file_rejects_untrusted_field_requests(tmp_path):
    config = tmp_path / '.env'
    config.write_text('NEXT_PUBLIC_KEY=ok\n')
    with pytest.raises(ValueError, match='güvenli değil'):
        validate_selected_config(config, ['SECRET_KEY'])


def test_dotnet_recipe_missing_tool_blocks_before_build(tmp_path):
    (tmp_path / 'App.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"/>')
    plan = plan_candidate(tmp_path, tmp_path / 'out')
    assert plan['engine'] == 'dotnet'
    status = check_plan_tools(plan, locator=lambda name: None)
    assert not status['ready']
    assert status['missing'][0]['tool'] == 'dotnet'
    assert status['missing'][0]['stage'] == 1


def test_node_recipe_only_checks_its_own_tool(tmp_path):
    (tmp_path / 'package.json').write_text('{"scripts":{"build":"node build.js"}}')
    (tmp_path / 'package-lock.json').write_text('{}')
    plan = plan_candidate(tmp_path, tmp_path / 'out')
    assert plan['engine'] == 'npm'
    status = check_plan_tools(plan, locator=lambda name: '/fake/npm.cmd' if name == 'npm.cmd' else None)
    assert status['ready']
    assert all(item['tool'] == 'npm.cmd' for item in status['found'])
