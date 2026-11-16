import subprocess
import sys

from installed_dependencies import PROBE


def test_installed_probe_verifies_existing_bounds(tmp_path):
    path = tmp_path / 'requirements.txt'
    path.write_text('# offline environment\npackaging>=1\n', encoding='utf-8')
    result = subprocess.run([sys.executable, '-c', PROBE, str(path)], capture_output=True, text=True)
    assert result.returncode == 0
    assert 'INSTALLED_DEPENDENCIES_VERIFIED=' in result.stdout


def test_installed_probe_blocks_incompatible_or_download_requirements(tmp_path):
    path = tmp_path / 'requirements.txt'
    for content in ('packaging<0', 'packaging @ https://example.invalid/package.whl', '-r other.txt'):
        path.write_text(content, encoding='utf-8')
        result = subprocess.run([sys.executable, '-c', PROBE, str(path)], capture_output=True, text=True)
        assert result.returncode != 0
