"""Apply shared Inno Setup UI defaults to a *separate* working script.

Preserves application-specific AppId, install scope, paths and custom Pascal code.
Never edits the source installer, guesses identities or compiles/publishes.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import re
from pathlib import Path

class OverlayError(ValueError):
    pass


def _section(text, name):
    match = re.search(r'^\[' + re.escape(name) + r'\][ \t]*$', text, re.M | re.I)
    if not match:
        return ''
    rest = text[match.end():]
    end = re.search(r'^\[[A-Za-z]+\][ \t]*$', rest, re.M)
    return rest[:end.start()] if end else rest


def _append_section(text, name, entries):
    pattern = re.compile(r'^(\[' + re.escape(name) + r'\][ \t]*\n)', re.I | re.M)
    if pattern.search(text):
        return pattern.sub(lambda m: m.group(1) + entries, text, count=1)
    return text.rstrip() + '\n\n[' + name + ']\n' + entries


def apply_standard(source, destination, *, publisher=None):
    source, destination = Path(source), Path(destination)
    if source.is_symlink() or not source.is_file() or source.suffix.lower() != '.iss':
        raise OverlayError('Geçerli yerel Inno tarifi gerekli')
    if destination.exists() or destination.is_symlink():
        raise OverlayError('Çalışma kopyasının üzerine yazılmaz')
    if source.resolve() == destination.resolve():
        raise OverlayError('Kaynak dosya değiştirilemez')
    original = source.read_text(encoding='utf-8-sig')
    text = original.replace('\r\n', '\n')
    setup = _section(text, 'Setup')
    ids = re.findall(r'^\s*AppId\s*=\s*(\S.*?)\s*$', setup, re.I | re.M)
    if len(ids) != 1 or not ids[0].strip():
        raise OverlayError('Tek bir kalıcı AppId doğrulanamadı')
    if not _section(text, 'Files') or not _section(text, 'Icons'):
        raise OverlayError('Mevcut Files/Icons tarifi eksik; otomatik geçiş güvenli değil')
    if re.search(r'^\s*#include\b', text, re.M | re.I):
        raise OverlayError('Dış include kullanan tarif ayrıca incelenmeli')
    # Publisher is applied only if explicitly approved by a repository profile.
    # Never infer a publisher from EXE name, installer filename or signed identity.
    if publisher is not None:
        from publisher_profiles import validate_publisher
        publisher = validate_publisher(publisher)
        for key in ('AppPublisher', 'VersionInfoCompany'):
            pattern = re.compile(r'^(\s*' + key + r'\s*=)[^\n]*$', re.I | re.M)
            section_match = re.search(r'^\[Setup\]\s*$', text, re.I | re.M)
            section_end = re.search(r'^\[[A-Za-z]+\]\s*$', text[section_match.end():], re.M)
            stop = section_match.end() + section_end.start() if section_end else len(text)
            body = text[section_match.end():stop]
            if pattern.search(body):
                body = pattern.sub(lambda m: m.group(1) + publisher, body)
            else:
                body = '\n' + key + '=' + publisher + body
            text = text[:section_match.end()] + body + text[stop:]
    # MediAsist already implements an optional desktop shortcut on the Finished page.
    # Do not duplicate its checkbox or CreateShellLink behaviour. Other custom
    # Pascal wizard scripts remain blocked until separately reviewed.
    code = _section(text, 'Code')
    custom_wizard = bool(code and re.search(r'\b(InitializeWizard|CurPageChanged|NextButtonClick)\b', code, re.I))
    mediasist_shortcut = (
        custom_wizard and ids[0].strip() == '{{56a9ea1b-5e25-4c9b-acf3-b576dda217d8}'
        and re.search(r'\bDesktopShortcutCheck\s*:=\s*TNewCheckBox\.Create\(WizardForm\)', code, re.I)
        and re.search(r'DesktopShortcutCheck\.Checked\s*:=\s*False', code, re.I)
        and re.search(r'\bCreateShellLink\s*\(', code, re.I)
        and r'{autodesktop}\MediAsist.lnk' in code
        and r'{app}\MediAsist.exe' in code
        and re.search(r'\bCurStepChanged\b', code)
    )
    if custom_wizard and not mediasist_shortcut:
        raise OverlayError('Özel Inno sihirbaz kodu mevcut; elle uyumluluk incelemesi gerekli')
    # Set language selection only, retain all other [Setup] values.
    for key, value in [('ShowLanguageDialog', 'yes'), ('UsePreviousLanguage', 'yes')]:
        pattern = re.compile(r'^(\s*' + key + r'\s*=\s*)[^\n]*$', re.M | re.I)
        if pattern.search(_section(text, 'Setup')):
            # Scope replacements to Setup section, not Pascal code/comments elsewhere.
            match = re.search(r'^\[Setup\]\s*$', text, re.I | re.M)
            end = re.search(r'^\[[A-Za-z]+\]\s*$', text[match.end():], re.M)
            stop = match.end() + end.start() if end else len(text)
            head, body, tail = text[:match.end()], text[match.end():stop], text[stop:]
            body = pattern.sub(lambda m: m.group(1) + value, body)
            text = head + body + tail
        else:
            text = _append_section(text, 'Setup', f'{key}={value}\n')
    languages = _section(text, 'Languages')
    if 'Turkish.isl' not in languages:
        text = _append_section(text, 'Languages', 'Name: "turkish"; MessagesFile: "compiler:Languages\\Turkish.isl"\n')
    languages = _section(text, 'Languages')
    if 'Default.isl' not in languages:
        text = _append_section(text, 'Languages', 'Name: "english"; MessagesFile: "compiler:Default.isl"\n')
    messages = _section(text, 'CustomMessages')
    if not re.search(r'^\s*turkish\.DesktopShortcut\s*=', messages, re.M | re.I):
        text = _append_section(text, 'CustomMessages', 'turkish.DesktopShortcut=Masaüstü kısayolu oluştur\n')
    messages = _section(text, 'CustomMessages')
    if not re.search(r'^\s*english\.DesktopShortcut\s*=', messages, re.M | re.I):
        text = _append_section(text, 'CustomMessages', 'english.DesktopShortcut=Create a desktop shortcut\n')
    if mediasist_shortcut:
        # Existing custom shortcut and its checkbox are already optional.
        # Do not create a conflicting [Tasks] checkbox or [Icons] entry.
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open('x', encoding='utf-8') as f:
            f.write(text)
        return {'source': str(source), 'working_copy': str(destination), 'app_id': ids[0],
                'source_unchanged': True, 'existing_custom_desktop_shortcut': True,
                'requires_windows_compile_and_upgrade_test': True}
    tasks = _section(text, 'Tasks')
    icons = _section(text, 'Icons')
    if re.search(r'^\s*Name:\s*"?desktopicon"?\s*;', tasks, re.I | re.M):
        # Avoid rewriting pre-existing task semantics; ensure it is optional.
        pattern = re.compile(r'^(\s*Name:\s*"?desktopicon"?\s*;[^\n]*)$', re.I | re.M)
        def change(m):
            line = m.group(1)
            if re.search(r'\bFlags\s*:', line, re.I):
                if not re.search(r'\bunchecked\b', line, re.I):
                    line += ' unchecked' if not re.search(r';\s*\w+:', line.split('Flags:',1)[-1]) else ''
            else:
                line += '; Flags: unchecked'
            return line
        match = re.search(r'^\[Tasks\]\s*$', text, re.I | re.M)
        end = re.search(r'^\[[A-Za-z]+\]\s*$', text[match.end():], re.M)
        stop = match.end() + end.start() if end else len(text)
        text = text[:match.end()] + pattern.sub(change, text[match.end():stop]) + text[stop:]
    else:
        text = _append_section(text, 'Tasks', 'Name: "desktopicon"; Description: "{cm:DesktopShortcut}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked\n')
    icons = _section(text, 'Icons')
    if not re.search(r'^\s*Name:\s*"?\{autodesktop\}[^\n]*Tasks:\s*"?desktopicon\b', icons, re.I | re.M):
        # Only derive the executable from an existing non-desktop shortcut; never assume exe name.
        match = re.search(r'^\s*Name:\s*"\{(?:autoprograms|group)\}([^"\n]+)"\s*;\s*Filename:\s*"([^"\n]+)"([^\n]*)$', icons, re.I | re.M)
        if not match or ('{app}' not in match.group(2) or not match.group(2).lower().endswith('.exe')):
            raise OverlayError('Masaüstü simgesi için güvenilir EXE kısayolu bulunamadı')
        label, executable = match.group(1), match.group(2)
        text = _append_section(text, 'Icons', f'Name: "{{autodesktop}}\\{label}"; Filename: "{executable}"; Tasks: desktopicon\n')
    # Existing setup icon is intentionally retained, never replaced by a guessed path.
    if len(re.findall(r'^\s*AppId\s*=\s*(\S.*?)\s*$', _section(text, 'Setup'), re.I | re.M)) != 1:
        raise OverlayError('AppId bütünlüğü bozuldu')
    if re.search(r'^\s*AppId\s*=\s*(.*)$', _section(text,'Setup'), re.I | re.M).group(1).strip() != ids[0].strip():
        raise OverlayError('AppId değiştirilmemeli')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open('x', encoding='utf-8') as f:
        f.write(text)
    return {'source': str(source), 'working_copy': str(destination), 'app_id': ids[0],
            'source_unchanged': True, 'requires_windows_compile_and_upgrade_test': True}


def main(argv=None):
    p = argparse.ArgumentParser(description='Mevcut Inno Setup tarifine güvenli standart çalışma kopyası hazırla')
    p.add_argument('--source', required=True)
    p.add_argument('--output', required=True)
    a = p.parse_args(argv)
    try:
        result = apply_standard(a.source, a.output)
    except (OverlayError, OSError, UnicodeError) as exc:
        p.exit(1, str(exc) + '\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
