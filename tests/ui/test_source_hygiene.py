from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2]


def test_manual_workflow_only():
    yaml = (ROOT / '.github/workflows/manual-tests.yml').read_text(encoding='utf-8')
    assert 'workflow_dispatch:' in yaml
    assert not any(line.strip().startswith(('push:', 'pull_request:', 'schedule:', 'workflow_run:')) for line in yaml.splitlines())
    assert 'contents: read' in yaml


def test_source_has_no_prebundled_other_app_keys():
    assert not (ROOT / 'assets/release-trust').exists()
    source = (ROOT / 'src/ui/release_preparation_dialog.py').read_text(encoding='utf-8')
    assert "folder = root / 'assets' / 'release-trust' / app" not in source
    assert "'.package-pilotage' / 'release-trust' / app" in source


def test_current_docs_and_metadata():
    assert not (ROOT / 'raporlar').exists()
    assert (ROOT / 'README.md').is_file()
    generated_dirs = {'.git', '.venv', 'venv', 'env', '.tox', '.nox', 'node_modules',
                      '.pytest_cache', '__pycache__', '.mypy_cache', '.ruff_cache', '.cache'}
    markdown_files = [path.relative_to(ROOT).as_posix() for path in ROOT.rglob('*.md')
                      if not any(part.casefold() in generated_dirs for part in path.relative_to(ROOT).parts)]
    assert sorted(markdown_files) == ['README.md', 'docs/README.en.md', 'docs/TEKNOLOJI.md']
    info = json.loads((ROOT / 'metadata' / 'PACKAGE_INFO.json').read_text(encoding='utf-8'))
    # VERSION.txt is the installer's semantic version; development_revision is
    # tracked separately so self-package identity and version gates agree.
    assert (ROOT / 'metadata' / 'VERSION.txt').read_text(encoding='utf-8').strip() == info['application_version'] == info['version']
    assert info['development_revision'].startswith('r')
    assert info['source_patch_revision'].startswith(info['development_revision'])
