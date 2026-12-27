"""Unified Technology Adapter Contract and 8-level evidence-bound capability registry.

Recognizing a technology (level 1) never counts as proof that a project builds,
packages, installs, or runs on Windows. Higher levels are unlocked strictly by
concrete verification evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import tomllib
from typing import Any

from packpilot_core.errors import AdapterError
from packpilot_core.models import TechnologyCapability
from packpilot_core.modules.path_safety import reject_reparse_path


@dataclass(frozen=True)
class AdapterSpec:
    """Declarative contract for one supported technology family."""

    technology: str
    display_name: str
    ecosystems: tuple[str, ...]
    packagers: tuple[str, ...]
    required_tools: tuple[str, ...]
    architectures: tuple[str, ...]
    supports_portable_exe: bool
    supports_setup_exe: bool
    runtime_dependencies: tuple[str, ...]
    default_test_strategy: str
    support_status: str = 'green'  # green | purple | blue | yellow
    output_kinds: tuple[str, ...] = ()
    packaging_policy: str = 'inno-setup'  # inno-setup | conditional-recipe | native-archive | platform-specific
    limitation: str | None = None


STATUS_BADGES: dict[str, str] = {
    'green': '🟢',
    'purple': '🟣',
    'blue': '🔵',
    'yellow': '🟡',
}

COMMON_GATES: tuple[str, ...] = (
    'source-fingerprint',
    'candidate-integrity',
    'tests-status',
    'delivery-sha256',
    'signature-status',
    'workspace-cleanup',
)


ADAPTER_SPECS: dict[str, AdapterSpec] = {
    'python': AdapterSpec(
        technology='python',
        display_name='Python',
        ecosystems=('PyInstaller', 'Nuitka', 'cx_Freeze', 'Briefcase', 'PySide6', 'PyQt', 'Tkinter'),
        packagers=('PyInstaller OneFile/OneDir', 'Nuitka OneFile/Standalone', 'Inno Setup'),
        required_tools=('python',),
        architectures=('x64', 'x86'),
        supports_portable_exe=True,
        supports_setup_exe=True,
        runtime_dependencies=('Python Runtime', 'Qt6/PySide6/PyQt DLLs (varsa)', 'Wheel/Native DLLs'),
        default_test_strategy='pytest / unittest / Python başlangıç doğrulaması',
        support_status='green',
        output_kinds=('portable-exe', 'inno-setup'),
        packaging_policy='inno-setup',
    ),
    'javascript': AdapterSpec(
        technology='javascript',
        display_name='JavaScript / TypeScript / Electron',
        ecosystems=('npm', 'pnpm', 'Yarn', 'Bun', 'Vite', 'React', 'Vue', 'Angular', 'Svelte', 'Next.js', 'Node.js', 'Electron'),
        packagers=('Electron Builder', 'Electron Forge', 'Unpacked Portable', 'Inno Setup'),
        required_tools=('node', 'npm.cmd'),
        architectures=('x64', 'x86', 'arm64'),
        supports_portable_exe=True,
        supports_setup_exe=True,
        runtime_dependencies=('Electron Runtime', 'Node.js', 'Native Addon (.node)'),
        default_test_strategy='npm test / typecheck / build doğrulaması',
        support_status='green',
        output_kinds=('portable-bundle', 'inno-setup-from-unpacked', 'project-installer', 'web-archive'),
        packaging_policy='inno-setup',
        limitation='Unpacked runtime required for portable EXE and common Inno; upstream installer fallback explicitly reported',
    ),
    'dotnet': AdapterSpec(
        technology='dotnet',
        display_name='.NET / C#',
        ecosystems=('WinForms', 'WPF', 'Avalonia', 'MAUI', 'Console', 'Native AOT', 'Single-File'),
        packagers=('dotnet publish (SingleFile/Self-Contained/Framework-Dependent)', 'Inno Setup'),
        required_tools=('dotnet',),
        architectures=('x86', 'x64', 'arm64'),
        supports_portable_exe=True,
        supports_setup_exe=True,
        runtime_dependencies=('.NET Desktop/Core Runtime (framework-dependent ise)', 'NuGet Native DLLs'),
        default_test_strategy='dotnet test -c Release',
        support_status='green',
        output_kinds=('portable-exe', 'portable-bundle', 'inno-setup'),
        packaging_policy='inno-setup',
    ),
    'rust': AdapterSpec(
        technology='rust',
        display_name='Rust / Cargo / Tauri',
        ecosystems=(
            'Cargo', 'Cargo Workspace', 'Tauri 1', 'Tauri 2', 'Slint', 'egui/eframe',
            'Iced', 'Dioxus', 'GTK4', 'FLTK', 'Wry/winit', 'Bevy', 'Actix Web',
            'Axum', 'Rocket', 'Tokio', 'DLL/FFI', 'WASM', 'Yew/Trunk', 'Leptos',
            'PyO3/Maturin', 'NAPI-RS/Neon', 'Rust + Electron',
        ),
        packagers=('Cargo Release Binary', 'Tauri NSIS/MSI', 'Inno Setup', 'Portable EXE'),
        required_tools=('cargo', 'rustc'),
        architectures=('x64', 'x86', 'arm64'),
        supports_portable_exe=True,
        supports_setup_exe=True,
        runtime_dependencies=('MSVC C++ Runtime', 'WebView2 Runtime (Tauri)', 'Declared External DLLs/Resources'),
        default_test_strategy='cargo test --locked (+ Tauri frontend typecheck/test)',
        support_status='green',
        output_kinds=(
            'portable-exe', 'portable-bundle', 'inno-setup',
            'dll-archive', 'raw-wasm-archive', 'web-archive',
            'wheel-archive', 'node-addon-archive', 'tauri-bundle-archive', 'leptos-server-archive',
        ),
        packaging_policy='inno-setup',
        limitation='Cargo bin hedefi, kilitli bağımlılıklar ve açık runtime kaynakları gerekli; WebView2/DLL çalışma zamanı ayrıca doğrulanmalı',
    ),
    'cpp': AdapterSpec(
        technology='cpp',
        display_name='C / C++',
        ecosystems=('CMake', 'Meson', 'MSBuild', 'Visual Studio', 'Ninja', 'vcpkg', 'Conan', 'Qt C++/QML', 'Win32'),
        packagers=('CMake/MSBuild/Meson Release EXE+DLL', 'Inno Setup'),
        required_tools=('cmake',),
        architectures=('x86', 'x64', 'arm64'),
        supports_portable_exe=True,
        supports_setup_exe=True,
        runtime_dependencies=('MSVC Redistributable', 'Qt/vcpkg/Conan DLLs'),
        default_test_strategy='ctest / proje test hedefi',
        support_status='green',
        output_kinds=('portable-exe', 'portable-bundle', 'inno-setup'),
        packaging_policy='inno-setup',
    ),
    'java': AdapterSpec(
        technology='java',
        display_name='Java',
        ecosystems=('Maven', 'Gradle', 'JavaFX', 'Swing', 'JAR', 'jlink', 'jpackage'),
        packagers=('jpackage app-image', 'JAR/WAR', 'Inno Setup'),
        required_tools=('java', 'javac'),
        architectures=('x64', 'arm64'),
        supports_portable_exe=True,
        supports_setup_exe=True,
        runtime_dependencies=('Bundled JRE (jlink/jpackage) veya JDK'),
        default_test_strategy='mvn test / gradle test',
        support_status='green',
        output_kinds=('jar-war-archive', 'jpackage-app-image', 'inno-setup'),
        packaging_policy='inno-setup',
        limitation='Explicit java.main_jar recipe and installed jpackage required for Windows runtime bundle',
    ),
    'go': AdapterSpec(
        technology='go',
        display_name='Go',
        ecosystems=('Go Standard', 'Wails', 'Fyne', 'CGO'),
        packagers=('go build -trimpath Release EXE', 'Wails/Fyne Portable', 'Inno Setup'),
        required_tools=('go',),
        architectures=('x64', 'x86', 'arm64'),
        supports_portable_exe=True,
        supports_setup_exe=True,
        runtime_dependencies=('Statik Go ikilisi', 'WebView2 (Wails)', 'CGO/MinGW DLLs (CGO ise)'),
        default_test_strategy='go test ./...',
        support_status='green',
        output_kinds=('portable-exe', 'portable-bundle', 'inno-setup'),
        packaging_policy='inno-setup',
    ),
    'flutter': AdapterSpec(
        technology='flutter',
        display_name='Flutter (Windows Masaüstü)',
        ecosystems=('Flutter Windows Desktop', 'Dart'),
        packagers=('flutter build windows --release', 'Portable App Folder', 'Inno Setup'),
        required_tools=('flutter', 'dart'),
        architectures=('x64', 'arm64'),
        supports_portable_exe=True,
        supports_setup_exe=True,
        runtime_dependencies=('flutter_windows.dll', 'Visual Studio C++ Runtime', 'data/flutter_assets'),
        default_test_strategy='flutter test',
        support_status='green',
        output_kinds=('portable-bundle', 'inno-setup'),
        packaging_policy='inno-setup',
        limitation='Flutter SDK ve Windows C++ araç zinciri gerekli',
    ),
    'browser-extension': AdapterSpec(
        technology='browser-extension',
        display_name='Tarayıcı Eklentileri',
        ecosystems=('Chromium MV3', 'Firefox WebExtension'),
        packagers=('ZIP / XPI'),
        required_tools=(),
        architectures=(),
        supports_portable_exe=False,
        supports_setup_exe=False,
        runtime_dependencies=('Hedef tarayıcı çalışma zamanı',),
        default_test_strategy='manifest ve kaynak bütünlüğü doğrulaması',
        support_status='purple',
        output_kinds=('extension-zip',),
        packaging_policy='native-archive',
        limitation='Browser extension is not a desktop executable',
    ),
    'web': AdapterSpec(
        technology='web',
        display_name='Web / PWA / SSR / SSG',
        ecosystems=('Statik Site', 'PWA', 'SSR', 'SSG', 'Next.js'),
        packagers=('Web Arşivi',),
        required_tools=('node', 'npm.cmd'),
        architectures=(),
        supports_portable_exe=False,
        supports_setup_exe=False,
        runtime_dependencies=('Hedef web sunucusu veya tarayıcı',),
        default_test_strategy='build / lint / manifest doğrulaması',
        support_status='blue',
        output_kinds=('web-archive',),
        packaging_policy='conditional-recipe',
        limitation='Desktop host/runtime recipe required for EXE/Setup',
    ),
    'mobile': AdapterSpec(
        technology='mobile',
        display_name='Mobil (Android / iOS)',
        ecosystems=('Android', 'iOS'),
        packagers=('Platforma özgü araçlar (APK/AAB/IPA)',),
        required_tools=(),
        architectures=(),
        supports_portable_exe=False,
        supports_setup_exe=False,
        runtime_dependencies=('Android SDK / macOS Xcode araç zinciri',),
        default_test_strategy='platform test aracı',
        support_status='yellow',
        output_kinds=('apk-aab', 'ipa'),
        packaging_policy='platform-specific',
        limitation='Yerel mobil SDK ve uygun derleme çalışanı gerekli',
    ),
    'apple': AdapterSpec(
        technology='apple',
        display_name='Apple (macOS)',
        ecosystems=('macOS', 'Swift', 'Xcode'),
        packagers=('APP / DMG / PKG',),
        required_tools=(),
        architectures=(),
        supports_portable_exe=False,
        supports_setup_exe=False,
        runtime_dependencies=('macOS ve Apple araç zinciri',),
        default_test_strategy='xcodebuild / swift test',
        support_status='yellow',
        output_kinds=('app-dmg-pkg',),
        packaging_policy='platform-specific',
        limitation='macOS derleme çalışanı ve Apple araç zinciri gerekli',
    ),
    'games': AdapterSpec(
        technology='games',
        display_name='Oyun Motorları',
        ecosystems=('Unity', 'Godot', 'Unreal', 'GameMaker'),
        packagers=('Motor dışa aktarma adaptörü',),
        required_tools=(),
        architectures=(),
        supports_portable_exe=False,
        supports_setup_exe=False,
        runtime_dependencies=('Oyun motoru SDK ve lisansı',),
        default_test_strategy='motor test/export doğrulaması',
        support_status='yellow',
        output_kinds=('game-export',),
        packaging_policy='platform-specific',
        limitation='Oyun motoru SDK, lisans ve dışa aktarma gereksinimleri gerekli',
    ),
    'other': AdapterSpec(
        technology='other',
        display_name='Diğer Diller',
        ecosystems=('PHP', 'Ruby', 'Zig', 'Elixir', 'Delphi', 'Lazarus', 'Haskell', 'Lua', 'Nim'),
        packagers=('Doğal çıktı / uygun Windows EXE için Inno Setup',),
        required_tools=(),
        architectures=(),
        supports_portable_exe=False,
        supports_setup_exe=False,
        runtime_dependencies=('Dile özgü araç zinciri',),
        default_test_strategy='dile özgü test komutu',
        support_status='yellow',
        output_kinds=(),
        packaging_policy='conditional-recipe',
        limitation='Uygun gerçek adaptör ve doğrulama kanıtı gerekli',
    ),
}

# Explicit compatibility profile declarations served from the same single registry.
DELIVERY_PROFILE_DECLARATIONS: dict[str, tuple[tuple[str, ...], str | None]] = {
    'windows-suite': (('project-installer',), 'Reviewed Kapcatch Windows installer recipe'),
    'source-windows-setup': (('project-installer',), 'Approved source recipe for local Setup delivery'),
    'electron': (
        ('portable-bundle', 'inno-setup-from-unpacked', 'project-installer'),
        'Unpacked runtime required for portable EXE and common Inno; upstream installer fallback explicitly reported',
    ),
    'node': (('web-archive',), 'Desktop host/runtime recipe required for EXE/Setup'),
    'nextjs': (('standalone-or-static-archive',), 'Desktop host/runtime recipe required for EXE/Setup'),
}


def capability_declaration(technology: str) -> dict[str, Any]:
    """Return the single-source capability declaration for a technology or profile."""
    if technology in DELIVERY_PROFILE_DECLARATIONS:
        formats, limitation = DELIVERY_PROFILE_DECLARATIONS[technology]
        return {
            'technology': technology,
            'supported_formats': list(formats),
            'limitation': limitation,
            'common_gates': list(COMMON_GATES),
            'installation_requires_consent': True,
            'release_eligible': False,
        }
    spec = ADAPTER_SPECS.get(technology)
    if spec is None:
        return {
            'technology': technology,
            'supported_formats': [],
            'limitation': 'No supported adapter',
            'common_gates': list(COMMON_GATES),
            'installation_requires_consent': True,
            'release_eligible': False,
        }
    return {
        'technology': technology,
        'supported_formats': list(spec.output_kinds),
        'limitation': spec.limitation,
        'common_gates': list(COMMON_GATES),
        'installation_requires_consent': True,
        'release_eligible': False,
    }


def list_capability_specs() -> tuple[AdapterSpec, ...]:
    """Return all registered technology family specs in declaration order."""
    return tuple(ADAPTER_SPECS.values())


def detect_detailed_frameworks(source: str | Path) -> dict[str, Any]:
    """Read-only deep framework inspection across all 8 technology families."""
    root = reject_reparse_path(Path(source).expanduser().absolute())
    if not root.is_dir():
        raise AdapterError('Proje analizi için geçerli klasör gerekli.')

    frameworks: set[str] = set()
    package_managers: set[str] = set()
    build_systems: set[str] = set()

    # Python
    for fname in ('pyproject.toml', 'requirements.txt', 'setup.py', 'setup.cfg'):
        p = root / fname
        if p.is_file() and not p.is_symlink():
            text = p.read_text(encoding='utf-8-sig', errors='ignore').casefold()
            for token, label in (
                ('pyside6', 'PySide6'), ('pyqt6', 'PyQt6'), ('pyqt5', 'PyQt5'),
                ('tkinter', 'Tkinter'), ('pyinstaller', 'PyInstaller'),
                ('nuitka', 'Nuitka'), ('cx_freeze', 'cx_Freeze'), ('briefcase', 'Briefcase'),
            ):
                if token in text:
                    frameworks.add(label)

    # JS / TS
    pkg_path = root / 'package.json'
    if pkg_path.is_file() and not pkg_path.is_symlink():
        try:
            pkg = json.loads(pkg_path.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            pkg = {}
        deps = {**(pkg.get('dependencies') or {}), **(pkg.get('devDependencies') or {})} if isinstance(pkg, dict) else {}
        for dep, label in (
            ('vite', 'Vite'), ('react', 'React'), ('vue', 'Vue'),
            ('@angular/core', 'Angular'), ('svelte', 'Svelte'), ('next', 'Next.js'),
            ('electron', 'Electron'), ('electron-builder', 'Electron Builder'),
            ('@electron-forge/cli', 'Electron Forge'), ('node-gyp', 'Native Node.js'),
        ):
            if dep in deps:
                frameworks.add(label)
        for lock, mgr in (
            ('package-lock.json', 'npm'), ('pnpm-lock.yaml', 'pnpm'),
            ('yarn.lock', 'Yarn'), ('bun.lock', 'Bun'), ('bun.lockb', 'Bun'),
        ):
            if (root / lock).is_file():
                package_managers.add(mgr)

    # Rust
    for rel in ('Cargo.toml', 'src-tauri/Cargo.toml'):
        cp = root / rel
        if cp.is_file() and not cp.is_symlink():
            build_systems.add('Cargo')
            try:
                doc = tomllib.loads(cp.read_text(encoding='utf-8-sig'))
            except (OSError, ValueError):
                doc = {}
            if 'workspace' in doc:
                frameworks.add('Cargo Workspace')
            deps = doc.get('dependencies', {}) if isinstance(doc.get('dependencies'), dict) else {}
            for dep, label in (
                ('tauri', 'Tauri'), ('slint', 'Slint'), ('egui', 'egui'), ('eframe', 'eframe'),
                ('iced', 'Iced'), ('dioxus', 'Dioxus'), ('gtk4', 'GTK4'), ('fltk', 'FLTK'),
                ('wry', 'Wry'), ('winit', 'winit'), ('bevy', 'Bevy'), ('actix-web', 'Actix Web'),
                ('axum', 'Axum'), ('rocket', 'Rocket'), ('tokio', 'Tokio'), ('yew', 'Yew'),
                ('leptos', 'Leptos'), ('pyo3', 'PyO3/Maturin'), ('napi', 'NAPI-RS'), ('neon', 'Neon'),
            ):
                if dep in deps:
                    frameworks.add(label)

    # .NET
    for csproj in sorted(root.glob('*.csproj')):
        if csproj.is_file() and not csproj.is_symlink():
            build_systems.add('MSBuild/dotnet')
            text = csproj.read_text(encoding='utf-8-sig', errors='ignore')
            for pattern, label in (
                (r'<UseWPF>\s*true\s*</UseWPF>', 'WPF'),
                (r'<UseWindowsForms>\s*true\s*</UseWindowsForms>', 'WinForms'),
                (r'Avalonia', 'Avalonia'),
                (r'<UseMaui>\s*true\s*</UseMaui>', 'MAUI'),
                (r'<PublishAot>\s*true\s*</PublishAot>', 'Native AOT'),
                (r'<PublishSingleFile>\s*true\s*</PublishSingleFile>', 'Single-File'),
            ):
                if re.search(pattern, text, re.I):
                    frameworks.add(label)

    # C / C++
    for fname, label in (
        ('CMakeLists.txt', 'CMake'), ('meson.build', 'Meson'), ('build.ninja', 'Ninja'),
        ('vcpkg.json', 'vcpkg'), ('conanfile.txt', 'Conan'), ('conanfile.py', 'Conan'),
    ):
        if (root / fname).is_file():
            build_systems.add(label)
    if any(root.glob('*.vcxproj')) or any(root.glob('*.sln')):
        build_systems.add('MSBuild / Visual Studio')

    # Go
    gomod = root / 'go.mod'
    if gomod.is_file() and not gomod.is_symlink():
        build_systems.add('Go')
        gtext = gomod.read_text(encoding='utf-8-sig', errors='ignore').casefold()
        if 'wails' in gtext:
            frameworks.add('Wails')
        if 'fyne.io' in gtext:
            frameworks.add('Fyne')

    # Flutter
    pubspec = root / 'pubspec.yaml'
    if pubspec.is_file() and not pubspec.is_symlink():
        build_systems.add('Flutter')
        if (root / 'windows').is_dir():
            frameworks.add('Flutter Windows Desktop')

    return {
        'frameworks': sorted(frameworks),
        'package_managers': sorted(package_managers),
        'build_systems': sorted(build_systems),
    }


def evaluate_capability(
    technology: str,
    *,
    detected: bool = False,
    analyzed: bool = False,
    toolchain_ready: bool = False,
    tests_verified: bool = False,
    build_verified: bool = False,
    package_verified: bool = False,
    install_launch_verified: bool = False,
    release_update_verified: bool = False,
    evidence_notes: tuple[str, ...] = (),
) -> TechnologyCapability:
    """Bind the 8-level capability model strictly to observed verification evidence."""
    key = 'javascript' if technology in ('node', 'web', 'nextjs', 'electron') else technology
    spec = ADAPTER_SPECS.get(key)
    if spec is None:
        return TechnologyCapability(
            technology=technology,
            ecosystems=(),
            packagers=(),
            architectures=(),
            level_1_detected=bool(detected),
            evidence_notes=('Doğrulanmış adaptör tanımlı değil; rastgele derleme komutu üretilmez.', *evidence_notes),
        )
    return TechnologyCapability(
        technology=spec.technology,
        ecosystems=spec.ecosystems,
        packagers=spec.packagers,
        architectures=spec.architectures,
        level_1_detected=bool(detected),
        level_2_analyzed=bool(detected and analyzed),
        level_3_toolchain_ready=bool(detected and analyzed and toolchain_ready),
        level_4_tests_verified=bool(detected and analyzed and toolchain_ready and tests_verified),
        level_5_build_verified=bool(detected and analyzed and toolchain_ready and tests_verified and build_verified),
        level_6_package_verified=bool(
            detected and analyzed and toolchain_ready and tests_verified and build_verified and package_verified
        ),
        level_7_install_launch_verified=bool(
            detected and analyzed and toolchain_ready and tests_verified and build_verified
            and package_verified and install_launch_verified
        ),
        level_8_release_update_verified=bool(
            detected and analyzed and toolchain_ready and tests_verified and build_verified
            and package_verified and install_launch_verified and release_update_verified
        ),
        supports_portable_exe=spec.supports_portable_exe,
        supports_setup_exe=spec.supports_setup_exe,
        runtime_dependencies=spec.runtime_dependencies,
        evidence_notes=evidence_notes,
    )
