"""Shared metadata and installer steps for generic Windows outputs."""
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import zipfile

from build_receipt import verify_windows_pe
from common_setup_template import write_setup
from tool_check import check_tools

VERSION = re.compile(r'[0-9]+(?:\.[0-9]+){1,3}(?:[-+][A-Za-z0-9][A-Za-z0-9.-]{0,62})?\Z')
FALLBACK_ICON = Path(__file__).resolve().parents[2] / 'assets' / 'packpilot.ico'


def version_numbers(version):
    """Return numeric Windows file version without changing the displayed release label."""
    core = version.split('-', 1)[0].split('+', 1)[0]
    components = [int(x) for x in core.split('.')]
    if len(components) not in (2, 3, 4) or any(x > 65535 for x in components):
        raise ValueError('Windows sayısal sürümü 0 ile 65535 arasında olmalı.')
    return tuple((components + [0] * 4)[:4])


def valid_version(version):
    return (isinstance(version, str) and len(version) <= 96
            and bool(VERSION.fullmatch(version))
            and all(int(x) <= 65535 for x in version.split('-', 1)[0].split('+', 1)[0].split('.')))


def resolve_version(source, explicit, *, git_root=None):
    candidates = [explicit] if explicit else []
    if not explicit:
        try:
            from rust_windows_adapter import declared_version
            from technology_detection import detect_project
            if detect_project(source)['primary'] == 'rust':
                rust_version = declared_version(source)
                if rust_version:
                    candidates.append(rust_version)
        except (OSError, ValueError, TypeError):
            pass
        from electron_project import inspect_project
        desktop = inspect_project(source)
        if desktop: candidates.append(desktop.get('version'))
    for filename in ('metadata/PACKAGE_INFO.json', 'PACKAGE_INFO.json', 'package.json', 'RELEASE-INFO.json'):
        path = source / filename
        if path.is_file() and path.stat().st_size <= 128 * 1024:
            try:
                candidates.append(json.loads(path.read_text(encoding='utf-8-sig')).get('version'))
            except (OSError, ValueError, AttributeError):
                pass
    for filename in ('metadata/VERSION.txt', 'VERSION.txt', 'VERSION'):
        path = source / filename
        if path.is_file() and path.stat().st_size <= 128 * 1024:
            try:
                candidates.append(path.read_text(encoding='utf-8-sig').strip())
            except (OSError, UnicodeError):
                pass
    pyproject = source / 'pyproject.toml'
    if pyproject.is_file():
        import tomllib
        try:
            data = tomllib.loads(pyproject.read_text(encoding='utf-8-sig'))
            candidates.append(data.get('project', {}).get('version'))
            candidates.append(data.get('tool', {}).get('poetry', {}).get('version'))
        except (ValueError, AttributeError):
            pass
    import xml.etree.ElementTree as ET
    for path in [*source.glob('*.csproj'), source / 'pom.xml']:
        if path.is_file():
            try:
                tree = ET.parse(path)
                if path.name == 'pom.xml':
                    nodes = list(tree.getroot())
                else:
                    nodes = tree.iter()
                candidates.extend(node.text.strip() for node in nodes
                                  if node.tag.rsplit('}', 1)[-1] in {'Version', 'version'} and node.text)
            except (OSError, ET.ParseError):
                pass
    cmake = source / 'CMakeLists.txt'
    if cmake.is_file():
        match = re.search(r'\bproject\s*\([^)]*\bVERSION\s+(\d+(?:\.\d+){1,3})',
                          cmake.read_text(encoding='utf-8-sig'), re.I)
        if match:
            candidates.append(match[1])
    for filename in ('build.gradle', 'build.gradle.kts'):
        path = source / filename
        if path.is_file():
            match = re.search(r'''(?m)^\s*version\s*=?\s*['"](\d+(?:\.\d+){1,3})['"]''',
                              path.read_text(encoding='utf-8-sig'))
            if match:
                candidates.append(match[1])
    for version in candidates[:1] if explicit else candidates:
        if valid_version(version):
            return version
    if explicit:
        raise ValueError('Sürümü örneğin 1.0.0, 1.2.3-beta.1 veya 2026.11.15 biçiminde girin.')
    if git_root is not None:
        try:
            tagged = subprocess.run(['git', '-C', str(git_root), 'describe', '--tags',
                                     '--exact-match', 'HEAD'], capture_output=True, text=True,
                                    timeout=10, check=False)
            value = tagged.stdout.strip().removeprefix('v')
            if (tagged.returncode == 0 and valid_version(value)):
                return value
        except (OSError, subprocess.SubprocessError):
            pass
    raise ValueError('Proje sürümü bulunamadı. Sürümü açıkça belirtin.')


def choose_icon(source, explicit):
    from local_source_prepare import _path_has_link_component
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_absolute():
            path = source / path
        if path.suffix.lower() not in {'.ico', '.png', '.svg'} or _path_has_link_component(path) or not path.is_file():
            raise ValueError('Geçerli bir ICO, PNG veya SVG simgesi seçin.')
        return path.absolute()
    from project_icon_discovery import local_icon
    return local_icon(source) or FALLBACK_ICON


def write_version_info(path, name, version, publisher, *, description=None, url=""):
    parts = version_numbers(version)
    values = {'CompanyName': publisher, 'FileDescription': description or name, 'Comments': url, 'FileVersion': version,
              'OriginalFilename': name + '.exe', 'ProductName': name, 'ProductVersion': version}
    entries = ', '.join(f'StringStruct({key!r}, {value!r})' for key, value in values.items())
    path.write_text(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={parts!r}, prodvers={parts!r}, "
        "mask=63, flags=0, OS=4, fileType=1, subtype=0, date=(0, 0)), "
        f"kids=[StringFileInfo([StringTable('040904B0', [{entries}])]), "
        "VarFileInfo([VarStruct('Translation', [1033, 1200])])])",
        encoding='utf-8')
    return path


def installer_compiler(mode):
    if mode == 'portable':
        return None
    compiler = check_tools()['iscc']['path']
    if not compiler and mode == 'setup':
        raise ValueError('Windows kurulum dosyası için Inno Setup gerekli. Gerekli Araçlar bölümünden kurun veya Taşınabilir paket seçin.')
    return compiler


def create_installer(work, executable, payload, name, version, publisher, icon, compiler, *, metadata=None, cancelled=None):
    source_label=(metadata or {}).get('source_technology','Windows uygulaması')
    print('PACKAGING_TECHNOLOGY='+json.dumps({'label':source_label,'packager':'Inno Setup'},ensure_ascii=False),flush=True)
    verify_windows_pe(executable)
    from packaging_contract import pe_architecture
    architecture = pe_architecture(executable)
    metadata = metadata or {}
    metadata['architecture'] = architecture
    metadata['format'] = 'setup'
    bundle = work / 'installer'
    bundle.mkdir()
    dist = bundle / 'dist'
    if payload:
        from runtime_payload_adapters import copy_runtime_payload
        copy_runtime_payload(payload, dist, cancelled=cancelled)
    else:
        dist.mkdir()
        shutil.copy2(executable, dist / executable.name)
    from windows_icon import extract_executable_icon, prepare_icon
    metadata = metadata or {}
    customization = metadata.get('package_customization') or {}
    icon_override = customization.get('icon')
    icon = icon_override or icon
    if not icon_override and Path(icon).resolve() == FALLBACK_ICON.resolve():
        icon = extract_executable_icon(executable, bundle / 'original-app.ico') or icon
    prepare_icon(icon, bundle / 'app.ico')
    license_name = None
    if metadata.get('license_file'):
        license_path = Path(metadata['license_file'])
        license_name = 'license' + license_path.suffix.lower()
        shutil.copy2(license_path, bundle / license_name)
        if metadata.get('license_sha256'):
            from build_receipt import sha256
            if sha256(bundle / license_name) != metadata['license_sha256']:
                raise ValueError('Lisans metni paketleme sırasında değişti; kurulum üretimi durduruldu.')
    from package_customization_rules import DEFAULTS, validate_settings
    customization = metadata.get('package_customization') or {}
    declared_data = metadata.get('uninstall_data_files')
    issues = validate_settings(customization, adapter='inno-payload' if declared_data else 'inno')
    if issues:
        raise ValueError('Kurulum yapılandırması: ' + '; '.join(issues))
    uninstall = customization.get('uninstall_data', 'recipe')
    preserve_files = list(metadata.get('preserve_files', [])) if payload else []
    if uninstall != 'recipe':
        declared_names = {name.casefold() for name in declared_data}
        preserve_files = [name for name in preserve_files if name.casefold() not in declared_names]
        if uninstall == 'keep':
            preserve_files.extend(declared_data)
    per_user = (customization.get('installation') == 'appdata'
                or (customization.get('installation') != 'program-files'
                    and metadata.get('install_scope') == 'current-user'))
    metadata['install_scope'] = 'current-user' if per_user else 'machine'
    wizard_logo = executable.name.casefold() == 'packpilot.exe'
    if wizard_logo:
        from windows_icon import write_wizard_bitmap
        artwork = bundle / 'app.ico' if icon_override else FALLBACK_ICON.with_name('packpilot-logo.png')
        write_wizard_bitmap(artwork, bundle / 'wizard-logo.bmp')
    script = write_setup(bundle / 'setup.iss', name, version, executable.name,
                         publisher=publisher, include_tree=bool(payload),
                         per_user=per_user, wizard_logo=wizard_logo,
                         app_id=metadata.get('app_id'), url=metadata.get('url', ''), architecture=architecture,
                         preserve_files=preserve_files,
                         description=metadata.get('description', name), license_file=license_name)
    from inno_package_customization import rewrite_generated_template, safe_setup_basename
    if customization:
        text, changes = rewrite_generated_template(script.read_text(encoding='utf-8'),
                                                   {key: value for key, value in customization.items() if key != 'uninstall_data'})
        if uninstall == 'remove':
            text += '\n[UninstallDelete]\n' + ''.join(
                'Type: files; Name: "{app}\\' + name + '"; Check: PackPilotPlainInstallDir\n'
                for name in declared_data)
            text += """
[Code]
function PackPilotFileAttributes(Name: String): Cardinal;
  external 'GetFileAttributesW@kernel32.dll stdcall';

function PackPilotPlainInstallDir(): Boolean;
var
  Folder, Parent: String;
  Attributes: Cardinal;
begin
  Result := False;
  Folder := ExpandConstant('{app}');
  while Folder <> '' do begin
    Attributes := PackPilotFileAttributes(Folder);
    if (Attributes = $FFFFFFFF) or ((Attributes and $400) <> 0) then Exit;
    Parent := ExtractFileDir(Folder);
    if Parent = Folder then Break;
    Folder := Parent;
  end;
  Result := True;
end;
"""
        if uninstall != 'recipe':
            changes['uninstall_data'] = uninstall
        if changes:
            script.write_text(text, encoding='utf-8')
        print('PACKAGE_CUSTOMIZATION_APPLIED=' + json.dumps(changes, ensure_ascii=False), flush=True)
    if metadata.get('approved_setup'):
        from approved_setup import bind_identity
        script.write_text(bind_identity(script.read_text(encoding='utf-8'), metadata['approved_setup']),
                          encoding='utf-8-sig')
    output = bundle / 'output'
    output.mkdir()
    print('Windows kurulum dosyası hazırlanıyor.', flush=True)
    from process_tree import run_owned_command
    from packaging_contract import emit_progress
    emit_progress('setup-build')
    filename = (safe_setup_basename(customization.get('setup_name',''), name, version, architecture)
                or f'{name}-{version}-Setup-{architecture}')
    run_owned_command([compiler, '/Q', '/O' + str(output), '/F' + filename, str(script)],
                      cwd=bundle, check=True, timeout=900, cancelled=cancelled)
    result = output / (filename + '.exe')
    verify_windows_pe(result)
    from packaging_contract import verify_pe_metadata
    verify_pe_metadata(result, {'publisher': publisher, 'version': version})
    from native_metadata import icon_matches
    if not icon_matches(result, bundle/'app.ico'):
        raise ValueError('Seçilen uygulama simgesi Setup içine doğru gömülmedi.')
    metadata['installer_preferences_applied'] = True
    print('SETUP_ICON_VERIFIED=Seçilen simgenin Setup katmanları doğrulandı.',flush=True)
    return result
