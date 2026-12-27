"""r325: key search is pinned; automated publish preflight stays recoverable."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
import ast
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from signing_manager import fingerprint, SigningError
from signing_key_directory import find_matching_key

ROOT = Path(__file__).resolve().parents[2]


def _make_key(directory, name):
    k = Ed25519PrivateKey.generate()
    path = directory / name
    path.write_bytes(k.private_bytes(serialization.Encoding.PEM,
                                  serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()))
    return path, fingerprint(k)


def test_selected_directory_is_searched_by_independent_fingerprint(tmp_path):
    keys = tmp_path / 'keys'; keys.mkdir()
    expected, pin = _make_key(keys, 'real.key')
    _make_key(keys, 'other.key')
    config = tmp_path / 'sign.json'
    config.write_text(__import__('json').dumps({'keys': {}, 'key_directory': str(keys)}))
    assert find_matching_key(config, 'myapp', pin) == str(expected)
    assert find_matching_key(config, 'myapp', '0' * 64) is None


def test_ambiguous_matches_require_selection(tmp_path):
    keys = tmp_path / 'keys'; keys.mkdir()
    key, pin = _make_key(keys, 'a.key')
    (keys / 'copy.pem').write_bytes(key.read_bytes())
    config = tmp_path / 'sign.json'
    config.write_text(__import__('json').dumps({'keys': {}, 'key_directory': str(keys)}))
    with pytest.raises(SigningError, match='birden fazla'):
        find_matching_key(config, 'myapp', pin)


def test_never_select_symlink_or_outside_directory(tmp_path):
    keys = tmp_path / 'keys'; keys.mkdir()
    other = tmp_path / 'other'; other.mkdir()
    key, pin = _make_key(other, 'external.key')
    (keys / 'link.key').symlink_to(key)
    config = tmp_path / 'sign.json'
    config.write_text(__import__('json').dumps({'keys': {}, 'key_directory': str(keys)}))
    assert find_matching_key(config, 'myapp', pin) is None


def test_publish_worker_is_not_launched_on_missing_update_preflight():
    text = (ROOT / 'src/ui/release_preparation_dialog.py').read_text(encoding='utf8')
    tree = ast.parse(text)
    start = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'start_universal')
    body = ast.unparse(start)
    assert 'if not first_release and (not check_update_available(host, package, context)):' in body
    assert body.index('check_update_available(') < body.index('publication_windows_test_args(host, context, typed)', body.index('if not first_release'))



def test_compact_journal_does_not_compose_previous_sections():
    text = read_window_sources(contract_anchor(__file__))
    portion = text[text.index('    def _refresh_stage_journal('):text.index('    def _refresh_stage_journal(')+5500]
    assert 'stages = compose(' not in portion
    assert 'self._current_journal_stages = stages' in portion
    assert "_automatic_full_log_history" in text
