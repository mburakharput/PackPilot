"""r402: one local-only build approval gate from three existing views."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources, read_window_sources
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[2]


def test_all_three_views_use_same_reviewed_local_builder():
    main = read_window_sources(contract_anchor(__file__))
    release = read_release_sources(contract_anchor(__file__))
    expert = (ROOT / 'src/ui/expert_stage_controls.py').read_text(encoding='utf-8')
    layout = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    assert "if requested == 'patch_exe':" in main
    assert 'self._build_local_binary_patch_exe()' in main
    assert 'from local_binary_patch_ui import build_local_binary_patch_exe' in main
    assert 'from local_binary_patch_ui import build_local_binary_patch_exe' in release
    assert 'local_binary_patch_exe_button' in expert
    assert 'local_binary_patch_exe_button' in layout
    assert 'read_build_plan(path)' not in release  # single shared consent gate


def test_shared_gui_keeps_signature_verification_and_user_consent():
    ui = (ROOT / 'src/signing/local_binary_patch_ui.py').read_text(encoding='utf-8')
    assert "!= 'packpilot'" in ui
    assert 'read_build_plan(path)' in ui
    assert 'QMessageBox.question' in ui
    assert 'QMessageBox.Yes' in ui
    assert "'--confirm-local-build'" in ui
    assert 'host._launch(' in ui
    assert 'release_publish' not in ui
    assert 'install_patch' not in ui


def test_shared_gate_rejects_other_application_without_opening_picker(monkeypatch):
    import sys, types
    class FakeBox:
        Yes, No = 1, 2
        calls = []
        @classmethod
        def warning(cls, *args): cls.calls.append(args)
    class FakeFile:
        @staticmethod
        def getOpenFileName(*args): raise AssertionError('file chooser must not run')
    fake = types.ModuleType('PySide6.QtWidgets')
    fake.QMessageBox, fake.QFileDialog = FakeBox, FakeFile
    monkeypatch.setitem(sys.modules, 'PySide6.QtWidgets', fake)
    from local_binary_patch_ui import build_local_binary_patch_exe
    host = MagicMock()
    host.selected_application_id.return_value = 'kapcatch'
    assert build_local_binary_patch_exe(host) is False
    assert FakeBox.calls
    host._launch.assert_not_called()


def test_shared_gate_rejects_parallel_worker_without_build(monkeypatch):
    import sys, types
    class FakeBox:
        Yes, No = 1, 2
        @staticmethod
        def warning(*args): pass
    class FakeFile:
        @staticmethod
        def getOpenFileName(*args): raise AssertionError('file chooser must not run')
    fake = types.ModuleType('PySide6.QtWidgets')
    fake.QMessageBox, fake.QFileDialog = FakeBox, FakeFile
    monkeypatch.setitem(sys.modules, 'PySide6.QtWidgets', fake)
    from local_binary_patch_ui import build_local_binary_patch_exe
    host = MagicMock()
    host.selected_application_id.return_value = 'packpilot'
    host.thread = object()
    assert build_local_binary_patch_exe(host) is False
    host._launch.assert_not_called()
