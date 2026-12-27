import json
import os
from pathlib import Path

import pytest
import yaml

from ci_test_discovery import discover_test_commands


def _workflow(root, text):
    path = root / '.github' / 'workflows' / 'checks.yml'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return path


def test_dotnet_workflow_discovers_test_but_not_build_or_deploy_steps(tmp_path):
    workflow = _workflow(tmp_path, '''name: checks
jobs:
  build:
    steps:
      - run: dotnet build App.csproj --configuration Release
      - run: dotnet test tests/App.Tests.csproj --configuration Release
      - run: dotnet publish App.csproj -o publish
''')
    test_file = tmp_path / 'tests' / 'App.Tests.csproj'
    test_file.parent.mkdir()
    test_file.write_text('<Project />')
    commands, evidence = discover_test_commands(tmp_path)
    assert commands == [['dotnet', 'test', 'tests/App.Tests.csproj', '--configuration', 'Release']]
    assert workflow in evidence and test_file in evidence


def test_node_workflow_adds_locked_install_and_allowlisted_checks(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'scripts': {}}))
    (tmp_path / 'package-lock.json').write_text('{}')
    test_file = tmp_path / 'src' / 'sample.test.ts'
    test_file.parent.mkdir()
    test_file.write_text('export {};')
    _workflow(tmp_path, '''name: checks
jobs:
  checks:
    steps:
      - run: npm ci
      - run: npx tsc --noEmit
      - run: npx --yes tsx --test src/sample.test.ts
      - run: npm run build
      - run: curl https://example.invalid
''')
    commands, evidence = discover_test_commands(tmp_path)
    npm = 'npm.cmd' if os.name == 'nt' else 'npm'
    assert commands == [
      [npm, 'ci'],
        ['npx', 'tsc', '--noEmit'],
        ['npx', '--yes', 'tsx', '--test', 'src/sample.test.ts'],
    ]
    assert test_file in evidence


def test_unknown_only_workflow_commands_fail_closed(tmp_path):
    _workflow(tmp_path, '''jobs:
  deploy:
    steps:
      - run: npm run build
      - run: curl https://example.invalid
''')
    with pytest.raises(ValueError, match='tanınan test/typecheck/lint komutu'):
        discover_test_commands(tmp_path)


def test_test_command_with_custom_working_directory_is_not_misrouted(tmp_path):
    _workflow(tmp_path, '''jobs:
  tests:
    steps:
      - working-directory: frontend
        run: npm test
''')
    with pytest.raises(ValueError, match='working-directory'):
        discover_test_commands(tmp_path)


def test_malformed_yaml_is_reported_without_execution(tmp_path):
    _workflow(tmp_path, 'jobs: [not: valid')
    with pytest.raises(yaml.YAMLError):
        discover_test_commands(tmp_path)
