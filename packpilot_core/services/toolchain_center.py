"""System and SDK Toolchain Management Center.

Discovers installed SDKs/compilers, detects versions, verifies target
architectures (x86/x64/arm64), and runs bounded health probes rather than
assuming PATH presence guarantees a working compiler.
"""
from __future__ import annotations

from pathlib import Path
import re
import os
import tempfile
import shutil
import subprocess
from typing import Any

from packpilot_core.models import ToolchainProbe
from packpilot_core.services.webview2_runtime import check_webview2_runtime

TOOL_VERSION_COMMANDS: dict[str, tuple[str, ...]] = {
    'python': ('python', '--version'),
    'node': ('node', '--version'),
    'npm': ('npm.cmd', '--version'),
    'pnpm': ('pnpm.cmd', '--version'),
    'yarn': ('yarn.cmd', '--version'),
    'bun': ('bun', '--version'),
    'rustup': ('rustup', '--version'),
    'cargo': ('cargo', '--version'),
    'rustc': ('rustc', '--version'),
    'dotnet': ('dotnet', '--version'),
    'java': ('java', '-version'),
    'javac': ('javac', '-version'),
    'go': ('go', 'version'),
    'flutter': ('flutter', '--version'),
    'dart': ('dart', '--version'),
    'cmake': ('cmake', '--version'),
    'ninja': ('ninja', '--version'),
    'meson': ('meson', '--version'),
    'maven': ('mvn.cmd', '--version'),
    'gradle': ('gradle.bat', '--version'),
    'iscc': ('iscc', '/?'),
    'makensis': ('makensis', '-VERSION'),
    'wix': ('wix', '--version'),
    'candle': ('candle.exe', '-?'),
    'light': ('light.exe', '-?'),
    'msbuild': ('msbuild', '-version'),
    'git': ('git', '--version'),
    'gh': ('gh', '--version'),
    'signtool': ('signtool', '/?'),
}

_VERSION_RE = re.compile(r'(\d+\.\d+(?:\.\d+)?)')


def run_tool_command(path: str, args=(), *, timeout: int = 8, env=None, cwd=None):
    """Run a fixed-argument SDK version/probe command without a shell injection path.

    Windows batch wrappers are invoked through COMSPEC because CreateProcess does
    not execute .cmd/.bat files directly on every supported Windows/Python pair.
    Only PackPilot-owned, constant argument lists are accepted for that route.
    """
    path = str(Path(path).absolute())
    args = tuple(str(item) for item in args)
    if any(any(ord(char) < 32 for char in item) for item in (path, *args)):
        raise ValueError('Araç komutunda kontrol karakteri kullanılamaz.')
    suffix = Path(path).suffix.casefold()
    command = [path, *args]
    if os.name == 'nt' and suffix in {'.cmd', '.bat'}:
        # cmd.exe expands %...% even inside quotes. Refuse shell metacharacters
        # in arguments and resolve cmd.exe from the Windows system directory,
        # never from a caller-controlled COMSPEC value.
        if any(char in path for char in '"%!\r\n') or any(
                any(char in item for char in '&|<>^%!"\r\n') for item in args):
            raise ValueError('Batch SDK komutu güvenli komut satırı karakterleri içermiyor.')
        system_root = os.environ.get('SystemRoot', r'C:\Windows')
        comspec = str(Path(system_root) / 'System32' / 'cmd.exe')
        if not Path(comspec).is_file():
            comspec = shutil.which('cmd.exe') or comspec
        tail = subprocess.list2cmdline(list(args))
        command = [comspec, '/d', '/s', '/c', f'""{path}"{(" " + tail) if tail else ""}"']
    return subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True,
                          encoding='utf-8', errors='replace', timeout=timeout, check=False,
                          stdin=subprocess.DEVNULL, shell=False,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def probe_tool(tool: str, *, run_health_check: bool = True, timeout: int = 8) -> ToolchainProbe:
    """Inspect one tool's presence, version, and real execution health."""
    if tool == 'webview2':
        wv2 = check_webview2_runtime()
        return ToolchainProbe(
            tool='webview2',
            installed=bool(wv2['available']),
            path='Windows EdgeUpdate Registry' if wv2['available'] else None,
            version=wv2['version'],
            architectures=(),  # Registry presence does not prove per-architecture execution.
            health_checked=bool(wv2['checked']),
            healthy=bool(wv2['available']),
            detail=wv2['message'],
        )
    cmd = TOOL_VERSION_COMMANDS.get(tool)
    if not cmd:
        return ToolchainProbe(
            tool=tool, installed=False, path=None, version=None,
            architectures=(), health_checked=False, healthy=False,
            detail='Bilinmeyen araç tanımı.',
        )
    executable = cmd[0]
    if os.name != 'nt' and executable.endswith(('.cmd', '.bat')):
        executable = executable.rsplit('.', 1)[0]
    resolved = shutil.which(executable)
    if not resolved and tool == 'wix':
        candle = probe_tool('candle', run_health_check=run_health_check, timeout=timeout)
        light = probe_tool('light', run_health_check=run_health_check, timeout=timeout)
        if candle.installed and candle.healthy and light.installed and light.healthy:
            return ToolchainProbe('wix', True, candle.path, candle.version, (), True, True, 'wix-v3-candle-light')
    if not resolved:
        status_key = {'javac': 'java'}.get(tool, tool)
        try:
            from tool_check import check_tools
            resolved = check_tools().get(status_key, {}).get('path')
        except (OSError, ValueError, KeyError):
            resolved = None
    if not resolved:
        return ToolchainProbe(
            tool=tool, installed=False, path=None, version=None,
            architectures=(), health_checked=False, healthy=False,
            detail='PATH üzerinde bulunamadı.',
        )
    if not run_health_check:
        return ToolchainProbe(
            tool=tool, installed=True, path=resolved, version=None,
            architectures=(), health_checked=False, healthy=False,
            detail='Yalnız yol denetimi yapıldı (sağlık testi çalıştırılmadı).',
        )
    try:
        proc = run_tool_command(resolved, cmd[1:], timeout=timeout)
        combined = ((proc.stdout or '') + '\n' + (proc.stderr or '')).strip()
        match = _VERSION_RE.search(combined)
        version = match.group(1) if match else None
        healthy = proc.returncode == 0
        return ToolchainProbe(
            tool=tool, installed=True, path=resolved, version=version,
            architectures=(), health_checked=True, healthy=healthy,
            detail='Sürüm komutu: ' + (combined.splitlines()[0][:140] if combined else f'çıkış kodu {proc.returncode}') + '; hedef derleme/linker doğrulanmadı.',
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return ToolchainProbe(
            tool=tool, installed=True, path=resolved, version=None,
            architectures=(), health_checked=True, healthy=False,
            detail=f'Sağlık denetimi başarısız: {exc}',
        )


def probe_all_toolchains(tools: tuple[str, ...] | None = None, *, run_health_check: bool = True) -> list[ToolchainProbe]:
    selected = tools or (*TOOL_VERSION_COMMANDS.keys(), 'webview2')
    return [probe_tool(name, run_health_check=run_health_check) for name in selected]


def _is_windows():
    return os.name == 'nt'


def _probe_environment(root: Path) -> dict[str, str]:
    """Create an isolated environment for PackPilot-owned SDK smoke projects."""
    allowed = {'PATH', 'SYSTEMROOT', 'WINDIR', 'COMSPEC', 'PROGRAMFILES',
               'PROGRAMFILES(X86)', 'PROGRAMDATA', 'SYSTEMDRIVE', 'PATHEXT',
               'JAVA_HOME', 'DOTNET_ROOT', 'VCToolsInstallDir', 'WindowsSdkDir'}
    env = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    env.update(TEMP=str(root), TMP=str(root), HOME=str(root), USERPROFILE=str(root),
               APPDATA=str(root / 'appdata'), LOCALAPPDATA=str(root / 'localappdata'),
               DOTNET_CLI_HOME=str(root / 'dotnet-home'), DOTNET_CLI_TELEMETRY_OPTOUT='1',
               DOTNET_NOLOGO='1', DOTNET_GENERATE_ASPNET_CERTIFICATE='false',
               PUB_CACHE=str(root / 'pub-cache'), FLUTTER_SUPPRESS_ANALYTICS='true',
               GRADLE_USER_HOME=str(root / 'gradle-home'), MAVEN_OPTS='-Duser.home=' + str(root))
    return env


def _host_architecture() -> str:
    import platform
    value = platform.machine().casefold()
    return {'amd64': 'x64', 'x86_64': 'x64', 'x64': 'x64', 'i386': 'x86',
            'i686': 'x86', 'x86': 'x86', 'arm64': 'arm64', 'aarch64': 'arm64'}.get(value, 'unknown')


def _probe_java_build_tool(tool: str, path: str, arch: str) -> dict[str, Any]:
    """Exercise Maven/Gradle in a throwaway, dependency-free project."""
    result = dict(compatible=False, verified=False, tool=tool, architecture=arch,
                  output_architecture='any')
    try:
        with tempfile.TemporaryDirectory(prefix='pp-' + tool + '-probe-') as temporary:
            root = Path(temporary)
            env = _probe_environment(root)
            if tool == 'maven':
                pom = root / 'pom.xml'
                pom.write_text(
                    '<?xml version="1.0"?><project xmlns="http://maven.apache.org/POM/4.0.0" '
                    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
                    'xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 https://maven.apache.org/xsd/maven-4.0.0.xsd">'
                    '<modelVersion>4.0.0</modelVersion><groupId>local.packpilot</groupId>'
                    '<artifactId>sdk-probe</artifactId><version>1.0.0</version><packaging>pom</packaging></project>',
                    encoding='utf-8')
                args, timeout = ('-o', '-B', '-f', str(pom), 'validate'), 90
            else:
                (root / 'settings.gradle').write_text("rootProject.name = 'packpilot-sdk-probe'\n", encoding='utf-8')
                (root / 'build.gradle').write_text(
                    "tasks.register('packpilotProbe') { doLast { file('probe.ok').text = 'ok' } }\n",
                    encoding='utf-8')
                args, timeout = ('--offline', '--no-daemon', '--console=plain', '-p', str(root), 'packpilotProbe'), 120
            proc = run_tool_command(path, args, timeout=timeout, env=env, cwd=root)
            marker = root / 'probe.ok'
            passed = proc.returncode == 0 and (tool == 'maven' or (marker.is_file() and marker.read_text() == 'ok'))
            if passed:
                return {**result, 'compatible': True, 'verified': True,
                        'detail': tool.title() + ' PackPilot tarafından oluşturulan çevrimdışı smoke projesini çalıştırdı; Java Windows EXE mimarisi kanıtı değildir.'}
            return {**result, 'reason': tool.title() + ' çevrimdışı smoke projesi başarısız oldu; ağdan bağımlılık indirilmedi.'}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return {**result, 'reason': f'{tool.title()} smoke testi doğrulanamadı: {exc}'}


def _probe_cmake_or_meson(tool: str, path: str, arch: str) -> dict[str, Any]:
    result = dict(compatible=False, verified=False, tool=tool, architecture=arch)
    if not _is_windows():
        return {**result, 'reason': 'Windows PE/linker kabulü Windows üzerinde çalıştırılmalıdır.'}
    if arch != _host_architecture():
        return {**result, 'reason': 'Bu prob yalnız ana makine mimarisini doğrular; çapraz derleyici/SDK seçimi ayrıca gerekir.'}
    try:
        from packpilot_core.modules.windows_pe_structure import validate_pe_structure
        with tempfile.TemporaryDirectory(prefix='pp-' + tool + '-probe-') as temporary:
            root = Path(temporary)
            source = root / 'src'
            source.mkdir()
            (source / 'main.c').write_text('int main(void) { return 0; }\n', encoding='ascii')
            env = _probe_environment(root)
            build = root / 'build'
            if tool == 'cmake':
                (source / 'CMakeLists.txt').write_text(
                    'cmake_minimum_required(VERSION 3.16)\nproject(PackPilotProbe C)\nadd_executable(probe main.c)\n',
                    encoding='ascii')
                configure = run_tool_command(path, ('-S', str(source), '-B', str(build), '-DCMAKE_BUILD_TYPE=Release'),
                                             timeout=90, env=env, cwd=root)
                if configure.returncode != 0:
                    return {**result, 'reason': 'CMake geçici C projesini yapılandıramadı.'}
                compiled = run_tool_command(path, ('--build', str(build), '--config', 'Release', '--parallel', '2'),
                                            timeout=120, env=env, cwd=root)
            else:
                (source / 'meson.build').write_text(
                    "project('packpilot-probe', 'c', default_options: ['buildtype=release'])\nexecutable('probe', 'main.c')\n",
                    encoding='ascii')
                configure = run_tool_command(path, ('setup', str(build), str(source), '--buildtype=release'),
                                             timeout=90, env=env, cwd=root)
                if configure.returncode != 0:
                    return {**result, 'reason': 'Meson geçici C projesini yapılandıramadı.'}
                compiled = run_tool_command(path, ('compile', '-C', str(build), '-j', '2'),
                                            timeout=120, env=env, cwd=root)
            if compiled.returncode != 0:
                return {**result, 'reason': tool.title() + ' gerçek C derleme/linker probu başarısız.'}
            candidates = list(build.rglob('probe.exe'))
            if len(candidates) != 1:
                return {**result, 'reason': 'Smoke derlemesi tek bir PE EXE üretmedi.'}
            observed = validate_pe_structure(candidates[0])
            return {**result, 'compatible': observed == arch, 'verified': True,
                    'observed_architecture': observed,
                    'detail': tool.title() + ' geçici C projesini gerçek Windows PE olarak derledi ve bağladı.'}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return {**result, 'reason': f'{tool.title()} hedef derleme probu doğrulanamadı: {exc}'}


def _probe_flutter(path: str, arch: str) -> dict[str, Any]:
    result = dict(compatible=False, verified=False, tool='flutter', architecture=arch)
    if not _is_windows():
        return {**result, 'reason': 'Flutter Windows masaüstü derleme kabulü Windows gerektirir.'}
    if arch != 'x64':
        return {**result, 'reason': 'Bu Flutter probu yalnız Windows x64 masaüstü çıktısını doğrular.'}
    try:
        from packpilot_core.modules.windows_pe_structure import validate_pe_structure
        with tempfile.TemporaryDirectory(prefix='pp-flutter-probe-') as temporary:
            root = Path(temporary)
            env = _probe_environment(root)
            project = root / 'probe'
            created = run_tool_command(path, ('create', '--no-pub', '--platforms=windows', str(project)),
                                       timeout=120, env=env, cwd=root)
            if created.returncode != 0:
                return {**result, 'reason': 'Flutter geçici Windows projesini oluşturamadı.'}
            built = run_tool_command(path, ('build', 'windows', '--release', '--no-pub'),
                                     timeout=300, env=env, cwd=project)
            if built.returncode != 0:
                return {**result, 'reason': 'Flutter Windows release derlemesi başarısız.'}
            candidates = [item for item in (project / 'build' / 'windows').rglob('*.exe')
                          if item.is_file() and item.stat().st_size > 1024]
            if not candidates:
                return {**result, 'reason': 'Flutter smoke derlemesi EXE üretmedi.'}
            observed = validate_pe_structure(candidates[0])
            return {**result, 'compatible': observed == arch, 'verified': True,
                    'observed_architecture': observed,
                    'detail': 'Flutter Windows x64 release smoke projesi PE çıktısı üretti.'}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return {**result, 'reason': f'Flutter Windows smoke testi doğrulanamadı: {exc}'}


def _probe_dart(path: str, arch: str) -> dict[str, Any]:
    result = dict(compatible=False, verified=False, tool='dart', architecture=arch)
    if not _is_windows():
        return {**result, 'reason': 'Dart EXE mimari probu Windows üzerinde çalıştırılmalıdır.'}
    if arch != _host_architecture():
        return {**result, 'reason': 'Dart compile exe bu probda yalnız ana makine mimarisini doğrular.'}
    try:
        from packpilot_core.modules.windows_pe_structure import validate_pe_structure
        with tempfile.TemporaryDirectory(prefix='pp-dart-probe-') as temporary:
            root = Path(temporary)
            source, output = root / 'main.dart', root / 'probe.exe'
            source.write_text('void main() {}\n', encoding='ascii')
            proc = run_tool_command(path, ('compile', 'exe', str(source), '-o', str(output)),
                                    timeout=90, env=_probe_environment(root), cwd=root)
            if proc.returncode == 0 and output.is_file():
                observed = validate_pe_structure(output)
                return {**result, 'compatible': observed == arch, 'verified': True,
                        'observed_architecture': observed, 'detail': 'Dart küçük programı Windows PE EXE olarak derlendi.'}
            return {**result, 'reason': 'Dart EXE derleme probu başarısız.'}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return {**result, 'reason': f'Dart EXE probu doğrulanamadı: {exc}'}


def _probe_wix_v3(candle_path: str, light_path: str, arch: str) -> dict[str, Any]:
    result = dict(compatible=False, verified=False, tool='wix', architecture=arch, output_architecture='installer')
    if not _is_windows():
        return {**result, 'reason': 'WiX Windows MSI derleme kabulü Windows gerektirir.'}
    try:
        with tempfile.TemporaryDirectory(prefix='pp-wix-v3-probe-') as temporary:
            root = Path(temporary)
            source = root / 'probe.wxs'
            obj = root / 'probe.wixobj'
            output = root / 'probe.msi'
            source.write_text(
                '<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi"><Product Id="*" Name="PackPilotProbe" '
                'Language="1033" Version="1.0.0" Manufacturer="PackPilot" '
                'UpgradeCode="A4C8B8C0-0D4B-4C6B-9F7A-7DCA1D5C7E91"><Package InstallerVersion="200" '
                'Compressed="yes" InstallScope="perUser"/><MediaTemplate/><Feature Id="Main" Title="Main" Level="1"/>'
                '</Product></Wix>', encoding='utf-8')
            env = _probe_environment(root)
            compiled = run_tool_command(candle_path, ('-nologo', '-out', str(obj), str(source)),
                                        timeout=90, env=env, cwd=root)
            if compiled.returncode != 0 or not obj.is_file():
                return {**result, 'reason': 'WiX v3 candle.exe kaynak tarifini derleyemedi.'}
            linked = run_tool_command(light_path, ('-nologo', '-out', str(output), str(obj)),
                                      timeout=90, env=env, cwd=root)
            if linked.returncode != 0 or not output.is_file() or output.stat().st_size < 128:
                return {**result, 'reason': 'WiX v3 light.exe geçerli MSI üretemedi.'}
            with output.open('rb') as stream:
                if stream.read(8) != bytes.fromhex('d0cf11e0a1b11ae1'):
                    return {**result, 'reason': 'WiX v3 çıktısı geçerli MSI OLE bileşik dosyası değil.'}
            return {**result, 'compatible': True, 'verified': True,
                    'detail': 'WiX v3 candle/light yerel WXS tarifini MSI olarak derledi; uygulama EXE mimarisini kanıtlamaz.'}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return {**result, 'reason': f'WiX v3 smoke testi doğrulanamadı: {exc}'}


def _probe_installer_compiler(tool: str, path: str, arch: str) -> dict[str, Any]:
    """Compile a minimal local installer; this verifies the packager, not app arch."""
    result = dict(compatible=False, verified=False, tool=tool, architecture=arch, output_architecture='installer')
    if not _is_windows():
        return {**result, 'reason': 'Windows kurulum derleyicisi kabulü Windows gerektirir.'}
    try:
        with tempfile.TemporaryDirectory(prefix='pp-' + tool + '-probe-') as temporary:
            root = Path(temporary)
            output = root / 'out'
            output.mkdir()
            env = _probe_environment(root)
            if tool == 'iscc':
                script = root / 'probe.iss'
                script.write_text('[Setup]\nAppId={{A4C8B8C0-0D4B-4C6B-9F7A-7DCA1D5C7E91}\nAppName=PackPilot SDK Probe\n'
                                  'AppVersion=1.0.0\nDefaultDirName={autopf}\\PackPilotProbe\n'
                                  f'OutputDir={output}\nOutputBaseFilename=PackPilotProbe\nPrivilegesRequired=lowest\n',
                                  encoding='utf-8')
                args, expected = ('/Qp', str(script)), output / 'PackPilotProbe.exe'
            elif tool == 'makensis':
                script = root / 'probe.nsi'
                script.write_text(f'OutFile "{output / "PackPilotProbe.exe"}"\nSilentInstall silent\nSection\nSectionEnd\n',
                                  encoding='utf-8')
                args, expected = ('/V1', str(script)), output / 'PackPilotProbe.exe'
            else:
                script = root / 'probe.wxs'
                script.write_text('<Wix xmlns="http://wixtoolset.org/schemas/v4/wxs"><Package Name="PackPilotProbe" '
                    'Manufacturer="PackPilot" Version="1.0.0" UpgradeCode="A4C8B8C0-0D4B-4C6B-9F7A-7DCA1D5C7E91">'
                    '<MediaTemplate /></Package></Wix>', encoding='utf-8')
                args, expected = ('build', str(script), '-o', str(output / 'PackPilotProbe.msi')), output / 'PackPilotProbe.msi'
            proc = run_tool_command(path, args, timeout=120, env=env, cwd=root)
            if proc.returncode != 0 or not expected.is_file() or expected.stat().st_size < 128:
                return {**result, 'reason': tool + ' minimal kurulum derleyicisi çıktı üretmedi.'}
            if expected.suffix.casefold() == '.exe':
                from packpilot_core.modules.windows_pe_structure import validate_pe_structure
                validate_pe_structure(expected)
            else:
                with expected.open('rb') as stream:
                    if stream.read(8) != bytes.fromhex('d0cf11e0a1b11ae1'):
                        return {**result, 'reason': 'WiX çıktısı geçerli MSI OLE bileşik dosyası değil.'}
            return {**result, 'compatible': True, 'verified': True,
                    'detail': tool + ' PackPilot tarafından oluşturulan yerel kurulum tarifini derledi; uygulama EXE mimarisini kanıtlamaz.'}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return {**result, 'reason': f'{tool} kurulum derleyicisi doğrulanamadı: {exc}'}


def _probe_msvc_target(arch: str) -> dict[str, Any]:
    """Try one inventoried MSVC/SDK pair in an isolated temporary directory.

    No project code, vcvars script, download or global environment mutation.
    Compiler presence is not success: require a structurally valid target PE.
    """
    from windows_toolchain_inventory import inspect_windows_toolchain
    from packpilot_core.modules.path_safety import reject_reparse_path
    from packpilot_core.modules.windows_pe_structure import validate_pe_structure
    result = dict(compatible=False, verified=False, tool='msvc', architecture=arch)
    if not _is_windows():
        return {**result, 'reason': 'MSVC hedef sağlık testi Windows gerektirir.'}
    inventory = inspect_windows_toolchain(arch)
    compilers = sorted(inventory['msvc_candidates'], key=lambda x: tuple(map(int, x['version'].split('.'))), reverse=True)
    sdks = sorted(inventory['sdk_candidates'], key=lambda x: tuple(map(int, x['version'].split('.'))), reverse=True)
    if not compilers or not sdks:
        return {**result, 'reason': 'Eksiksiz MSVC ve Windows SDK dosya envanteri bulunamadı.'}
    # A bounded single candidate probe. Selection does not imply compatibility;
    # the exact pair is disclosed, and an unsuccessful pair is not approved.
    import sysconfig
    host_arch = sysconfig.get_platform().split('-')[-1].lower()
    preferred_host = {'amd64':'Hostx64', 'x86_64':'Hostx64', 'arm64':'Hostarm64', 'aarch64':'Hostarm64'}.get(host_arch, 'Hostx86')
    compiler = next((c for c in compilers if c['host'] == preferred_host), compilers[0])
    sdk = sdks[0]
    result.update(msvc_version=compiler['version'], sdk_version=sdk['version'], host=compiler['host'])
    try:
        binary = reject_reparse_path(Path(compiler['path']).absolute())
        vc = binary.parents[2]
        sdk_root = reject_reparse_path(Path(sdk['path']).absolute())
        inc = sdk_root / 'Include' / sdk['version']
        lib = sdk_root / 'Lib' / sdk['version']
        include = [vc / 'include', inc / 'ucrt', inc / 'shared', inc / 'um']
        libraries = [vc / 'lib' / arch, lib / 'ucrt' / arch, lib / 'um' / arch]
        for directory in [*include, *libraries]:
            if not reject_reparse_path(directory).is_dir():
                raise ValueError('Araç zinciri klasörü eksik.')
        cl = reject_reparse_path(binary / 'cl.exe')
        reject_reparse_path(binary / 'link.exe')
        with tempfile.TemporaryDirectory(prefix='pp-msvc-probe-') as temporary:
            root = Path(temporary)
            source, output = root / 'probe.c', root / 'probe.exe'
            source.write_text('#include <windows.h>\nint main(void) { return GetCurrentProcessId() == 0; }\n', encoding='ascii')
            env = {k: v for k, v in os.environ.items() if k.upper() not in {'CL', '_CL_', 'LINK', '_LINK_', 'INCLUDE', 'LIB', 'LIBPATH', 'PATH', 'TMP', 'TEMP'}}
            system = Path(os.environ['SystemRoot'])
            env.update(INCLUDE=os.pathsep.join(map(str, include)), LIB=os.pathsep.join(map(str, libraries)),
                       PATH=os.pathsep.join(map(str, [binary, system / 'System32', system])),
                       TMP=str(root), TEMP=str(root))
            proc = subprocess.run([str(cl), '/nologo', '/MT', str(source), '/Fe:' + str(output), '/link', 'kernel32.lib'],
                                  cwd=root, env=env, capture_output=True, text=True, timeout=90, check=False)
            if proc.returncode == 0 and output.is_file():
                observed = validate_pe_structure(output)
                return {**result, 'compatible': observed == arch, 'verified': True,
                        'observed_architecture': observed,
                        'detail': 'Seçilen MSVC ve SDK ile hedef PE derleme/linker doğrulandı; uygulama kabul testi değildir.'}
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        pass
    return {**result, 'reason': 'Seçilen MSVC/SDK çifti hedef derleme/linker doğrulamasından geçemedi.'}


def check_architecture_compatibility(tool: str, target_arch: str) -> dict[str, Any]:
    """Verify whether target architecture (x86/x64/arm64) is supported for a tool."""
    arch = target_arch.casefold()
    if arch not in {'x86', 'x64', 'arm64'}:
        return {'compatible': False, 'reason': 'Desteklenmeyen mimari: ' + target_arch}
    if tool == 'msvc':
        return _probe_msvc_target(arch)
    probe = probe_tool(tool, run_health_check=True)
    if not probe.installed or not probe.healthy:
        return {'compatible': False, 'verified': False, 'tool': tool, 'architecture': arch,
                'reason': f'{tool} kurulu değil veya sağlıklı çalışmıyor.'}
    if tool in {'maven', 'gradle'} and probe.path:
        return _probe_java_build_tool(tool, probe.path, arch)
    if tool in {'cmake', 'meson'} and probe.path:
        return _probe_cmake_or_meson(tool, probe.path, arch)
    if tool == 'flutter' and probe.path:
        return _probe_flutter(probe.path, arch)
    if tool == 'dart' and probe.path:
        return _probe_dart(probe.path, arch)
    if tool == 'wix' and probe.detail == 'wix-v3-candle-light':
        light = probe_tool('light')
        if light.installed and light.healthy and probe.path:
            return _probe_wix_v3(probe.path, light.path, arch)
        return {'compatible': False, 'verified': False, 'tool': tool, 'architecture': arch,
                'reason': 'WiX v3 candle/light araç çiftinin ikisi birden doğrulanamadı.'}
    if tool in {'iscc', 'makensis', 'wix'} and probe.path:
        return _probe_installer_compiler(tool, probe.path, arch)
    if tool == 'ninja':
        return {'compatible': False, 'verified': False, 'tool': tool, 'architecture': arch,
                'reason': 'Ninja tek başına derleyici/linker değildir; CMake veya Meson ile birlikte doğrulanmalıdır.'}
    # A version invocation is not evidence of a working target compiler/linker.
    if tool == 'node' and probe.path:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith('NODE_')}
        try:
            proc = subprocess.run([probe.path, '-p', 'process.arch'], env=env,
                                  capture_output=True, text=True, timeout=8, check=False)
            observed = {'ia32': 'x86', 'x64': 'x64', 'arm64': 'arm64'}.get(proc.stdout.strip())
            if proc.returncode == 0 and observed:
                return dict(compatible=observed == arch, verified=True, architecture=arch,
                            observed_architecture=observed, tool=tool,
                            detail='Node.js çalışma zamanı doğrulandı. Electron paketlemesi ayrıca sınanmalıdır.')
        except (OSError, subprocess.SubprocessError):
            pass
    if tool == 'dotnet' and probe.path and probe.version and _is_windows():
        from packpilot_core.modules.windows_pe_structure import validate_pe_structure
        try:
            major = int(probe.version.split('.')[0])
            if major < 6:
                raise ValueError('SDK')
            with tempfile.TemporaryDirectory(prefix='pp-net-') as work:
                root = Path(work)
                env = {k: v for k, v in os.environ.items() if k.upper() in
                       {'SYSTEMROOT','PATH','COMSPEC','WINDIR','PROGRAMFILES','PROGRAMFILES(X86)'}}
                env.update(DOTNET_CLI_HOME=work, TEMP=work, TMP=work, USERPROFILE=work,
                           DOTNET_GENERATE_ASPNET_CERTIFICATE='false', DOTNET_NOLOGO='1',
                           APPDATA=work, LOCALAPPDATA=work, PROGRAMDATA=work, HOME=work,
                           NUGET_PACKAGES=str(root / 'packages'), DOTNET_CLI_TELEMETRY_OPTOUT='1',
                           DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='true')
                (root / 'NuGet.Config').write_text('<configuration><packageSources><clear/></packageSources></configuration>')
                (root / 'Program.cs').write_text('System.Console.WriteLine(1);')
                project = root / 'Probe.csproj'
                project.write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>'
                    f'<TargetFramework>net{major}.0</TargetFramework><RuntimeIdentifier>win-{arch}</RuntimeIdentifier>'
                    '<OutputType>Exe</OutputType><SelfContained>false</SelfContained><UseAppHost>true</UseAppHost>'
                    '<NuGetAudit>false</NuGetAudit><ImportDirectoryBuildProps>false</ImportDirectoryBuildProps>'
                    '</PropertyGroup></Project>')
                proc = subprocess.run([probe.path, 'build', str(project), '-o', str(root / 'out'),
                    '--configfile', str(root / 'NuGet.Config'), '--disable-build-servers',
                    '-p:ImportDirectoryBuildProps=false', '-p:ImportDirectoryBuildTargets=false',
                    '-p:ImportDirectoryPackagesProps=false'], env=env, cwd=root, timeout=90,
                    capture_output=True, check=False)
                if proc.returncode == 0:
                    observed = validate_pe_structure(root / 'out' / 'Probe.exe')
                    return dict(compatible=observed == arch, verified=True, tool=tool, architecture=arch,
                                observed_architecture=observed, detail='Çevrimdışı SDK derlemesi ve PE mimarisi doğrulandı.')
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    # Python is an interpreter, so validate the executable's actual architecture
    # with a small runtime probe, not the architecture of PackPilot itself.
    if tool == 'python' and probe.path:
        try:
            result = subprocess.run([probe.path, '-I', '-c',
                'import struct,platform; print(str(struct.calcsize("P")*8)+":"+platform.machine().lower())'],
                capture_output=True, text=True, timeout=8, check=False)
            if result.returncode == 0:
                observed = {'32:x86': 'x86', '32:i386': 'x86', '32:i686': 'x86',
                            '64:amd64': 'x64', '64:x86_64': 'x64',
                            '64:arm64': 'arm64', '64:aarch64': 'arm64'}.get(result.stdout.strip())
                if observed:
                    return dict(compatible=observed == arch, verified=True, tool=tool,
                                architecture=arch, observed_architecture=observed,
                                detail='Python yorumlayıcı mimarisi doğrulandı; Windows paketleme testi değildir.')
        except (OSError, subprocess.SubprocessError):
            pass
    if tool in {'rustc', 'cargo', 'go'} and probe.path:
        # Compile a tiny, PackPilot-owned program. No Cargo project, dependencies,
        # rustup installation, or target downloads are permitted by this probe.
        compiler = shutil.which('rustc') if tool == 'cargo' else probe.path
        if compiler:
            try:
                from packpilot_core.modules.windows_pe_structure import validate_pe_structure
                with tempfile.TemporaryDirectory(prefix='pp-toolchain-probe-') as temporary:
                    root = Path(temporary)
                    output = root / 'probe.exe'
                    env = dict(os.environ)
                    if tool == 'go':
                        source = root / 'probe.go'
                        source.write_text('package main\nfunc main() {}\n', encoding='utf-8')
                        env.update(GOOS='windows', GOARCH={'x86': '386', 'x64': 'amd64', 'arm64': 'arm64'}[arch],
                                   CGO_ENABLED='0', GO111MODULE='off', GOPROXY='off', GOTOOLCHAIN='local', GOWORK='off', GOFLAGS='')
                        command = [compiler, 'build', '-o', str(output), str(source)]
                    else:
                        source = root / 'probe.rs'
                        source.write_text('fn main() {}\n', encoding='utf-8')
                        target = {'x86': 'i686', 'x64': 'x86_64', 'arm64': 'aarch64'}[arch] + '-pc-windows-msvc'
                        command = [compiler, '--target', target, str(source), '-o', str(output)]
                    proc = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=90, check=False)
                    if proc.returncode == 0 and output.is_file():
                        observed = validate_pe_structure(output)
                        return dict(compatible=observed == arch, verified=True, tool=tool,
                                    architecture=arch, observed_architecture=observed,
                                    detail='Bağımsız küçük hedef PE derleme ve linker doğrulandı; uygulama kabul testi değildir.')
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
    if tool == 'javac' and probe.path:
        try:
            with tempfile.TemporaryDirectory(prefix='pp-javac-probe-') as work:
                source = Path(work) / 'Probe.java'
                source.write_text('public class Probe { public static void main(String[] a) {} }\n', encoding='ascii')
                proc = subprocess.run([probe.path, '-d', work, str(source)], cwd=work,
                                      capture_output=True, text=True, timeout=60, check=False)
                if proc.returncode == 0 and (Path(work) / 'Probe.class').is_file():
                    return dict(compatible=True, verified=True, tool=tool, architecture=arch,
                                detail='JDK küçük bir sınıfı derledi; Java bayt kodu mimariden bağımsızdır, Windows paketleme kabulü değildir.')
        except (OSError, subprocess.SubprocessError):
            pass
    if tool == 'cmake' and probe.path:
        try:
            proc = subprocess.run([probe.path, '-E', 'capabilities'], capture_output=True, text=True, timeout=20, check=False)
            import json as _json
            caps = _json.loads(proc.stdout) if proc.returncode == 0 else {}
            generators = [g.get('name') for g in caps.get('generators', []) if isinstance(g, dict)]
            if generators:
                return dict(compatible=False, verified=False, tool=tool, architecture=arch,
                            generators=generators[:20],
                            reason='CMake çalışıyor ve üreteçleri okundu; hedef derleyici/linker ayrıca MSVC probuyla doğrulanmalı.')
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return dict(compatible=False, verified=False, tool=tool, architecture=arch,
                reason='Hedef mimari için gerçek derleme/linker sağlık kanıtı yok.')
