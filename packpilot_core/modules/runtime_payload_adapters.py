"""Technology-specific, non-executing runtime payload checks.

This validates source resources and produced build directories, not installability.
Never follow filesystem links or treat a checksum as launch-test evidence.
"""
from __future__ import annotations
import json
import os
from pathlib import Path

RESOURCE_DIRS = ('assets', 'resources', 'templates', 'static', 'public', 'translations', 'locales')
MAX_RESOURCE_FILES = 20000

class RuntimePayloadError(ValueError):
    pass


def copy_runtime_payload(source, destination, *, cancelled=None):
    """Copy a compiled tree without source filters; verify every delivered file."""
    import shutil
    from candidate_validation import _files_in, _digest
    from local_source_prepare import _path_has_link_component
    source, destination = Path(source), Path(destination)
    if _path_has_link_component(source) or _path_has_link_component(destination):
        raise RuntimePayloadError('Çalışma zamanı yolu bağlantı içeremez.')
    if destination.exists() or destination.resolve().is_relative_to(source.resolve()):
        raise RuntimePayloadError('Yeni ve kaynak dışında çalışma zamanı hedefi gerekli.')
    def check():
        if cancelled and cancelled():
            raise InterruptedError('Çalışma zamanı kopyalaması durduruldu.')
    files = _files_in(source)
    inventory = {}
    for path in files:
        check()
        inventory[path.relative_to(source)] = _digest(path)
    check()
    destination.mkdir()
    for current, dirs, names in os.walk(source, followlinks=False):
        check()
        for name in dirs:
            (destination / (Path(current)/name).relative_to(source)).mkdir(parents=True, exist_ok=True)
    for relative, digest in inventory.items():
        check()
        original, target = source/relative, destination/relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, target)
        if _digest(target) != digest or _digest(original) != digest:
            raise RuntimePayloadError('Çalışma zamanı aktarımında dosya değişti: ' + relative.as_posix())
    check()
    if {p.relative_to(source) for p in _files_in(source)} != set(inventory):
        raise RuntimePayloadError('Çalışma zamanı dosya listesi aktarım sırasında değişti.')
    if {p.relative_to(destination) for p in _files_in(destination)} != set(inventory):
        raise RuntimePayloadError('Kurulum çalışma zamanı dosyaları eksik veya fazla.')
    return destination


def _safe_dir(root: Path, relative: str, *, runtime=False) -> Path:
    if (not relative or '\\' in relative or ':' in relative or
            any(part in ('', '.', '..') for part in relative.split('/'))):
        raise RuntimePayloadError('Geçersiz kaynak yolu: ' + relative)
    current = root
    for component in relative.split('/'):
        current = current / component
        if current.is_symlink() or (hasattr(current, 'is_junction') and current.is_junction()):
            raise RuntimePayloadError('Kaynak bağlantı/junction içeriyor: ' + relative)
    if not current.is_dir() or not current.resolve().is_relative_to(root.resolve()):
        raise RuntimePayloadError('Kaynak dizini güvenli değil: ' + relative)
    count = 0
    for parent, dirs, files in os.walk(current, followlinks=False):
        for name in dirs + files:
            item = Path(parent) / name
            if item.is_symlink() or (hasattr(item, 'is_junction') and item.is_junction()):
                raise RuntimePayloadError('Kaynak içeriğinde bağlantı var: ' + relative)
            count += 1
            if not runtime and count > MAX_RESOURCE_FILES:
                raise RuntimePayloadError('Kaynak içerik sınırı aşıldı: ' + relative)
    return current


def python_resources(source):
    """Return safe PyInstaller --add-data directories. No source code executes."""
    source = Path(source).resolve()
    return [(str(_safe_dir(source, name)), name) for name in RESOURCE_DIRS
            if (source / name).exists()]


def _regular(path):
    return path.is_file() and not path.is_symlink() and not (
        hasattr(path, 'is_junction') and path.is_junction()) and path.stat().st_size > 0


def verify_runtime_payload(root, technology, *, source=None):
    """Post-build directory evidence. Never grants publishing or installation approval."""
    root = Path(root)
    if not root.is_dir() or root.is_symlink() or (hasattr(root, 'is_junction') and root.is_junction()):
        raise RuntimePayloadError('Güvenli derleme çıktı klasörü gerekli.')
    technology = technology.lower()
    checks = []
    required_frameworks = []
    if technology == 'dotnet':
        exes = [p for p in root.glob('*.exe') if _regular(p)]
        if len(exes) != 1:
            raise RuntimePayloadError('.NET publish çıktısında tek bir ana EXE bulunmalı.')
        stem = exes[0].stem
        if not _regular(root / (stem + '.dll')):
            raise RuntimePayloadError('.NET ana uygulama DLL dosyası eksik.')
        cfg = root / (stem + '.runtimeconfig.json')
        if not _regular(cfg):
            raise RuntimePayloadError('.NET runtimeconfig.json eksik.')
        try:
            runtime = json.loads(cfg.read_text(encoding='utf-8'))
        except (OSError, ValueError, UnicodeError) as exc:
            raise RuntimePayloadError('.NET runtimeconfig.json geçersiz.') from exc
        if not isinstance(runtime, dict) or not isinstance(runtime.get('runtimeOptions'), dict):
            raise RuntimePayloadError('.NET runtime yapılandırması geçersiz.')
        options = runtime['runtimeOptions']
        required_frameworks = options.get('frameworks', [])
        if not isinstance(required_frameworks, list):
            raise RuntimePayloadError('.NET gerekli framework listesi geçersiz.')
        if options.get('framework'):
            required_frameworks = [*required_frameworks, options['framework']]
        if not isinstance(required_frameworks, list) or any(
                not isinstance(item, dict) or not isinstance(item.get('name'), str)
                or not isinstance(item.get('version'), str) for item in required_frameworks):
            raise RuntimePayloadError('.NET gerekli framework listesi geçersiz.')
        if not ((root / (stem + '.deps.json')).is_file() or (root / 'hostfxr.dll').is_file()):
            raise RuntimePayloadError('.NET deps.json veya self-contained hostfxr.dll eksik.')
        checks.append('dotnet-runtime-manifest-present')
    elif technology == 'node':
        if not any(path.suffix.casefold() in {'.js', '.mjs', '.cjs', '.html'} and _regular(path)
                   for path in root.rglob('*')):
            raise RuntimePayloadError('Node/web çıktısında boş olmayan bir JS veya HTML dosyası bulunamadı.')
        checks.append('node-web-output-present')
    elif technology == 'nextjs':
        names = {p.name for p in root.iterdir() if not p.is_symlink()}
        if root.name == '.next':
            if not _regular(root / 'BUILD_ID'):
                raise RuntimePayloadError('Next.js BUILD_ID bulunamadı.')
            if not ((root / 'server').is_dir() or (root / 'standalone').is_dir()):
                raise RuntimePayloadError('Next.js sunucu çıktısı yok (server/standalone).')
            if not (root / 'static').is_dir():
                raise RuntimePayloadError('Next.js statik çıktı eksik (.next/static).')
            checks.append('nextjs-build-and-static-present')
        elif not ((root / 'index.html').is_file() or (root / 'server.js').is_file()):
            raise RuntimePayloadError('Next.js export/standalone giriş dosyası bulunamadı.')
        else:
            checks.append('nextjs-entry-present')
        # Never equate a Next.js build with a Windows installer.
    elif technology == 'electron':
        installers = [p for p in root.rglob('*.exe') if '-unpacked' not in p.as_posix().lower()]
        if len(installers) != 1:
            raise RuntimePayloadError('Electron için tek bir installer EXE belirlenemedi.')
        checks.append('electron-installer-present')
        # Resources within a compiled installer cannot be certified from the EXE filename.
        checks.append('installer-internal-resources-not-inspected')
    elif technology == 'python':
        raise RuntimePayloadError('Python tek EXE için dizin incelemesi yerine açılış smoke testi gereklidir.')
    else:
        raise RuntimePayloadError('Bu teknoloji için çalışma bileşeni adaptörü yok.')
    return {'schema': 1, 'technology': technology, 'checks': checks,
            'required_frameworks': required_frameworks,
            'installation_tested': False, 'launch_tested': False,
            'release_eligible': False}


def prepare_nextjs_standalone(source, next_output, destination):
    """Stage an actual Next.js standalone server with public and .next/static.

    Never modifies the source, and refuses symlink/junction trees. This is a
    server candidate (ZIP), not a Windows installation or launch guarantee.
    """
    import shutil
    source, next_output, destination = map(Path, (source, next_output, destination))
    standalone = next_output / 'standalone'
    if not standalone.is_dir():
        raise RuntimePayloadError('Next.js standalone çıktı klasörü yok.')
    _safe_dir(next_output, 'standalone', runtime=True)
    _safe_dir(next_output, 'static', runtime=True)
    if destination.exists():
        raise RuntimePayloadError('Next.js hedef çalışma klasörü önceden var.')
    shutil.copytree(standalone, destination)
    nested = destination / '.next'
    nested.mkdir(exist_ok=True)
    shutil.copytree(next_output / 'static', nested / 'static')
    if (source / 'public').exists():
        _safe_dir(source, 'public')
        shutil.copytree(source / 'public', destination / 'public')
    if not (destination / 'server.js').is_file():
        raise RuntimePayloadError('Next.js standalone server.js bulunamadı.')
    return destination
