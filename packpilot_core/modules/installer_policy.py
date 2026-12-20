"""Pre-build Inno Setup policy for native Windows desktop installers.

This is an explicit guard, not an automatic edit of private upstream repositories.
"""
import re
from pathlib import Path


class InstallerPolicyError(ValueError):
    pass


SETTING = re.compile(r'^\s*([A-Za-z][\w]*)\s*=\s*(.*?)\s*$', re.I)
SECTION = re.compile(r'^\s*\[([^]]+)\]\s*$', re.I)


def validate_inno_setup(script, *, app_name=None, require_x64=True):
    """Reject installer recipes whose default location is not native Program Files.

    The install mode needs to be 64-bit for {autopf} to resolve to the native
    Program Files folder on x64 Windows; otherwise it can select (x86).
    """
    path = Path(script)
    if path.is_symlink() or not path.is_file():
        raise InstallerPolicyError('Inno Setup betiği bulunamadı veya bağlantı dosyası')
    raw = path.read_text(encoding='utf-8-sig')
    section = None
    setup = {}
    for line in raw.splitlines():
        trimmed = line.strip()
        if not trimmed or trimmed.startswith(';'):
            continue
        found = SECTION.match(line)
        if found:
            section = found.group(1).lower()
            continue
        found = SETTING.match(line) if section == 'setup' else None
        if found:
            key = found.group(1).lower()
            if key in setup:
                raise InstallerPolicyError('Tekrarlanan Inno Setup ayarı: ' + key)
            setup[key] = found.group(2).split(';', 1)[0].strip()
    target = setup.get('defaultdirname', '')
    if not re.fullmatch(r'\{autopf\}\\[^\\{}]+|\{autopf\}\\\{#AppName\}', target, flags=re.I):
        raise InstallerPolicyError('Varsayılan kurulum yolu {autopf}\\UygulamaAdı olmalı: ' + str(path))
    if app_name and '{#appname}' not in target.lower():
        actual = target.split('\\', 1)[1]
        if actual.casefold() != app_name.casefold():
            raise InstallerPolicyError('Kurulum klasörünün adı seçilen uygulamayla eşleşmiyor')
    if require_x64:
        mode = setup.get('architecturesinstallin64bitmode', '').lower()
        # x64compatible is supported in recent Inno Setup; x64 in Inno 6.
        if 'x64' not in mode and setup.get('setuparchitecture', '').lower() != 'x64':
            raise InstallerPolicyError('Program Files için 64-bit kurulum modu tanımlanmalı')
    if setup.get('disabledirpage', '').lower() in {'yes', 'true'}:
        raise InstallerPolicyError('Kullanıcının kurulum klasörünü değiştirme seçeneği kapatılamaz')
    return {'default_dir': target, 'x64': require_x64, 'user_can_change_directory': True}
