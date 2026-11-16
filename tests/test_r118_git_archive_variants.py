"""r118 regression for source-owned Git archive syntax in PowerShell."""
import subprocess
import shutil
from pathlib import Path

import pytest

from source_windows_recipe import _needs_snapshot_git, build, discover


@pytest.mark.parametrize('script', [
    'git archive --format=zip HEAD -o source.zip',
    'git -C $repoRoot archive --format=zip HEAD -o source.zip',
    '& git -C "$repoRoot" archive --format=zip HEAD -o source.zip',
    '$result = git -C $repoRoot archive --format=zip HEAD -o source.zip',
    'git.exe -C "$repoRoot" archive --format=zip HEAD -o source.zip',
    '$null = & git -c core.autocrlf=false -C "$repoRoot" archive HEAD',
])
def test_detect_archive_variations(tmp_path, script):
    recipe = tmp_path / 'build-windows.ps1'
    recipe.write_text(script + '\n', encoding='utf-8')
    assert _needs_snapshot_git(recipe)


def test_no_snapshot_for_comment_only_or_unrelated_git(tmp_path):
    recipe = tmp_path / 'build-windows.ps1'
    recipe.write_text('# git archive HEAD\ngit status\n', encoding='utf-8')
    assert not _needs_snapshot_git(recipe)


def test_git_c_archive_is_prepared_before_script_execution(tmp_path, monkeypatch, capsys):
    if not shutil.which('git'):
        pytest.skip('Git not installed')
    installer = tmp_path / 'installer'
    installer.mkdir()
    (installer / 'build-windows.ps1').write_text(
        '$repoRoot = Split-Path $PSScriptRoot -Parent\n'
        '& git -C "$repoRoot" archive --format=zip --output "$repoRoot/source.zip" HEAD\n',
        encoding='utf-8')
    (installer / 'Generic.iss').write_text(
        '[Setup]\nAppName=Generic\nAppPublisher=Publisher\nAppVersion=3.0.0\n'
        'OutputDir=..\\release\nOutputBaseFilename=Generic-Setup\n',
        encoding='utf-8')
    (tmp_path / 'readme.md').write_text('source evidence', encoding='utf-8')
    plan = discover(tmp_path)
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda path: None)

    def fake_run(cmd, cwd, **kwargs):
        assert (cwd / '.git').is_dir()
        subprocess.run(['git', '-C', str(cwd), 'archive', '--format=zip',
                        '--output', str(cwd / 'source.zip'), 'HEAD'], check=True)
        assert (cwd / 'source.zip').is_file()
        target = cwd / plan['artifact']
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b'mock PE')

    build(tmp_path, plan, {}, run=fake_run, tools={
        'PowerShell': 'powershell.exe', 'Inno Setup': '/inno/ISCC.exe'})
    assert 'SOURCE_GIT_SNAPSHOT=' in capsys.readouterr().out
