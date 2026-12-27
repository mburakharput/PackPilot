"""Visible, explicit signing methods; independent of a Qt display server."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]
STAGE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
MAIN = read_window_sources(contract_anchor(__file__))


def test_three_methods_are_always_visible_on_sign_stage():
    assert "buttons[0].setText('Son derlemeyi imzala')" in STAGE
    assert "QPushButton('Önceki derlemeyi seç')" in STAGE
    assert "QPushButton('Dış paketi imzala')" in STAGE
    assert "section['primary'].addLayout(sign_method_row)" in STAGE
    assert "section['primary'].addWidget(section['signing_requirement'])" in STAGE


def test_buttons_call_distinct_safe_code_paths():
    assert "host._sign_package('previous')" in STAGE
    assert "host._sign_package('external')" in STAGE
    assert "return self._sign_package('current')" in MAIN
    assert "if method == 'external':" in MAIN
    assert "return self._sign_external_package()" in MAIN
    assert "force_recovery = method == 'previous'" in MAIN
    assert "if method not in ('current', 'previous', 'external'):" in MAIN
    assert "'Paket imzalama yöntemi'" not in MAIN


def test_buttons_disabled_during_a_running_worker():
    assert "method_button.setEnabled(host.thread is None)" in STAGE
    assert "button.setEnabled(host.thread is None)" in STAGE


def test_source_is_valid_python():
    ast.parse(STAGE)
    ast.parse(MAIN)
