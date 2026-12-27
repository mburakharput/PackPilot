"""Unit tests for sub-technology labels across all 8 main families."""
from __future__ import annotations

import json
from pathlib import Path

from packpilot_core.modules.project_technology_label import local_label


def test_python_sublabels(tmp_path: Path):
    py_ctk = tmp_path / 'py-ctk'
    py_ctk.mkdir()
    (py_ctk / 'requirements.txt').write_text('customtkinter==5.2.2\n', encoding='utf-8')
    assert local_label(py_ctk, 'python') == 'Python + CustomTkinter'

    py_api = tmp_path / 'py-api'
    py_api.mkdir()
    (py_api / 'requirements.txt').write_text('fastapi>=0.115\n', encoding='utf-8')
    assert local_label(py_api, 'python') == 'Python + FastAPI'


def test_js_dotnet_rust_cpp_java_go_flutter_sublabels(tmp_path: Path):
    js = tmp_path / 'js'
    js.mkdir()
    (js / 'package.json').write_text(json.dumps({'dependencies': {'vue': '^3.5'}}), encoding='utf-8')
    assert local_label(js, 'node') == 'Vue'

    dn = tmp_path / 'dn'
    dn.mkdir()
    (dn / 'App.csproj').write_text('<Project><PropertyGroup><UseWPF>true</UseWPF></PropertyGroup></Project>', encoding='utf-8')
    assert local_label(dn, 'dotnet') == '.NET + WPF'

    fs = tmp_path / 'fs'
    fs.mkdir()
    (fs / 'App.fsproj').write_text('<Project/>', encoding='utf-8')
    assert local_label(fs, 'dotnet') == '.NET + F#'

    rs = tmp_path / 'rs'
    rs.mkdir()
    (rs / 'Cargo.toml').write_text('[package]\nname="x"\n[dependencies]\nslint="1"\n', encoding='utf-8')
    assert local_label(rs, 'rust') == 'Rust + Slint'

    cpp = tmp_path / 'cpp'
    cpp.mkdir()
    (cpp / 'meson.build').write_text("project('demo', 'cpp')", encoding='utf-8')
    assert local_label(cpp, 'cpp') == 'C/C++ + Meson'

    jv = tmp_path / 'jv'
    jv.mkdir()
    (jv / 'build.gradle.kts').write_text('', encoding='utf-8')
    assert local_label(jv, 'java') == 'Java / Kotlin + Gradle'

    go = tmp_path / 'go'
    go.mkdir()
    (go / 'go.mod').write_text('module x\n', encoding='utf-8')
    (go / 'wails.json').write_text('{}', encoding='utf-8')
    assert local_label(go, 'go') == 'Go + Wails'

    fl = tmp_path / 'fl'
    (fl / 'windows').mkdir(parents=True)
    assert local_label(fl, 'flutter') == 'Flutter Windows'
