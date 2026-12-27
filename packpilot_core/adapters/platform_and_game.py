"""Platform-specific (Android, iOS, macOS) and game engine export contracts.

Implements Roadmap Phase 4 cleanly and honestly:
- Never claims Windows can build iOS/macOS artifacts locally.
- Always declares required host OS, SDK, toolchain, and license prerequisites.
- Never executes project scripts or grants automatic build/publish authority.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any

from packpilot_core.errors import AdapterError
from packpilot_core.modules.path_safety import has_reparse_or_link, reject_reparse_path


@dataclass(frozen=True)
class PlatformAdapterSpec:
    target_id: str
    family: str  # mobile | apple | games
    display_name: str
    supported_hosts: tuple[str, ...]  # 'win32' | 'darwin' | 'linux'
    required_tools: tuple[str, ...]
    output_kinds: tuple[str, ...]
    requires_windows_setup: bool = False
    license_or_sdk_note: str = ''


PLATFORM_ADAPTER_SPECS: dict[str, PlatformAdapterSpec] = {
    'android': PlatformAdapterSpec(
        target_id='android',
        family='mobile',
        display_name='Android (APK / AAB)',
        supported_hosts=('win32', 'darwin', 'linux'),
        required_tools=('java', 'gradle', 'adb'),
        output_kinds=('apk', 'aab'),
        license_or_sdk_note='Android SDK, JDK ve imzalama keystore gerekir.',
    ),
    'ios': PlatformAdapterSpec(
        target_id='ios',
        family='mobile',
        display_name='iOS (IPA)',
        supported_hosts=('darwin',),
        required_tools=('xcodebuild', 'xcrun'),
        output_kinds=('ipa',),
        license_or_sdk_note='macOS derleme çalışanı, Xcode ve Apple imza sertifikası gerekir.',
    ),
    'macos': PlatformAdapterSpec(
        target_id='macos',
        family='apple',
        display_name='macOS (APP / DMG / PKG)',
        supported_hosts=('darwin',),
        required_tools=('xcodebuild', 'swift'),
        output_kinds=('app', 'dmg', 'pkg'),
        license_or_sdk_note='macOS derleme çalışanı, Xcode/Swift ve Apple notarization gerekir.',
    ),
    'unity': PlatformAdapterSpec(
        target_id='unity',
        family='games',
        display_name='Unity',
        supported_hosts=('win32', 'darwin', 'linux'),
        required_tools=('Unity',),
        output_kinds=('game-export',),
        license_or_sdk_note='Unity Editor, hedef platform modülü ve geçerli lisans gerekir.',
    ),
    'godot': PlatformAdapterSpec(
        target_id='godot',
        family='games',
        display_name='Godot',
        supported_hosts=('win32', 'darwin', 'linux'),
        required_tools=('godot',),
        output_kinds=('game-export',),
        license_or_sdk_note='Godot Editor ve ilgili export template dosyaları gerekir.',
    ),
    'unreal': PlatformAdapterSpec(
        target_id='unreal',
        family='games',
        display_name='Unreal Engine',
        supported_hosts=('win32', 'darwin', 'linux'),
        required_tools=('RunUAT',),
        output_kinds=('game-export',),
        license_or_sdk_note='Unreal Engine SDK, derleyici araç zinciri ve lisans koşulları gerekir.',
    ),
    'gamemaker': PlatformAdapterSpec(
        target_id='gamemaker',
        family='games',
        display_name='GameMaker',
        supported_hosts=('win32', 'darwin'),
        required_tools=('Igor',),
        output_kinds=('game-export',),
        license_or_sdk_note='GameMaker runtime ve geçerli dışa aktarma lisansı gerekir.',
    ),
}


def can_run_on_host(target_id: str, *, host_platform: str | None = None) -> bool:
    spec = PLATFORM_ADAPTER_SPECS.get(target_id)
    if spec is None:
        return False
    platform = host_platform if host_platform is not None else sys.platform
    return platform in spec.supported_hosts


def _safe_file(root: Path, rel: str) -> bool:
    candidate = root / rel
    return candidate.exists() and not has_reparse_or_link(candidate) and candidate.is_file()


def _safe_glob(root: Path, pattern: str) -> list[Path]:
    return [
        p for p in sorted(root.glob(pattern))
        if p.exists() and not has_reparse_or_link(p)
    ]


def inspect_platform_target(
    source: str | Path,
    *,
    host_platform: str | None = None,
) -> dict[str, Any]:
    """Detect mobile, Apple, and game engine targets without running external tools."""
    root = reject_reparse_path(Path(source).expanduser().absolute())
    if not root.is_dir():
        raise AdapterError('Platform/oyun analizi için geçerli bir klasör gerekli.')
    platform = host_platform if host_platform is not None else sys.platform

    detected: list[tuple[str, str]] = []
    if _safe_file(root, 'ProjectSettings/ProjectVersion.txt'):
        detected.append(('unity', 'ProjectSettings/ProjectVersion.txt'))
    if _safe_file(root, 'project.godot'):
        detected.append(('godot', 'project.godot'))
    for up in _safe_glob(root, '*.uproject'):
        if up.is_file():
            detected.append(('unreal', up.name))
            break
    for gm in _safe_glob(root, '*.yyp'):
        if gm.is_file():
            detected.append(('gamemaker', gm.name))
            break
    if _safe_file(root, 'app/src/main/AndroidManifest.xml') or _safe_file(root, 'AndroidManifest.xml'):
        marker = 'app/src/main/AndroidManifest.xml' if _safe_file(root, 'app/src/main/AndroidManifest.xml') else 'AndroidManifest.xml'
        detected.append(('android', marker))
    xcode_items = _safe_glob(root, '*.xcodeproj') + _safe_glob(root, '*.xcworkspace')
    if xcode_items or _safe_file(root, 'Package.swift'):
        marker = xcode_items[0].name if xcode_items else 'Package.swift'
        if _safe_file(root, 'Info.plist') and 'ios' in (root / 'Info.plist').read_text(encoding='utf-8-sig', errors='ignore').casefold():
            detected.append(('ios', marker))
        else:
            detected.append(('macos', marker))

    if not detected:
        return {
            'detected': False,
            'targets': [],
            'selection_required': False,
            'execution_authorized': False,
            'release_eligible': False,
        }

    targets = []
    for target_id, evidence in detected:
        spec = PLATFORM_ADAPTER_SPECS[target_id]
        host_ok = platform in spec.supported_hosts
        targets.append({
            'target_id': spec.target_id,
            'family': spec.family,
            'display_name': spec.display_name,
            'evidence': evidence,
            'supported_hosts': list(spec.supported_hosts),
            'host_platform': platform,
            'host_compatible': host_ok,
            'required_tools': list(spec.required_tools),
            'output_kinds': list(spec.output_kinds),
            'requires_windows_setup': spec.requires_windows_setup,
            'license_or_sdk_note': spec.license_or_sdk_note,
            'execution_authorized': False,
            'release_eligible': False,
        })

    return {
        'detected': True,
        'targets': targets,
        'selection_required': len(targets) > 1,
        'execution_authorized': False,
        'release_eligible': False,
    }
