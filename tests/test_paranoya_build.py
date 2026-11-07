from pathlib import Path
from types import SimpleNamespace
import pytest
import paranoya_build
from catalog import VERIFIED_BUILD
from workflow import commands


def setup(tmp):
    for n in paranoya_build.REQUIRED:
        p=tmp/n;p.parent.mkdir(exist_ok=True,parents=True);p.write_text('#define AppVersion "1.2.3"' if n.endswith('.iss') else 'x')
    compiler=tmp/'ISCC.exe';compiler.write_text('x')
    return compiler


def test_paranoya_recipe_enabled(tmp_path):
    assert 'paranoya' in VERIFIED_BUILD
    assert len(commands('paranoya',tmp_path)) == 4


def test_plan(tmp_path):
    compiler=setup(tmp_path)
    version, steps=paranoya_build.plan(tmp_path,compiler=compiler,windows=True)
    assert version=='1.2.3'
    assert 'unittest' in steps[0][0]
    assert 'PyInstaller' in steps[1][0]
    assert 'ISCC.exe' in steps[2][0][0]


def test_wrong_version(tmp_path):
    compiler=setup(tmp_path)
    with pytest.raises(ValueError,match='Sürüm uyuşmazlığı'):
        paranoya_build.plan(tmp_path,'2.0.0',compiler=compiler,windows=True)


def test_missing_file(tmp_path):
    compiler=setup(tmp_path)
    (tmp_path/'ParaNoya.spec').unlink()
    with pytest.raises(ValueError,match='Eksik'):
        paranoya_build.plan(tmp_path,compiler=compiler,windows=True)


def test_build_blocked_non_windows(tmp_path):
    compiler=setup(tmp_path)
    with pytest.raises(RuntimeError,match='Windows'):
        paranoya_build.plan(tmp_path,compiler=compiler,windows=False)
