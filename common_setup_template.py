"""Shared Inno Setup 6 template for Windows desktop installers.

Generates an opt-in recipe; does not modify upstream repositories or publish.
"""
from pathlib import Path
import re


class SetupTemplateError(ValueError):
    pass


def generate_setup(app_name: str, version: str, exe_name: str, *, icon_path='app.ico', publisher='', include_tree=False, per_user=False) -> str:
    for value in (app_name, exe_name, icon_path, publisher):
        if not isinstance(value, str) or any(c in value for c in '\r\n\x00"{}'):
            raise SetupTemplateError('Geçersiz kurulum alanı')
    if not re.fullmatch(r'[^\W_][\w .()+-]{0,90}', app_name, re.UNICODE):
        raise SetupTemplateError('Geçersiz uygulama adı')
    if not re.fullmatch(r'\d+\.\d+(?:\.\d+){0,2}', version):
        raise SetupTemplateError('Geçersiz sürüm')
    if not re.fullmatch(r'[\w .()+-]+\.exe', exe_name, re.UNICODE):
        raise SetupTemplateError('Geçersiz EXE adı')
    if not icon_path.lower().endswith('.ico') or '..' in Path(icon_path).parts or Path(icon_path).is_absolute():
        raise SetupTemplateError('Uygulama simgesi yerel ICO dosyası olmalı')
    file_rule = (r'Source: "dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs'
                 if include_tree else
                 r'Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion')
    # Inno Setup's English and Turkish translation files are part of Inno 6.
    privileges = 'PrivilegesRequired=lowest\n' if per_user else ''
    return f'''#define AppName "{app_name}"
#define AppVersion "{version}"
#define AppExe "{exe_name}"

[Setup]
AppId={app_name}
AppName={{#AppName}}
AppVersion={{#AppVersion}}
AppVerName={{#AppName}} {{#AppVersion}}
AppPublisher={publisher}
{privileges}DefaultDirName={{autopf}}\\{{#AppName}}
DefaultGroupName={{#AppName}}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile={icon_path}
UninstallDisplayIcon={{app}}\\{{#AppExe}}
WizardStyle=modern
UsePreviousLanguage=yes
ShowLanguageDialog=yes
OutputBaseFilename={{#AppName}}-{{#AppVersion}}-Setup-x64
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "tr"; MessagesFile: "compiler:Languages\\Turkish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{{cm:CreateDesktopIcon}}"; GroupDescription: "{{cm:AdditionalIcons}}"; Flags: unchecked

[Files]
{file_rule}

[Icons]
Name: "{{group}}\\{{#AppName}}"; Filename: "{{app}}\\{{#AppExe}}"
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
