"""r222 source-sending chain guards; non-Qt source-level contracts."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE = read_release_sources(contract_anchor(__file__))


def test_source_and_target_compact_side_by_side():
    assert "source_target_row = QHBoxLayout()" in CODE
    assert 'source_target_row.addWidget(source_card, 1)' in CODE
    assert 'source_target_row.addWidget(target_card, 1)' in CODE
    assert "self.source_folder_choose_button = QPushButton('Dosya seç…')" in CODE
    assert 'sourceDropped.connect(self._accept_source_upload_path)' in CODE
    ast.parse(CODE)


def test_source_pr_chain_is_reachable_without_other_menu():
    page = CODE.split('    def _make_source_tab(self):', 1)[1].split('    def _make_pr_management_tab(self):', 1)[0]
    assert "self.source_chain_refresh_button = QPushButton('PR listesini yenile')" in page
    assert "self.source_chain_ready_button = QPushButton('İncelemeye hazır yap')" in page
    assert "self.source_chain_merge_button = QPushButton('Ana depoya birleştir')" in page
    assert "self._source_pr_action('merge', from_chain=True)" in page
    assert "self._source_pr_action('ready', from_chain=True)" in page


def test_r219_stale_draft_does_not_block_merge():
    method = CODE.split('    def _source_pr_action(self, action, *, from_chain=False):', 1)[1].split('    def _sync_source_application_selector(', 1)[0]
    assert "if action == 'merge' and record.get('state') != 'OPEN':" in method
    assert "record.get('state') != 'OPEN' or record.get('isDraft')" not in method
    assert "str(root / 'src' / 'github' / 'github_pr_merge.py')" in method
    assert "'--expected-sha', sha, '--expected-repo', repo" in method
    assert "QMessageBox.question(self, 'GitHub PR işlem onayı'" in method
    merge = (ROOT / 'src/github/github_pr_merge.py').read_text('utf-8')
    assert 'assess' in merge or 'gate' in merge


def test_list_context_and_explicit_step_only():
    assert 'self._populate_source_chain_pr(app, repo, records)' in CODE
    assert 'self._source_pr_refresh()' in CODE
    assert "self.source_chain_note.setText('İşlem başlatıldı." in CODE
    assert 'self._set_source_active_step(5 if action == \'ready\' else 6)' in CODE
