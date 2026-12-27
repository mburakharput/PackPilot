"""Tests for wrapped project roots and nested manifest variations across all families."""
from __future__ import annotations

import io
from pathlib import Path
import zipfile
import pytest

from packpilot_core.modules.project_roots import resolve_project_root, zip_project_entries
from src.packaging.source_manifest_readers import decode_manifest, relevant_manifests


@pytest.mark.parametrize(
    'marker',
    [
        'meson.build',
        'build.ninja',
        'App.vbproj',
        'app.pro',
        'App.sln',
        'App.slnx',
        'composer.json',
        'Gemfile',
        'build.zig',
        'mix.exs',
        'stack.yaml',
        'App.dproj',
        'App.lpi',
        'app.cabal',
        'demo-1.0-1.rockspec',
        'demo.nimble',
    ],
)
def test_wrapped_folder_and_zip_root_resolution(tmp_path: Path, marker: str):
    wrapper = tmp_path / 'outer'
    inner = wrapper / 'repo-main'
    inner.mkdir(parents=True)
    (inner / marker).write_text('ok', encoding='utf-8')
    assert resolve_project_root(wrapper) == inner

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr(f'repo-main/{marker}', 'ok')
    buf.seek(0)
    with zipfile.ZipFile(buf, 'r') as z:
        prefix, entries = zip_project_entries(z)
    assert prefix.as_posix() == 'repo-main'
    assert any(p.as_posix() == marker for p in entries)


def test_relevant_manifests_discovers_nested_variations():
    paths = [
        'app/VERSION.txt',
        'desktop/packpilot-package.json',
        'packaging/windows-build.json',
        'sub/meson.build',
        'sub/build.ninja',
        'sub/build.zig',
        'sub/composer.json',
        'sub/Gemfile',
        'sub/mix.exs',
        'sub/demo.nimble',
        'sub/App.lpi',
        'sub/App.dproj',
        'sub/app.cabal',
        'sub/demo-1.0-1.rockspec',
    ]
    found = relevant_manifests(paths)
    for item in paths:
        assert item in found, f'Missing nested manifest: {item}'

    assert decode_manifest('sub/build.zig', b'pub fn build() {}') == 'pub fn build() {}'
    assert decode_manifest('sub/demo.nimble', b'version = "1.0.0"') == 'version = "1.0.0"'
    assert decode_manifest('sub/App.lpi', b'<CONFIG/>') == '<CONFIG/>'
    assert decode_manifest('app/VERSION.txt', b'1.2.3') == '1.2.3'
    assert decode_manifest('sub/composer.json', b'{"name":"demo/app"}') == {'name': 'demo/app'}


def test_declared_profile_reads_all_family_metadata_variations():
    from packpilot_core.modules.source_manifest_profile import declared_profile

    # Libretto-style: windows-build.json executable stem + app/main.py
    p_py = declared_profile(
        {'pyproject.toml', 'windows-build.json', 'VERSION.txt', 'app/main.py'},
        lambda n: {
            'pyproject.toml': {'tool': {'pytest': {}}},
            'windows-build.json': {'executable': 'Libretto.exe'},
            'VERSION.txt': '1.0.0',
            'app/main.py': '',
        }[n],
    )
    assert p_py['name'] == 'Libretto'
    assert p_py['version'] == '1.0.0'
    assert p_py['entry'] == 'app/main.py'

    # Meson C/C++
    p_meson = declared_profile(
        {'meson.build', 'src/main.cpp'},
        lambda n: "project('DemoCpp', 'cpp', version: '2.1.0')" if n == 'meson.build' else '',
    )
    assert p_meson['name'] == 'DemoCpp'
    assert p_meson['version'] == '2.1.0'

    # Go + Wails
    p_wails = declared_profile(
        {'go.mod', 'wails.json', 'main.go'},
        lambda n: {'info': {'productName': 'MyWails', 'productVersion': '1.4.0', 'companyName': 'Acme'}}
        if n == 'wails.json' else '',
    )
    assert p_wails['name'] == 'MyWails'
    assert p_wails['version'] == '1.4.0'
    assert p_wails['publisher'] == 'Acme'

    # Go + Fyne
    p_fyne = declared_profile(
        {'go.mod', 'FyneApp.toml', 'main.go'},
        lambda n: {'Details': {'Name': 'MyFyne', 'Version': '0.9.1', 'ID': 'com.acme.fyne'}}
        if n == 'FyneApp.toml' else '',
    )
    assert p_fyne['name'] == 'MyFyne'
    assert p_fyne['version'] == '0.9.1'
    assert p_fyne['app_id'] == 'com.acme.fyne'

    # Other languages
    assert declared_profile({'composer.json'}, lambda n: {'name': 'acme/web', 'version': '3.0.0'})['name'] == 'acme/web'
    p_ex = declared_profile({'mix.exs'}, lambda n: 'def project, do: [app: :demo_ex, version: "0.5.0"]')
    assert p_ex['name'] == 'demo_ex' and p_ex['version'] == '0.5.0'
    p_nim = declared_profile({'demo.nimble'}, lambda n: 'version = "1.2.3"')
    assert p_nim['name'] == 'demo' and p_nim['version'] == '1.2.3'
    p_hs = declared_profile({'app.cabal'}, lambda n: 'name: my-hs\nversion: 0.2.0\n')
    assert p_hs['name'] == 'my-hs' and p_hs['version'] == '0.2.0'
    assert declared_profile({'MyLaz.lpi'}, lambda n: '')['name'] == 'MyLaz'
    assert declared_profile({'MyDel.dproj'}, lambda n: '')['name'] == 'MyDel'
