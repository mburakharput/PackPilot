"""Read-only contracts for reachable repository verification in PR source page."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_source_pr_page_exposes_app_selection_next_to_verify():
    src = read_release_sources(contract_anchor(__file__))
    tree = ast.parse(src)
    assert tree
    assert "self.source_app_choice = QComboBox()" in src
    assert "self.source_app_choice.currentIndexChanged.connect(self._source_application_changed)" in src
    assert "self.source_repo_verify_button.clicked.connect(self._verify_private_source_repository)" in src
    assert "self._sync_source_application_selector()" in src
    assert "self.source_repo_verify_button.setEnabled(\n            self._private_repo_check_worker is None and self.host.thread is None)" in src
    assert "self.source_app_choice.setFocus()" in src
    assert 'Kayıtlı uygulamaları yenileyin.' in src


def test_repository_verification_is_read_only_and_final_gate_remains():
    src = (ROOT / 'src/github/local_github_pr.py').read_text(encoding='utf-8')
    tree = ast.parse(src)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
              and n.name == 'verify_private_source_repository')
    code = ast.get_source_segment(src, fn)
    assert "run('gh', 'auth', 'status'" in code
    assert "run('gh', 'api', 'repos/' + repo" in code
    assert "metadata.get('private') is not True" in code
    assert "'gh', 'push'" not in code
    assert "'gh', 'pr'" not in code
    prepare = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                   and n.name == 'prepare_local_pr')
    assert 'verify_private_source_repository(app, expected_repository=repo)' in ast.get_source_segment(src, prepare)
