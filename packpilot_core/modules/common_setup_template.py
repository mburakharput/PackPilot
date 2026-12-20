"""Shared Inno Setup 6 template for Windows desktop installers.

Generates an opt-in recipe; does not modify upstream repositories or publish.
"""
from pathlib import Path
import re


class SetupTemplateError(ValueError):
    pass


def generate_setup(app_name: str, version: str, exe_name: str, *, icon_path='app.ico', publisher='', include_tree=False, per_user=False, app_id=None, url='', architecture='x64', preserve_files=(), description=None, license_file=None, wizard_logo=False) -> str:
    app_id = app_id or app_name
    description = description or app_name
    if architecture not in {'x64', 'x86', 'arm64'}:
        raise SetupTemplateError('Geçersiz mimari')
    arch_rules = {'x64': 'x64compatible', 'x86': 'x86compatible', 'arm64': 'arm64'}
    architecture_rule = arch_rules[architecture]
    mode64 = '' if architecture == 'x86' else f'ArchitecturesInstallIn64BitMode={architecture_rule}\n'
    for value in (app_name, exe_name, icon_path, publisher, app_id, url, description):
        if not isinstance(value, str) or any(c in value for c in '\r\n\x00"{}'):
            raise SetupTemplateError('Geçersiz kurulum alanı')
    if not re.fullmatch(r'[^\W_][\w .()+-]{0,90}', app_name, re.UNICODE):
        raise SetupTemplateError('Geçersiz uygulama adı')
    from generic_windows_setup import valid_version, version_numbers
    if not valid_version(version):
        raise SetupTemplateError('Geçersiz sürüm')
    numeric_version = '.'.join(map(str, version_numbers(version)))
    if not re.fullmatch(r'[\w .()+-]+\.exe', exe_name, re.UNICODE):
        raise SetupTemplateError('Geçersiz EXE adı')
    if not icon_path.lower().endswith('.ico') or '..' in Path(icon_path).parts or Path(icon_path).is_absolute():
        raise SetupTemplateError('Uygulama simgesi yerel ICO dosyası olmalı')
    file_rule = (r'Source: "dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs'
                 if include_tree else
                 r'Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion')
    if preserve_files:
        if not include_tree or not isinstance(preserve_files, (list, tuple)):
            raise SetupTemplateError('Korunacak dosyalar yalnız ağaç tesliminde tanımlanabilir')
        for relative in preserve_files:
            if (not isinstance(relative, str) or not relative or Path(relative).is_absolute()
                    or Path(relative).anchor or any(c in relative for c in ':"{}\r\n\x00*?,;')
                    or '..' in Path(relative).parts or '/' in relative):
                raise SetupTemplateError('Geçersiz korunacak dosya yolu')
            if relative.casefold() == exe_name.casefold() or relative.lower().endswith(('.exe', '.dll')):
                raise SetupTemplateError('Çalıştırılabilir dosyalar yükseltmeden dışlanamaz')
        excludes = ','.join(preserve_files)
        file_rule = (r'Source: "dist\*"; DestDir: "{app}"; Excludes: "' + excludes
                     + r'"; Flags: ignoreversion recursesubdirs createallsubdirs')
        for relative in preserve_files:
            parent = str(Path(relative).parent)
            dest = '{app}' + ('\\' + parent if parent != '.' else '')
            file_rule += ('\nSource: "dist\\' + relative + '"; DestDir: "' + dest
                          + '"; Flags: onlyifdoesntexist uninsneveruninstall skipifsourcedoesntexist')
    # Inno Setup's English and Turkish translation files are part of Inno 6.
    privileges = 'PrivilegesRequired=lowest\nPrivilegesRequiredOverridesAllowed=dialog\n' if per_user else 'PrivilegesRequired=admin\n'
    if license_file not in (None, 'license.txt', 'license.rtf'):
        raise SetupTemplateError('Lisans dosyası güvenli kurulum çalışma alanında olmalı')
    license_rule = f'LicenseFile={license_file}\n' if license_file else ''
    wizard_rule = 'WizardImageFile=wizard-logo.bmp\n' if wizard_logo else ''
    return f'''#define AppName "{app_name}"
#define AppVersion "{version}"
#define AppExe "{exe_name}"

[Setup]
AppId={app_id}
AppName={{#AppName}}
AppVersion={{#AppVersion}}
AppVerName={{#AppName}} {{#AppVersion}}
AppPublisher={publisher}
AppPublisherURL={url}
AppSupportURL={url}
VersionInfoCompany={publisher}
VersionInfoVersion={numeric_version}
VersionInfoDescription={description}
{privileges}DefaultDirName={{autopf}}\\{{#AppName}}
DefaultGroupName={{#AppName}}
ArchitecturesAllowed={architecture_rule}
{mode64}UsePreviousAppDir=yes
UsePreviousTasks=yes
UsePreviousPrivileges=yes
Uninstallable=yes
UninstallDisplayName={{#AppName}}
SetupIconFile={icon_path}
{license_rule}UninstallDisplayIcon={{app}}\\{{#AppExe}}
{wizard_rule}WizardStyle=modern
UsePreviousLanguage=yes
ShowLanguageDialog=yes
OutputBaseFilename={{#AppName}}-{{#AppVersion}}-Setup-{architecture}
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "tr"; MessagesFile: "compiler:Languages\\Turkish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
tr.CreateStartMenuShortcut=Başlat menüsü kısayolu oluşturulsun
en.CreateStartMenuShortcut=Create a Start menu shortcut

[Tasks]
Name: "startmenuicon"; Description: "{{cm:CreateStartMenuShortcut}}"; GroupDescription: "{{cm:AdditionalIcons}}"
Name: "desktopicon"; Description: "{{cm:CreateDesktopIcon}}"; GroupDescription: "{{cm:AdditionalIcons}}"; Flags: unchecked

[Files]
{file_rule}

[Icons]
Name: "{{group}}\\{{#AppName}}"; Filename: "{{app}}\\{{#AppExe}}"; Tasks: startmenuicon
Name: "{{autodesktop}}\\{{#AppName}}"; Filename: "{{app}}\\{{#AppExe}}"; Tasks: desktopicon

[Run]
Filename: "{{app}}\\{{#AppExe}}"; Description: "{{cm:LaunchProgram,{{#AppName}}}}"; Flags: nowait postinstall skipifsilent
'''


def write_setup(path, *args, **kwargs):
    target = Path(path)
    if target.exists() or target.is_symlink():
        raise SetupTemplateError('Mevcut Inno betiğinin üzerine yazılmaz')
    content = generate_setup(*args, **kwargs)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('x', encoding='utf-8') as f:
        f.write(content)
    return target
