"""Source-sending journal ownership and live selection transitions."""
import ast
import pathlib
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _method(module, name, method):
    tree = ast.parse((ROOT / module).read_text(encoding='utf-8'))
    node = next(item for item in tree.body if isinstance(item, ast.ClassDef) and item.name == name)
    return next(item for item in node.body if isinstance(item, ast.FunctionDef) and item.name == method)


def test_source_pr_has_priority_over_automatic_mode_ledger():
    code = (ROOT / 'packpilot_core/ui/journal_progress_mixin.py').read_text(encoding='utf-8')
    journal = code[code.index('    def _refresh_stage_journal('):code.index('    def _set_journal_stage_percent(')]
    assert "getattr(self, 'operation_kind', None) != 'github_source_pr'" in journal
    assert "source_pr_job = getattr(self, 'operation_kind', None) == 'github_source_pr'" in journal
    assert "if source_pr_job else" in journal
    assert "(self.usage_mode != 'automatic' or source_pr_job)" in journal
    footer = ast.unparse(_method('packpilot_core/ui/automatic_mode_mixin.py', 'AutomaticModeMixin', '_sync_automatic_substep_footer'))
    assert "getattr(self, 'operation_kind', None) == 'github_source_pr'" in footer


def test_source_selection_immediately_shows_verified_one_step_journal():
    node = _method('packpilot_core/ui/expert_source_mixin.py', 'ExpertSourceMixin', '_record_source_pr_selection')
    scope = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), 'extracted', 'exec'), scope)
    observed = []
    obj = SimpleNamespace(
        thread=None, _release_read_worker=None, _journal_cleanup_generation=0,
        _refresh_stage_journal=lambda result: observed.append(('refresh', result)),
        _update_compact_journal=lambda: observed.append(('visible',)),
    )
    assert scope[node.name](obj)
    assert obj.operation_kind == 'github_source_pr'
    assert obj._workflow_stage_plan == ('Kaynak dosyasını seç ve doğrula',)
    assert obj.operation_log_lines[0].startswith('[1] ')
    assert observed == [('refresh', 0), ('visible',)]


def test_repo_verification_has_its_own_source_pr_title():
    node = _method('main.py', 'MainWindow', '_begin_release_read')
    source = ast.unparse(node)
    assert "self.operation_kind = 'github_source_pr'" in source
    assert 'self.operation_description = title' in source
    assert 'self._workflow_stage_plan = (title,)' in source


def test_source_selection_records_real_path_validation_not_unverified_pr():
    node = _method('packpilot_core/ui/release_center_source_mixin.py', 'ReleaseCenterSourceMixin', '_accept_source_upload_path')
    text = ast.unparse(node)
    assert 'self._source_flow_verified.add(1)' in text
    assert "getattr(self.host, '_record_source_pr_selection', None)" in text
    assert text.index('self.source_folder.setText(str(path))') < text.index('recorder()')
