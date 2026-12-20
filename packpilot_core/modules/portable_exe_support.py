"""Shared, technology-neutral portable executable support for PackPilot.

Centralizes portable output classification (single-file EXE vs executable with
dependencies vs portable application folder), preview metadata, WebView2 runtime
detection, and fail-closed portable directory/file staging with SHA-256
verification.

Never deletes required DLLs, plugins, resources, or runtime files to fabricate
a single-file EXE, and never marks a portable executable as a Setup installer
or release-eligible update asset.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import unicodedata

from packpilot_core.modules.build_receipt import sha256, verify_windows_pe
from local_source_prepare import _path_has_link_component
from packpilot_core.modules.path_safety import reject_reparse_path

OUTPUT_KIND_SINGLE_EXE = 'single-file-exe'
OUTPUT_KIND_EXECUTABLE_WITH_DEPS = 'executable-with-dependencies'
OUTPUT_KIND_PORTABLE_FOLDER = 'portable-app-folder'

OUTPUT_KIND_LABELS = {
    OUTPUT_KIND_SINGLE_EXE: 'Tek dosya EXE',
    OUTPUT_KIND_EXECUTABLE_WITH_DEPS: 'Bağımlılıklarıyla çalıştırılabilir uygulama',
    OUTPUT_KIND_PORTABLE_FOLDER: 'Taşınabilir uygulama klasörü',
}

# Portable EXE mode never creates installers or patches.
PORTABLE_SKIPPED_SETUP_NOTE = (
    'Seçilen üretim yöntemi (Yalnızca Çalıştırılabilir EXE - Portable) gereği '
    'Inno Setup / MSI / NSIS kurulum paketi uygulanmadı.'
)
PORTABLE_SKIPPED_PATCH_NOTE = (
    'Seçilen üretim yöntemi (Yalnızca Çalıştırılabilir EXE - Portable) gereği '
    'delta yama (ZIP) veya yama EXE uygulanmadı.'
)
PORTABLE_SKIPPED_RELEASE_NOTE = (
    'Seçilen üretim yöntemi (Yalnızca Çalıştırılabilir EXE - Portable) yerel '
    'çalıştırılabilir çıktı içindir; GitHub yayını otomatik tetiklenmedi.'
)


def output_kind_label(kind: str) -> str:
    return OUTPUT_KIND_LABELS.get(kind, OUTPUT_KIND_LABELS[OUTPUT_KIND_PORTABLE_FOLDER])


def distribution_inventory(root: Path) -> list[dict]:
    """Hash every distribution file; source-tree exclusion rules do not apply."""
    root = reject_reparse_path(Path(root).absolute())
    if not root.is_dir():
        raise ValueError('Dağıtım klasörü bulunamadı.')
    rows, seen = [], set()
    def fail(error):
        raise error
    for folder, dirs, files in os.walk(root, followlinks=False, onerror=fail):
        for name in sorted(dirs + files):
            path = reject_reparse_path(Path(folder) / name)
            rel = path.relative_to(root).as_posix()
            parts = rel.split('/')
            for part in parts:
                if (not part or part[-1] in ' .' or any(ord(c) < 32 or c in '<>:"\\|?*' for c in part)
                        or re.fullmatch(r'(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])', part.split('.')[0].rstrip(' '), re.I)):
                    raise ValueError('Dağıtım dosya adı Windows için güvenli değil: ' + rel)
            normalized = unicodedata.normalize('NFKC', rel).casefold()
            if normalized in seen:
                raise ValueError('Dağıtım dosya yolu çakışması: ' + rel)
            seen.add(normalized)
            before = path.stat()
            if stat.S_ISDIR(before.st_mode):
                continue
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                raise ValueError('Dağıtım girdisi normal, tek bağlantılı dosya değil: ' + rel)
            from packpilot_core.storage import open_stable_regular
            digest_state = hashlib.sha256()
            with open_stable_regular(path) as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    digest_state.update(chunk)
            digest = digest_state.hexdigest()
            after = reject_reparse_path(path).stat()
            if (before.st_dev, before.st_size, before.st_mtime_ns, before.st_ino, before.st_nlink) != (after.st_dev, after.st_size, after.st_mtime_ns, after.st_ino, after.st_nlink):
                raise ValueError('Dağıtım dosyası inceleme sırasında değişti: ' + rel)
            rows.append({'path': rel, 'size': after.st_size, 'sha256': digest})
    return sorted(rows, key=lambda row: row['path'])


def inventory_digest(inventory: list[dict]) -> str:
    return hashlib.sha256(json.dumps(inventory, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def verify_portable_distribution(root: Path, executable: Path, proof: dict) -> list[dict]:
    """Reopen full payload, including DLLs and nested files, against a receipt."""
    root = reject_reparse_path(Path(root).absolute())
    executable = reject_reparse_path(Path(executable).absolute())
    if not executable.is_relative_to(root) or executable.suffix.casefold() != '.exe':
        raise ValueError('Taşınabilir EXE dağıtım klasörü dışında.')
    if not isinstance(proof, dict):
        raise ValueError('Taşınabilir dağıtım kanıtı eksik.')
    actual = distribution_inventory(root)
    entry = executable.relative_to(root).as_posix()
    if (proof.get('inventory') != actual or proof.get('inventory_sha256') != inventory_digest(actual)
            or type(proof.get('file_count')) is not int or proof['file_count'] != len(actual)
            or proof.get('entry', entry) != entry
            or not any(row['path'] == entry and row['size'] == proof.get('exe_size') for row in actual)
            or (proof.get('output_kind') == OUTPUT_KIND_SINGLE_EXE) != (len(actual) == 1)
            or proof.get('output_kind') not in OUTPUT_KIND_LABELS):
        raise ValueError('Taşınabilir dağıtım envanteri değişmiş veya eksik.')
    verify_windows_pe(executable)
    return actual


def classify_portable_output(executable: Path, payload_dir: Path | None = None, *, technology: str = '') -> tuple[str, str]:
    """Classify a verified portable output without mutating or pruning files."""
    executable = Path(executable)
    if payload_dir is None:
        return OUTPUT_KIND_SINGLE_EXE, OUTPUT_KIND_LABELS[OUTPUT_KIND_SINGLE_EXE]
    payload_dir = Path(payload_dir)
    if not payload_dir.is_dir():
        return OUTPUT_KIND_SINGLE_EXE, OUTPUT_KIND_LABELS[OUTPUT_KIND_SINGLE_EXE]
    files = distribution_inventory(payload_dir)
    if len(files) <= 1:
        return OUTPUT_KIND_SINGLE_EXE, OUTPUT_KIND_LABELS[OUTPUT_KIND_SINGLE_EXE]
    has_subdirs = any('/' in row['path'] for row in files)
    tech = str(technology or '').casefold()
    if has_subdirs or tech in {'electron', 'java', 'python-onedir'} or len(files) > 12:
        return OUTPUT_KIND_PORTABLE_FOLDER, OUTPUT_KIND_LABELS[OUTPUT_KIND_PORTABLE_FOLDER]
    return OUTPUT_KIND_EXECUTABLE_WITH_DEPS, OUTPUT_KIND_LABELS[OUTPUT_KIND_EXECUTABLE_WITH_DEPS]


def check_webview2_runtime() -> dict:
    """Compatibility wrapper for the shared read-only WebView2 probe."""
    from packpilot_core.services.webview2_runtime import check_webview2_runtime as check
    return check()


def python_package_settings(source: Path) -> dict:
    """Read optional PackPilot Python settings without executing source code."""
    for name in ('packpilot-package.json', 'pilotage-package.json'):
        cfg = Path(source) / name
        if cfg.is_file() and not cfg.is_symlink():
            try:
                data = json.loads(cfg.read_text(encoding='utf-8-sig'))
            except (OSError, UnicodeError, json.JSONDecodeError):
                return {}
            py = data.get('python', {}) if isinstance(data, dict) else {}
            return py if isinstance(py, dict) else {}
    return {}


def detect_python_qt(source: Path) -> bool:
    """Detect whether a Python project declares PySide6 or PyQt dependencies."""
    source = Path(source)
    markers = ('requirements.txt', 'pyproject.toml', 'setup.py', 'setup.cfg')
    pattern = re.compile(r'\b(pyside6|pyqt6|pyqt5)\b', re.I)
    for name in markers:
        path = source / name
        if path.is_file() and not path.is_symlink():
            try:
                if pattern.search(path.read_text(encoding='utf-8-sig', errors='ignore')):
                    return True
            except OSError:
                continue
    return False


def detect_dotnet_single_file(csproj_path: Path) -> bool:
    """Return True only if the .csproj explicitly enables PublishSingleFile."""
    try:
        text = Path(csproj_path).read_text(encoding='utf-8-sig', errors='ignore')
    except OSError:
        return False
    return bool(re.search(r'<PublishSingleFile>\s*true\s*</PublishSingleFile>', text, re.I))


def detect_dotnet_ui_kind(csproj_path: Path) -> str:
    """Identify WinForms / WPF / console .NET target from .csproj XML."""
    try:
        text = Path(csproj_path).read_text(encoding='utf-8-sig', errors='ignore')
    except OSError:
        return '.NET'
    if re.search(r'<UseWPF>\s*true\s*</UseWPF>', text, re.I):
        return '.NET / WPF'
    if re.search(r'<UseWindowsForms>\s*true\s*</UseWindowsForms>', text, re.I):
        return '.NET / WinForms'
    return '.NET / C#'


def stage_portable_delivery(
    *,
    artifact: Path,
    payload_dir: Path | None,
    output_root: Path,
    app_name: str,
    version: str,
    architecture: str | None,
    technology: str,
) -> dict:
    """Stage a verified portable EXE or portable application folder into output_root.

    Returns a dictionary containing:
    - target_dir: destination container folder inside output_root
    - target_exe: final verified EXE path inside target_dir (or app folder)
    - portable_dir: app folder path when multi-file, else None
    - output_kind: OUTPUT_KIND_* code
    - output_kind_label: human-readable Turkish label
    - exe_sha256: verified SHA-256 of target_exe
    - exe_size: verified byte size of target_exe
    - file_count: number of staged files
    - inventory: list of {path, size, sha256} for all staged files
    - inventory_sha256: SHA-256 over the sorted inventory JSON
    """
    from uuid import uuid4

    artifact = reject_reparse_path(Path(artifact).absolute())
    output_root = reject_reparse_path(Path(output_root).absolute())
    if _path_has_link_component(artifact) or _path_has_link_component(output_root):
        raise ValueError('Taşınabilir çıktı yolu bağlantı içeremez.')
    if not artifact.is_file() or artifact.suffix.casefold() != '.exe':
        raise ValueError('Taşınabilir çıktı geçerli bir Windows EXE dosyası olmalı.')
    verify_windows_pe(artifact)
    expected_exe_sha = sha256(artifact)
    if artifact.stat().st_size <= 0:
        raise ValueError('Üretilen EXE dosyası boş.')

    arch = architecture or 'any'
    if payload_dir is not None:
        payload_dir = reject_reparse_path(Path(payload_dir).absolute())
        if not artifact.is_relative_to(payload_dir) or not payload_dir.is_dir():
            raise ValueError('Ana EXE dağıtım klasörü içinde olmalı.')
    source_inventory = distribution_inventory(payload_dir) if payload_dir is not None else None
    if source_inventory is None or len(source_inventory) == 1:
        output_kind = OUTPUT_KIND_SINGLE_EXE
    elif (any('/' in row['path'] for row in source_inventory) or
          str(technology).casefold() in {'electron', 'java', 'python-onedir'} or len(source_inventory) > 12):
        output_kind = OUTPUT_KIND_PORTABLE_FOLDER
    else:
        output_kind = OUTPUT_KIND_EXECUTABLE_WITH_DEPS
    kind_label = output_kind_label(output_kind)
    container = output_root / f'{app_name}-{uuid4().hex}'
    container.mkdir()

    inventory = []
    if output_kind == OUTPUT_KIND_SINGLE_EXE or payload_dir is None:
        filename = f'{app_name}-{version}-Portable-{arch}.exe'
        target_exe = container / filename
        shutil.copy2(artifact, target_exe)
        if sha256(target_exe) != expected_exe_sha:
            raise ValueError('Taşınabilir EXE kopyası derlenen dosya ile eşleşmiyor.')
        verify_windows_pe(target_exe)
        size = target_exe.stat().st_size
        inventory.append({'path': target_exe.name, 'size': size, 'sha256': expected_exe_sha})
        portable_dir = None
    else:
        files = source_inventory
        if not files:
            raise ValueError('Taşınabilir uygulama klasörü boş.')
        folder_name = f'{app_name}-{version}-Portable-{arch}'
        portable_dir = container / folder_name
        portable_dir.mkdir()
        exe_rel = artifact.relative_to(payload_dir).as_posix()
        for row in files:
            rel = row['path']
            src = payload_dir / rel
            reject_reparse_path(src)
            dst = portable_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            copied_sha = sha256(dst)
            if copied_sha != row['sha256'] or dst.stat().st_size != row['size']:
                raise ValueError('Taşınabilir çıktı dosyası aktarım sonrası değişti: ' + rel)
            inventory.append({'path': rel, 'size': dst.stat().st_size, 'sha256': copied_sha})
        if distribution_inventory(portable_dir) != files:
            raise ValueError('Dağıtım aktarımı sırasında dosya envanteri değişti.')
        target_exe = portable_dir / exe_rel
        if not target_exe.is_file() or sha256(target_exe) != expected_exe_sha:
            raise ValueError('Taşınabilir klasördeki ana EXE doğrulanamadı.')
        verify_windows_pe(target_exe)

    if source_inventory is not None and distribution_inventory(payload_dir) != source_inventory:
        raise ValueError('Dağıtım envanteri aktarım sırasında değişti.')
    inv_sha = inventory_digest(inventory)
    return {
        'target_dir': container,
        'target_exe': target_exe,
        'portable_dir': portable_dir,
        'output_kind': output_kind,
        'output_kind_label': kind_label,
        'exe_sha256': expected_exe_sha,
        'exe_size': target_exe.stat().st_size,
        'file_count': len(inventory),
        'inventory': inventory,
        'entry': target_exe.relative_to(portable_dir or container).as_posix(),
        'inventory_sha256': inv_sha,
    }


def describe_portable_preview(
    *,
    technology: str,
    recipe: str = '',
    app_name: str = '',
    version: str = '',
    output_dir: str = '',
    source_path: str = '',
    test_plan: str = '',
) -> dict:
    """Return structured UI preview fields for Portable EXE mode after detection."""
    tech = str(technology or 'Belirlenmedi').strip()
    tech_lower = tech.casefold()
    source = Path(source_path).expanduser() if source_path and Path(source_path).expanduser().is_dir() else None
    exe_base = (app_name or 'Uygulama').strip()
    ver_part = f'-{version.strip()}' if version and version.strip() else ''

    build_target = recipe.strip() or 'Otomatik release hedefi'
    exe_name = f'{exe_base}{ver_part}-Portable.exe'
    output_type = OUTPUT_KIND_LABELS[OUTPUT_KIND_PORTABLE_FOLDER]
    dependencies = 'Çalışma zamanı ve kaynak dosyaları korunur'
    tests = test_plan.strip() or 'Projenin tanımlı regresyon testleri ve çıktı bütünlük doğrulaması'

    if 'tauri' in tech_lower:
        build_target = recipe.strip() or 'Cargo Release binary (Tauri, kurulum paketi kapalı)'
        output_type = OUTPUT_KIND_LABELS[OUTPUT_KIND_EXECUTABLE_WITH_DEPS]
        dependencies = 'Microsoft Edge WebView2 Runtime + Tauri frontend ve harici kaynaklar'
        tests = test_plan.strip() or 'Frontend test/TypeScript kontrolü, cargo test ve PE bütünlük doğrulaması'
    elif 'rust' in tech_lower:
        build_target = recipe.strip() or 'Cargo Release binary (--release --locked)'
        output_type = OUTPUT_KIND_LABELS[OUTPUT_KIND_SINGLE_EXE]
        dependencies = 'Harici kaynak/DLL bildirildiyse aynı klasörde korunur'
        tests = test_plan.strip() or 'cargo test ve PE/mimari doğrulaması'
    elif 'electron' in tech_lower:
        build_target = recipe.strip() or 'Electron Windows unpacked Release çıktısı'
        output_type = OUTPUT_KIND_LABELS[OUTPUT_KIND_PORTABLE_FOLDER]
        dependencies = 'Electron çalışma zamanı DLL’leri, resources/app.asar ve eklentiler'
        tests = test_plan.strip() or 'Proje testleri, unpacked çalışma zamanı ve bütünlük doğrulaması'
    elif 'python' in tech_lower:
        is_qt = bool(source and detect_python_qt(source))
        py_cfg = python_package_settings(source) if source else {}
        packager = str(py_cfg.get('packager', 'pyinstaller')).lower()
        if packager == 'nuitka':
            build_target = recipe.strip() or 'Nuitka Standalone / OneFile Release'
            output_type = (OUTPUT_KIND_LABELS[OUTPUT_KIND_PORTABLE_FOLDER] if is_qt
                           else OUTPUT_KIND_LABELS[OUTPUT_KIND_SINGLE_EXE])
        elif is_qt:
            build_target = recipe.strip() or 'PyInstaller (PySide6/PyQt bileşenleriyle)'
            output_type = OUTPUT_KIND_LABELS[OUTPUT_KIND_PORTABLE_FOLDER]
            dependencies = 'Qt6 / PySide6 / PyQt DLL’leri, platform eklentileri ve proje kaynakları'
        else:
            build_target = recipe.strip() or 'PyInstaller OneFile / OneDir Release'
            output_type = OUTPUT_KIND_LABELS[OUTPUT_KIND_SINGLE_EXE]
            dependencies = 'Python çalışma zamanı ve proje kaynakları'
        tests = test_plan.strip() or 'Python başlangıç kontrolleri, pytest ve PE doğrulaması'
    elif '.net' in tech_lower or 'dotnet' in tech_lower or 'c#' in tech_lower or 'wpf' in tech_lower or 'winforms' in tech_lower:
        single = False
        if source:
            csprojs = list(source.glob('*.csproj'))
            if len(csprojs) == 1:
                single = detect_dotnet_single_file(csprojs[0])
                tech = detect_dotnet_ui_kind(csprojs[0])
        build_target = recipe.strip() or 'dotnet publish -c Release'
        output_type = (OUTPUT_KIND_LABELS[OUTPUT_KIND_SINGLE_EXE] if single
                       else OUTPUT_KIND_LABELS[OUTPUT_KIND_PORTABLE_FOLDER])
        dependencies = '.NET çalışma zamanı, DLL bağımlılıkları ve deps/runtimeconfig dosyaları'
        tests = test_plan.strip() or 'dotnet test ve PE/mimari doğrulaması'
    elif 'c++' in tech_lower or 'cpp' in tech_lower or 'cmake' in tech_lower:
        build_target = recipe.strip() or 'CMake Release derlemesi'
        output_type = OUTPUT_KIND_LABELS[OUTPUT_KIND_EXECUTABLE_WITH_DEPS]
        dependencies = 'Release EXE ve eşlik eden DLL / çalışma zamanı kitaplıkları'
        tests = test_plan.strip() or 'CTest / proje testleri ve PE doğrulaması'
    elif tech_lower == 'go' or 'golang' in tech_lower:
        build_target = recipe.strip() or 'go build (Windows Release binary)'
        output_type = OUTPUT_KIND_LABELS[OUTPUT_KIND_SINGLE_EXE]
        dependencies = 'Bağımsız Go Windows ikilisi (varsa harici kaynaklar korunur)'
        tests = test_plan.strip() or 'go test ./... ve PE/mimari doğrulaması'
    elif 'java' in tech_lower:
        build_target = recipe.strip() or 'jpackage app-image / Java çalışma zamanı'
        output_type = OUTPUT_KIND_LABELS[OUTPUT_KIND_PORTABLE_FOLDER]
        dependencies = 'JDK / jpackage app-image çalışma zamanı ve JAR bileşenleri'
        tests = test_plan.strip() or 'Maven/Gradle testleri ve çıktı doğrulaması'

    return {
        'technology': tech,
        'build_target': build_target,
        'exe_name': exe_name,
        'output_type': output_type,
        'dependencies': dependencies,
        'output_dir': output_dir.strip() or 'Seçilmedi',
        'tests': tests,
    }


def format_size(byte_count: int) -> str:
    if byte_count < 1024:
        return f'{byte_count} B'
    if byte_count < 1024 * 1024:
        return f'{byte_count / 1024:.1f} KB'
    return f'{byte_count / (1024 * 1024):.2f} MB'


def format_portable_completion_summary(receipt: dict, artifact_path: Path) -> str:
    """Format rich completion details for Portable EXE outputs."""
    delivery = receipt.get('delivery', {})
    portable = receipt.get('portable_delivery', {})
    size = portable.get('exe_size')
    if size is None and artifact_path.is_file():
        size = artifact_path.stat().st_size
    folder = portable.get('portable_dir') or str(artifact_path.parent)
    kind_label = portable.get('output_kind_label') or OUTPUT_KIND_LABELS[OUTPUT_KIND_SINGLE_EXE]
    arch = delivery.get('architecture') or 'Bilinmiyor'
    digest = receipt.get('sha256') or ''
    tested = receipt.get('tests_passed')
    test_label = ('Geçti' if tested is True else
                  'Başarısız' if tested is False else
                  'Tanımlı otomatik test bulunamadı (bütünlük doğrulandı)')
    lines = [
        f'Çıktı türü: {kind_label}',
        f'EXE yolu: {artifact_path}',
        f'Çıktı klasörü: {folder}',
        f'Dosya boyutu: {format_size(int(size))}' if size is not None else 'Dosya boyutu: —',
        f'Mimari: {arch}',
        f'SHA-256: {digest}',
        f'Test sonucu: {test_label}',
        f'Kurulum paketi: Uygulanmadı (Yalnızca Çalıştırılabilir EXE - Portable)',
        f'Güncelleme yaması: Uygulanmadı (Yalnızca Çalıştırılabilir EXE - Portable)',
    ]
    wv2 = receipt.get('webview2_status')
    if isinstance(wv2, dict) and wv2.get('message'):
        lines.append(f'WebView2 durumu: {wv2["message"]}')
    return '\n'.join(lines)
