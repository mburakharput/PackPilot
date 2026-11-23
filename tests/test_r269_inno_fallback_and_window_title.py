"""Product-neutral Inno Setup literal fallback and dynamic title tests."""
import re
from pathlib import Path

from source_windows_recipe import _literal_defines, inno_settings, installer_identity
from source_profile_core import resolve_card_profile, card_manifest_priority, identity_backfill_candidates


PARANOYA_STYLE = '#ifndef AppVersion\n  #define AppVersion "1.2.5.3"\n#endif\n[Setup]\nAppName=ParaNoya\nAppVersion={#AppVersion}\nAppPublisher=mburakharput\nSetupIconFile=..\\assets\\paranoya.ico\n'


def test_inno_ifndef_literal_version_is_read():
    profile = installer_identity(PARANOYA_STYLE, inno_settings(PARANOYA_STYLE), environment={})
    assert profile['version'] == '1.2.5.3'
    assert profile['name'] == 'ParaNoya'


def test_inno_ifndef_guard_does_not_override_existing_define():
    source = '#define AppVersion "5.1.0"\n' + PARANOYA_STYLE
    assert installer_identity(source, inno_settings(source), environment={})['version'] == '5.1.0'


def test_inno_ifdef_and_else_guard_are_literal_only():
    source = '#define Active "yes"\n#ifdef Active\n#define AppVersion "2.0.0"\n#else\n#define AppVersion "9.9.9"\n#endif'
    assert _literal_defines(source, {})[0]['AppVersion'] == '2.0.0'
    source = '#ifdef Unknown\n#define AppVersion "9.9.9"\n#else\n#define AppVersion "2.0.0"\n#endif'
    assert _literal_defines(source, {})[0]['AppVersion'] == '2.0.0'


def test_unsafe_preprocessor_expression_remains_ignored():
    source = '#if GetEnv("SHELL")\n#define AppVersion "9.9.9"\n#endif'
    assert 'AppVersion' not in _literal_defines(source, {'SHELL': 'abc'})[0]


def test_source_neutral_local_and_staged_github_read_same_inno_version():
    paths = {'installer/ParaNoya.iss','ParaNoya.spec','requirements.txt',
             'ailefinans.py','assets/paranoya.ico'}
    decoded = {'installer/ParaNoya.iss': PARANOYA_STYLE,
               'ParaNoya.spec': '', 'requirements.txt': 'PySide6',
               'ailefinans.py': ''}
    local = resolve_card_profile(paths, lambda path: decoded[path])
    assert local['version'] == '1.2.5.3'
    initial = card_manifest_priority(paths)
    assert 'installer/ParaNoya.iss' not in initial
    missing = identity_backfill_candidates(paths, already=initial, missing={'version'})
    assert 'installer/ParaNoya.iss' in missing
    staged = set(initial)
    staged.update(missing)
    github = resolve_card_profile(paths, lambda path: decoded[path] if path in staged else (_ for _ in ()).throw(KeyError(path)))
    assert github['version'] == local['version']


def test_window_title_reads_current_version_instead_of_legacy_r88():
    code = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
    assert 'self.setWindowTitle(f\'{APP_NAME} {self._installed_version()} — Çalışma Alanı\')' in code
    assert "APP_NAME + ' r88 — Çalışma Alanı'" not in code
