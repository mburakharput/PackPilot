"""Selected draft identity, cached universal evidence and exact copy/approval gates."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources
from pathlib import Path
import ast
import copy
from types import SimpleNamespace
import sys
import pytest

from release_draft_recovery import matching_pending_drafts

ROOT = Path(__file__).resolve().parents[2]
DIGEST = 'a' * 64
REPO = 'owner/releases'
TAG = 'MediAsist-v10.29.0'
APPROVAL = f'PUBLISH {REPO} {TAG} ' + 'b' * 64
RECORD = {'id': 17, 'draft': True, 'repository': REPO, 'tag': TAG, 'version': '10.29.0'}
APP = 'mediasist'


def config():
    return {'pending_release_candidates': [{'app': APP, 'artifact': 'MediAsist.exe', 'sha256': DIGEST, 'automatic': True}],
            'release_draft_links': {f'{APP}:{DIGEST}': {'sha256': DIGEST, 'repository': REPO, 'tag': TAG, 'approval_text': APPROVAL}}}


def test_exact_pending_universal_draft_found_without_source_selection():
    original = config()
    previous = copy.deepcopy(original)
    results = matching_pending_drafts(original, APP, RECORD)
    assert len(results) == 1 and results[0]['sha256'] == DIGEST
    assert results[0]['automatic'] is False
    assert results[0]['selected_draft']['approval_text'] == APPROVAL
    assert original == previous


@pytest.mark.parametrize('patch', [{'repository':'wrong/repo'}, {'tag':'Other-v1.0.0'}, {'draft':False}, {'id':'17'}])
def test_unrelated_remote_records_are_not_eligible(patch):
    assert not matching_pending_drafts(config(), APP, {**RECORD, **patch})


def test_wrong_app_or_cached_approval_rejected():
    assert not matching_pending_drafts(config(), 'packpilot', RECORD)
    state = config()
    state['release_draft_links'][f'{APP}:{DIGEST}']['approval_text'] = APPROVAL.replace(TAG, 'Other-v1.0.0')
    assert not matching_pending_drafts(state, APP, RECORD)


def test_bind_draft_context_after_selection_without_requiring_main_screen(monkeypatch):
    source = ast.parse(read_release_sources(contract_anchor(__file__)))
    method = next(n for n in ast.walk(source) if isinstance(n, ast.FunctionDef) and n.name == '_bind_draft_application')
    namespace = {}
    exec(compile(ast.Module(body=[method], type_ignores=[]), '<bind>', 'exec'), namespace)
    class Field:
        value = '1.3.24'
        def text(self): return self.value
        def setText(self, value): self.value = value
    host = SimpleNamespace(app='packpilot', version=Field())
    host.selected_application_id = lambda: host.app
    def select(host, categories, app, version):
        host.app = app
        host.version.setText(version)
    monkeypatch.setitem(sys.modules, 'release_preparation_dialog', SimpleNamespace(select_application=select))
    panel = SimpleNamespace(host=host)
    namespace['_bind_draft_application'](panel, APP, RECORD['version'])
    assert host.app == APP and host.version.text() == '10.29.0'
    assert panel._versions_local_choice


def test_dialog_copy_does_not_accept_or_autofill():
    tree = ast.parse((ROOT/'src/ui/release_preparation_dialog.py').read_text(encoding='utf8'))
    dialog = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'PublicationApprovalDialog')
    copy_method = next(n for n in ast.walk(dialog) if isinstance(n, ast.FunctionDef) and n.name == 'copy_expected')
    copy_text = ast.unparse(copy_method)
    assert 'QApplication.clipboard().setText(expected)' in copy_text
    assert '.accept(' not in copy_text and 'self.input' not in copy_text
    prompt = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'ask_publication_approval')
    assert 'not ok or typed != expected' in ast.unparse(prompt)


def test_real_qt_dialog_copy_and_explicit_confirmation():
    pytest.importorskip('PySide6')
    import os
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication, QPushButton, QDialogButtonBox
    from release_preparation_dialog import PublicationApprovalDialog
    app = QApplication.instance() or QApplication([])
    dialog = PublicationApprovalDialog(None, 'Test', APPROVAL)
    copy_button = next(b for b in dialog.findChildren(QPushButton) if b.text() == 'Kopyala')
    ok = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok)
    assert not ok.isEnabled()
    copy_button.click()
    assert app.clipboard().text() == APPROVAL
    assert not dialog.input.text() and not ok.isEnabled()
    dialog.input.setText(APPROVAL + ' ')
    assert not ok.isEnabled()
    dialog.input.setText(APPROVAL)
    assert ok.isEnabled()
    dialog.reject()
