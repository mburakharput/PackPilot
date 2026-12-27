"""Unit tests for Roadmap Phase 2 planned_builder wiring & Phase 3 extension/web adapters."""
from __future__ import annotations

import json
from pathlib import Path
import pytest

from packpilot_core.adapters.extension_and_web import (
    classify_web_delivery,
    inspect_extension_manifest,
)
from packpilot_core.errors import AdapterError


def test_chromium_mv3_manifest_valid(tmp_path: Path):
    ext = tmp_path / 'chrome-ext'
    ext.mkdir()
    (ext / 'popup.html').write_text('<h1>Hi</h1>', encoding='utf-8')
    (ext / 'sw.js').write_text('console.log("ok")', encoding='utf-8')
    (ext / 'manifest.json').write_text(
        json.dumps({
            'manifest_version': 3,
            'name': 'Demo MV3',
            'version': '1.2.3',
            'action': {'default_popup': 'popup.html'},
            'background': {'service_worker': 'sw.js'},
        }),
        encoding='utf-8',
    )
    info = inspect_extension_manifest(ext)
    assert info['valid'] is True
    assert info['target_browser'] == 'chromium'
    assert info['package_format'] == 'zip'
    assert info['output_kind'] == 'extension-zip'
    assert info['requires_windows_setup'] is False
    assert info['release_eligible'] is False
    assert info['referenced_files'] == ['popup.html', 'sw.js']


def test_chromium_mv2_rejected(tmp_path: Path):
    ext = tmp_path / 'chrome-mv2'
    ext.mkdir()
    (ext / 'manifest.json').write_text(
        json.dumps({'manifest_version': 2, 'name': 'Old', 'version': '1.0'}),
        encoding='utf-8',
    )
    with pytest.raises(AdapterError, match='Manifest V3'):
        inspect_extension_manifest(ext)


def test_firefox_xpi_manifest_valid_and_requires_gecko_id(tmp_path: Path):
    ext = tmp_path / 'fx-ext'
    ext.mkdir()
    (ext / 'bg.js').write_text('// ok', encoding='utf-8')
    (ext / 'manifest.json').write_text(
        json.dumps({
            'manifest_version': 3,
            'name': 'Demo Firefox',
            'version': '2.0.0',
            'background': {'scripts': ['bg.js']},
            'browser_specific_settings': {'gecko': {'id': 'demo@example.org'}},
        }),
        encoding='utf-8',
    )
    info = inspect_extension_manifest(ext)
    assert info['target_browser'] == 'firefox'
    assert info['package_format'] == 'xpi'
    assert info['output_kind'] == 'extension-xpi'

    (ext / 'manifest.json').write_text(
        json.dumps({
            'manifest_version': 3,
            'name': 'Demo Firefox',
            'version': '2.0.0',
            'browser_specific_settings': {'gecko': {}},
        }),
        encoding='utf-8',
    )
    with pytest.raises(AdapterError, match='gecko.id'):
        inspect_extension_manifest(ext)


def test_extension_missing_reference_rejected(tmp_path: Path):
    ext = tmp_path / 'missing-ref'
    ext.mkdir()
    (ext / 'manifest.json').write_text(
        json.dumps({
            'manifest_version': 3,
            'name': 'Broken',
            'version': '1.0.0',
            'action': {'default_popup': 'does-not-exist.html'},
        }),
        encoding='utf-8',
    )
    with pytest.raises(AdapterError, match='does-not-exist.html'):
        inspect_extension_manifest(ext)


def test_web_delivery_classification(tmp_path: Path):
    pwa = tmp_path / 'pwa'
    pwa.mkdir()
    (pwa / 'manifest.webmanifest').write_text('{}', encoding='utf-8')
    (pwa / 'sw.js').write_text('', encoding='utf-8')
    assert classify_web_delivery(pwa)['delivery_mode'] == 'pwa'

    ssr = tmp_path / 'ssr'
    (ssr / '.next' / 'standalone').mkdir(parents=True)
    assert classify_web_delivery(ssr)['delivery_mode'] == 'ssr'
    assert classify_web_delivery(ssr)['output_kind'] == 'standalone-or-static-archive'

    ssg = tmp_path / 'ssg'
    (ssg / 'dist').mkdir(parents=True)
    assert classify_web_delivery(ssg)['delivery_mode'] == 'ssg'
    assert classify_web_delivery(ssg)['output_dir'] == 'dist'

    static = tmp_path / 'static'
    static.mkdir()
    (static / 'index.html').write_text('<h1>Static</h1>', encoding='utf-8')
    assert classify_web_delivery(static)['delivery_mode'] == 'static'
