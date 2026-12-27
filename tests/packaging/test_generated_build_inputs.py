"""r145: in-place generated PyInstaller specs are not original project code."""
from pathlib import Path
import pytest
from local_source_prepare import _file_manifest
from generic_job_evidence import record_build_generated_changes, recheck_inputs

SPEC = "# -*- mode: python ; coding: utf-8 -*-\na = Analysis(['main.py'])\nexe = EXE(a)\n"

def context(tmp_path):
    src = tmp_path / 'src'; (src / 'desktop').mkdir(parents=True)
    (src / 'desktop' / 'Kapcatch.spec').write_text(SPEC + '# original\n')
    (src / 'main.py').write_text('print(42)')
    (src / 'release-config.json').write_text('{"version":"1.0.0"}')
    files, _ = _file_manifest(src)
    return src, {'source': src, 'files': files, 'technology': 'source-windows-setup'}

def test_pyinstaller_rewrite_registered_after_build(tmp_path):
    src, ctx = context(tmp_path)
    (src / 'desktop' / 'Kapcatch.spec').write_text(SPEC + '# generated\n')
    with pytest.raises(ValueError, match='Kapcatch.spec'): recheck_inputs(ctx)
    record_build_generated_changes(ctx)
    recheck_inputs(ctx)
    assert ctx['files']['desktop/Kapcatch.spec']['sha256'] != ctx['controlled_generated']['desktop/Kapcatch.spec']['sha256']

def test_generated_file_modified_again_fails(tmp_path):
    src, ctx = context(tmp_path)
    spec = src / 'desktop' / 'Kapcatch.spec'
    spec.write_text(SPEC + '# generated\n')
    record_build_generated_changes(ctx)
    spec.write_text(SPEC + '# tampered\n')
    with pytest.raises(ValueError, match='Kapcatch.spec'): recheck_inputs(ctx)

def test_arbitrary_config_edits_remain_blocked(tmp_path):
    src, ctx = context(tmp_path)
    (src / 'desktop' / 'Kapcatch.spec').write_text(SPEC + '# generated\n')
    (src / 'release-config.json').write_text('{"version":"9.9.9"}')
    with pytest.raises(ValueError, match='release-config.json'): record_build_generated_changes(ctx)

def test_code_modifications_remain_blocked(tmp_path):
    src, ctx = context(tmp_path)
    (src / 'main.py').write_text('print(0)')
    with pytest.raises(ValueError, match='main.py'): record_build_generated_changes(ctx)

def test_unrecognized_spec_rewrite_is_not_trusted(tmp_path):
    src, ctx = context(tmp_path)
    (src / 'desktop' / 'Kapcatch.spec').write_text('import os; os.system("bad")')
    with pytest.raises(ValueError, match='doğrulanamayan'): record_build_generated_changes(ctx)

def test_not_enabled_for_other_technologies(tmp_path):
    src, ctx = context(tmp_path)
    ctx['technology'] = 'node'
    (src / 'desktop' / 'Kapcatch.spec').write_text(SPEC + '# generated\n')
    record_build_generated_changes(ctx)
    with pytest.raises(ValueError, match='Kapcatch.spec'): recheck_inputs(ctx)
