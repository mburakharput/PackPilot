"""Browser extension (Chromium MV3 / Firefox XPI) and Web/PWA/SSR/SSG contracts.

Implements Roadmap Phase 3 without imposing artificial Windows Setup EXEs on
extensions or web deliveries. All checks are read-only, link-safe, and fail closed.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from packpilot_core.errors import AdapterError
from packpilot_core.modules.path_safety import (
    has_reparse_or_link,
    normalize_relative_parts,
    reject_reparse_path,
)

_EXT_VERSION_RE = re.compile(r'^\d+(?:\.\d+){0,3}$')


def _safe_child_file(root: Path, rel: str) -> Path:
    parts = normalize_relative_parts(rel)
    candidate = root.joinpath(*parts)
    if not candidate.exists():
        raise AdapterError(f'Manifestte başvurulan dosya bulunamadı: {rel}')
    if has_reparse_or_link(candidate):
        raise AdapterError(f'Eklenti kaynağı güvensiz bağlantı içeriyor: {rel}')
    if not candidate.is_file():
        raise AdapterError(f'Manifestte başvurulan dosya bulunamadı: {rel}')
    return candidate


def _collect_manifest_references(manifest: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    icons = manifest.get('icons')
    if isinstance(icons, dict):
        refs.extend(v for v in icons.values() if isinstance(v, str) and v.strip())
    action = manifest.get('action') or manifest.get('browser_action')
    if isinstance(action, dict):
        popup = action.get('default_popup')
        if isinstance(popup, str) and popup.strip():
            refs.append(popup)
        default_icon = action.get('default_icon')
        if isinstance(default_icon, str) and default_icon.strip():
            refs.append(default_icon)
        elif isinstance(default_icon, dict):
            refs.extend(v for v in default_icon.values() if isinstance(v, str) and v.strip())
    background = manifest.get('background')
    if isinstance(background, dict):
        sw = background.get('service_worker')
        if isinstance(sw, str) and sw.strip():
            refs.append(sw)
        scripts = background.get('scripts')
        if isinstance(scripts, list):
            refs.extend(s for s in scripts if isinstance(s, str) and s.strip())
    content_scripts = manifest.get('content_scripts')
    if isinstance(content_scripts, list):
        for entry in content_scripts:
            if not isinstance(entry, dict):
                continue
            for field in ('js', 'css'):
                items = entry.get(field)
                if isinstance(items, list):
                    refs.extend(item for item in items if isinstance(item, str) and item.strip())
    options_page = manifest.get('options_page')
    if isinstance(options_page, str) and options_page.strip():
        refs.append(options_page)
    return sorted(set(refs))


def extension_package_format(manifest: dict[str, Any]) -> str:
    """Return 'xpi' for Firefox WebExtensions, else 'zip' for Chromium MV3."""
    bss = manifest.get('browser_specific_settings')
    if isinstance(bss, dict) and isinstance(bss.get('gecko'), dict):
        return 'xpi'
    return 'zip'


def inspect_extension_manifest(source: str | Path) -> dict[str, Any]:
    """Read-only validation for Chromium MV3 (ZIP) and Firefox (XPI) manifests."""
    root = reject_reparse_path(Path(source).expanduser().absolute())
    if not root.is_dir():
        raise AdapterError('Eklenti incelemesi için geçerli bir klasör gerekli.')
    manifest_path = root / 'manifest.json'
    if not manifest_path.exists() or has_reparse_or_link(manifest_path) or not manifest_path.is_file():
        raise AdapterError('Eklenti kök dizininde manifest.json bulunamadı.')
    if manifest_path.stat().st_size > 1024 * 1024:
        raise AdapterError('manifest.json boyut sınırını aşıyor.')
    try:
        manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError, UnicodeError) as exc:
        raise AdapterError('manifest.json okunamadı.') from exc
    if not isinstance(manifest, dict):
        raise AdapterError('manifest.json bir JSON nesnesi olmalı.')
    mv = manifest.get('manifest_version')
    pkg_format = extension_package_format(manifest)
    if pkg_format == 'zip' and mv != 3:
        raise AdapterError('Chromium eklenti paketlemesi Manifest V3 gerektirir.')
    if pkg_format == 'xpi' and mv not in (2, 3):
        raise AdapterError('Firefox eklenti manifest_version 2 veya 3 olmalı.')
    name = manifest.get('name')
    if not isinstance(name, str) or not name.strip():
        raise AdapterError('Eklenti adı (name) eksik.')
    version = manifest.get('version')
    if not isinstance(version, str) or not _EXT_VERSION_RE.fullmatch(version):
        raise AdapterError('Eklenti sürümü (version) geçersiz.')
    if pkg_format == 'xpi':
        gecko = manifest['browser_specific_settings']['gecko']
        if not isinstance(gecko.get('id'), str) or not gecko['id'].strip():
            raise AdapterError('Firefox XPI için browser_specific_settings.gecko.id gerekli.')
    references = _collect_manifest_references(manifest)
    for ref in references:
        _safe_child_file(root, ref)
    return {
        'name': name.strip(),
        'version': version,
        'manifest_version': mv,
        'target_browser': 'firefox' if pkg_format == 'xpi' else 'chromium',
        'package_format': pkg_format,
        'output_kind': 'extension-xpi' if pkg_format == 'xpi' else 'extension-zip',
        'referenced_files': references,
        'requires_windows_setup': False,
        'valid': True,
        'release_eligible': False,
    }


def classify_web_delivery(source: str | Path) -> dict[str, Any]:
    """Classify a web project as PWA, SSR, SSG, or static delivery contract."""
    root = reject_reparse_path(Path(source).expanduser().absolute())
    if not root.is_dir():
        raise AdapterError('Web teslimat analizi için geçerli bir klasör gerekli.')

    manifest_candidates = [
        name for name in ('manifest.webmanifest', 'public/manifest.webmanifest', 'public/manifest.json')
        if (root / name).is_file() and not has_reparse_or_link(root / name)
    ]
    sw_candidates = [
        name for name in ('sw.js', 'service-worker.js', 'public/sw.js', 'public/service-worker.js')
        if (root / name).is_file() and not has_reparse_or_link(root / name)
    ]
    is_pwa = bool(manifest_candidates and sw_candidates)

    has_next_standalone = (root / '.next' / 'standalone').is_dir()
    has_next_config = any((root / n).is_file() for n in ('next.config.js', 'next.config.mjs', 'next.config.ts'))
    has_server_dir = any((root / n).is_dir() for n in ('out', 'dist', 'build'))

    if has_next_standalone or (has_next_config and not (root / 'out').is_dir()):
        mode = 'ssr'
        output_kind = 'standalone-or-static-archive'
        output_dir = '.next/standalone' if has_next_standalone else '.next'
    elif is_pwa:
        mode = 'pwa'
        output_kind = 'web-archive'
        output_dir = next((n for n in ('dist', 'build', 'out') if (root / n).is_dir()), '.')
    elif has_server_dir:
        mode = 'ssg'
        output_kind = 'web-archive'
        output_dir = next(n for n in ('out', 'dist', 'build') if (root / n).is_dir())
    else:
        mode = 'static'
        output_kind = 'web-archive'
        output_dir = '.'

    return {
        'delivery_mode': mode,
        'output_kind': output_kind,
        'output_dir': output_dir,
        'is_pwa': is_pwa,
        'pwa_manifests': manifest_candidates,
        'service_workers': sw_candidates,
        'requires_windows_setup': False,
        'release_eligible': False,
    }
