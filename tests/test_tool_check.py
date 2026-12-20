import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tool_check import check_tools, format_report


def test_missing_tools():
    r = check_tools(which=lambda name: None, env={}, is_file=lambda p: False)
    assert {'node', 'npm', 'dotnet', 'cmake', 'cxx', 'java', 'maven',
            'dotnet_sdk', 'gradle', 'pyinstaller', 'iscc'} <= set(r)
    assert all(not v['installed'] for v in r.values())
    assert '[EKSİK] Git' in format_report(r)


def test_path_detection():
    r = check_tools(which=lambda name: '/tools/' + name if name in ('git', 'dotnet', 'javac') else None,
                    env={}, is_file=lambda p: False)
    assert r['git']['installed']
    assert r['git']['path'] == '/tools/git'
    assert r['dotnet']['installed']
    assert r['java']['installed']
    assert not r['gh']['installed']


def test_inno_fallback():
    env = {'ProgramFiles(x86)': 'C:/Program Files (x86)'}
    r = check_tools(which=lambda name: None, env=env,
                    is_file=lambda p: str(p).replace('\\', '/').endswith('Inno Setup 6/ISCC.exe'))
    assert r['iscc']['installed']
    assert 'Inno Setup 6' in r['iscc']['path']


def test_read_only_report():
    r = check_tools(which=lambda name: None, env={}, is_file=lambda p: False)
    report = format_report(r)
    assert 'kurulum başlatılmadı' in report
    assert 'garanti etmez' in report


def test_dotnet_host_is_not_mistaken_for_sdk(tmp_path):
    host = tmp_path / 'dotnet.exe'
    host.write_bytes(b'host')
    r = check_tools(which=lambda name: str(host) if name == 'dotnet' else None,
                    env={}, is_file=lambda p: p.is_file())
    assert r['dotnet']['installed']
    assert not r['dotnet_sdk']['installed']


def test_dotnet_sdk_is_detected_from_installed_sdk_directory(tmp_path):
    host = tmp_path / 'dotnet.exe'
    host.write_bytes(b'host')
    (tmp_path / 'sdk' / '8.0.408').mkdir(parents=True)
    r = check_tools(which=lambda name: str(host) if name == 'dotnet' else None,
                    env={}, is_file=lambda p: p.is_file())
    assert r['dotnet_sdk']['installed']
    assert r['dotnet_sdk']['versions'] == ['8.0.408']


def test_every_user_approved_install_package_has_a_read_only_status_entry():
    from tool_install import PACKAGES
    status = check_tools(which=lambda name: None, env={}, is_file=lambda path: False)
    assert set(PACKAGES) <= set(status)


def test_wix_v3_pair_is_reported_as_available_installer_tool():
    found = {'candle.exe': 'C:/WiX/bin/candle.exe', 'light.exe': 'C:/WiX/bin/light.exe'}
    status = check_tools(which=lambda name: found.get(name), env={}, is_file=lambda path: True)
    assert status['candle']['installed'] is True
    assert status['light']['installed'] is True
    assert status['wix']['installed'] is True
    assert status['wix']['detail'] == 'WiX v3 candle/light pair'
