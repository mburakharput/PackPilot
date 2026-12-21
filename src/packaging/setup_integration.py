"""Conservative per-project Inno Setup integration audit and proposed recipes.

Never changes an upstream installer automatically: AppId continuity is critical.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
from path_safety import resolve_existing
import argparse
import json
import re
from pathlib import Path
from project_registry import registry_path
from project_registry import load
from common_setup_template import generate_setup, SetupTemplateError

# Inspect a supplied source independently of any preinstalled app catalog.
# The actual selected application is validated by the invoking workflow.
_SETTING = re.compile(r'^\s*(AppId|AppName|AppVersion|DefaultDirName|SetupIconFile|ShowLanguageDialog)\s*=\s*(.*?)\s*$', re.I | re.M)


def _section(content, name):
    """Return only the selected Inno section (other sections cannot satisfy it)."""
    match = re.search(r'^\[' + re.escape(name) + r'\]\s*$', content, re.I | re.M)
    if not match:
        return ''
    tail = content[match.end():]
    next_section = re.search(r'^\[[A-Za-z]+\]\s*$', tail, re.M)
    return tail[:next_section.start()] if next_section else tail


def _optional_desktop(content):
    tasks = _section(content, 'Tasks')
    icons = _section(content, 'Icons')
    task = re.search(r'^\s*Name:\s*"?desktopicon"?\s*;[^\n]*Flags:\s*[^\n]*\bunchecked\b', tasks, re.I | re.M)
    link = re.search(r'^\s*Name:\s*"?\{autodesktop\}[^\n]*Tasks:\s*"?desktopicon\b', icons, re.I | re.M)
    return bool(task and link)


def _files_include_exe(content):
    """Both single EXE and recursive PyInstaller dist trees package an EXE."""
    files = _section(content, 'Files')
    return bool(re.search(r'^\s*Source:\s*"[^"\n]+(?:\.exe|\\\*)"\s*;', files, re.I | re.M))


def inspect(source, app):
    """Read-only inspection; never follow directory symlinks outside source."""
    if not isinstance(app, str) or not re.fullmatch(r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*', app):
        raise ValueError('Uygulama kimliği geçersiz')
    root = resolve_existing(Path(source))
    if not root.is_dir():
        raise ValueError('Kaynak klasörü gerekli')
    scripts = []
    for entry in root.rglob('*.iss'):
        if entry.is_symlink() or not entry.is_file() or not entry.resolve().is_relative_to(root):
            continue
        if len(entry.relative_to(root).parts) > 6:
            continue
        content = entry.read_text(encoding='utf-8-sig', errors='replace')
        fields = {k.lower(): v for k, v in _SETTING.findall(content)}
        scripts.append({'path': str(entry.relative_to(root)), 'app_id': fields.get('appid'),
                        'app_name': fields.get('appname'), 'app_version': fields.get('appversion'),
                        'setup_icon': fields.get('setupiconfile'),
                        'standard_directory': fields.get('defaultdirname', '').lower().startswith('{autopf}\\'),
                        'language_choice': fields.get('showlanguagedialog', '').lower() == 'yes',
                        'turkish': 'Turkish.isl' in content,
                        'english': 'Default.isl' in content,
                        'desktop_optional': _optional_desktop(content),
                        'has_exe_file_rule': _files_include_exe(content)})
    scripts.sort(key=lambda x: x['path'])
    issues = []
    if not scripts:
        issues.append('Inno betiği bulunamadı; mevcut uygulama kimliği ve EXE yolu doğrulanmalı')
    if len(scripts) > 1:
        issues.append('Birden çok Inno betiği: etkin kurulum tarifi belirsiz')
    for script in scripts:
        if not script['app_id']:
            issues.append(script['path'] + ': kalıcı AppId tespit edilemedi')
        for field in ('standard_directory', 'language_choice', 'turkish', 'english', 'desktop_optional', 'setup_icon', 'has_exe_file_rule'):
            if not script[field]:
                issues.append(script['path'] + ': eksik veya doğrulanamayan ' + field)
    return {'application': next((p['name'] for p in load(registry_path()) if p['id'] == app), app),
            'slug': app, 'source': str(root), 'scripts': scripts, 'ready_for_automatic_replacement': False,
            'issues': issues, 'migration_requires_review': True}


def propose_new(source, target, app, version, exe_name, *, icon_path='app.ico', publisher='', app_id=None):
    """Make *new*, separate draft; preserve user-supplied existing stable AppId."""
    audit = inspect(source, app)
    if audit['scripts'] and len(audit['scripts']) != 1:
        raise SetupTemplateError('Birden fazla mevcut Inno tarifi var; taslak oluşturulmadı')
    found = audit['scripts'][0]['app_id'] if audit['scripts'] else None
    if found:
        if app_id and app_id != found:
            raise SetupTemplateError('Mevcut AppId değiştirilemez')
        app_id = found
    if not app_id:
        raise SetupTemplateError('Mevcut veya yeni kalıcı AppId açıkça verilmelidir')
    if any(c in app_id for c in '\r\n\x00"') or not re.fullmatch(r'\{?[A-Za-z0-9_{}.+-]{6,150}\}?', app_id):
        raise SetupTemplateError('Geçersiz AppId')
    name = audit['application']
    text = generate_setup(name, version, exe_name, icon_path=icon_path, publisher=publisher)
    # Shared template now emits a literal AppId; preserve stable upstream IDs.
    text = re.sub(r'(?m)^AppId=[^\r\n]*$', lambda _: 'AppId=' + app_id, text, count=1)
    target = Path(target)
    if target.exists() or target.is_symlink():
        raise SetupTemplateError('Mevcut dosyanın üzerine yazılmaz')
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('x', encoding='utf-8') as fp:
        fp.write(text)
    return {'draft': str(target), 'app_id': app_id, 'source_modified': False,
            'review_required': True, 'warning': 'EXE dosyası, simge, AppId ve yükseltme davranışı Windows üzerinde doğrulanmalı'}


def main(argv=None):
    parser = argparse.ArgumentParser(description='Windows Setup kaynak denetimi ve güvenli taslak')
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--app', required=True)
    parser.add_argument('--draft', type=Path)
    parser.add_argument('--version')
    parser.add_argument('--exe')
    parser.add_argument('--app-id')
    parser.add_argument('--icon', default='app.ico')
    args = parser.parse_args(argv)
    try:
        if args.draft:
            if not args.version or not args.exe:
                parser.error('Taslak için sürüm ve EXE adı zorunludur')
            result = propose_new(args.source, args.draft, args.app, args.version, args.exe,
                                 icon_path=args.icon, app_id=args.app_id)
        else:
            result = inspect(args.source, args.app)
    except (ValueError, OSError) as error:
        parser.exit(1, str(error) + '\n')
    print(json.dumps(result, indent=2, ensure_ascii=False))

if __name__ == '__main__':
    main()
