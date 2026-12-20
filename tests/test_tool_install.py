import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tool_install import PACKAGES, install_command


def test_all_supported_tools_have_pinned_ids():
    assert {'git', 'gh', 'python', 'node', 'dotnet', 'iscc', 'rustup', 'go', 'cmake', 'ninja',
            'meson', 'gradle', 'java', 'makensis', 'wix'} == set(PACKAGES)
    assert all('.' in package_id for _, package_id in PACKAGES.values())


@pytest.mark.parametrize('tool', PACKAGES)
def test_exact_noninteractive_commands(tool):
    command = install_command(tool, platform='win32', which=lambda name: 'C:/winget.exe')
    assert command[0] == 'C:/winget.exe'
    assert command[command.index('--id') + 1] == PACKAGES[tool][1]
    assert '--exact' in command and '--disable-interactivity' in command
    assert '--accept-package-agreements' in command
    assert '--accept-source-agreements' in command


def test_refuses_unknown_tool():
    with pytest.raises(ValueError):
        install_command('random-tool', platform='win32', which=lambda _: 'winget')


def test_refuses_non_windows():
    with pytest.raises(RuntimeError):
        install_command('git', platform='linux')


def test_refuses_missing_winget():
    with pytest.raises(RuntimeError):
        install_command('git', platform='win32', which=lambda _: None)


def test_install_reports_post_install_health_probe(monkeypatch, capsys):
    import tool_install
    monkeypatch.setattr(tool_install, 'install_command', lambda tool: ['winget', 'install', tool])
    monkeypatch.setattr(tool_install.subprocess, 'call', lambda command: 0)
    from packpilot_core.services import toolchain_center
    monkeypatch.setattr(toolchain_center, 'probe_tool', lambda tool, run_health_check=True:
        type('Probe', (), {'installed': True, 'healthy': True, 'version': '1.80.0', 'path': 'C:/sdk/rustup.exe'})())
    assert tool_install.install('rustup', approved=True) == 0
    assert 'KURULUM_DOGRULANDI=rustup v1.80.0' in capsys.readouterr().out


def test_install_requires_explicit_user_approval():
    import tool_install
    with pytest.raises(RuntimeError, match='kullanıcı onayı gerekli'):
        tool_install.install('rustup')
