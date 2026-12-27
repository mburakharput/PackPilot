"""r326: GitHub draft/published view and continuation safety contracts."""
from tests.helpers.paths import contract_anchor
from pathlib import Path
from ui_contract_sources import read_contract_module
import ast
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from release_center_version_views import filtered_versions, version_count_label


def _records():
    return [
        {'version':'1.3.26', 'draft':True, 'tag':'PackPilot-v1.3.26'},
        {'version':'1.3.25', 'draft':False, 'tag':'PackPilot-v1.3.25'},
    ]


def test_each_filter_uses_exact_records():
    all_items = _records()
    assert len(filtered_versions(all_items, 0)) == 2
    assert [r['version'] for r in filtered_versions(all_items, 1)] == ['1.3.26']
    assert [r['version'] for r in filtered_versions(all_items, 2)] == ['1.3.25']


def test_only_draft_does_not_claim_published_count():
    drafts = _records()[:1]
    assert '0 kayıt' in version_count_label(drafts, 2)
    assert '1 taslak' in version_count_label(drafts, 2)
    assert '1 kayıt' in version_count_label(drafts, 1)


def test_only_published_does_not_claim_draft_count():
    published = _records()[1:]
    assert '0 kayıt' in version_count_label(published, 1)
    assert '1 yayımlanmış' in version_count_label(published, 1)


def test_empty_list_and_invalid_filter():
    assert 'bulunamadı' in version_count_label([], 2)
    import pytest
    with pytest.raises(ValueError):
        filtered_versions([], 99)


def test_gui_keeps_fixed_primary_table_and_filtered_details():
    source = read_contract_module(contract_anchor(__file__), 'release_center_panel.py')
    ast.parse(source)
    assert 'self.versions_table = selected[\'table\']' not in source
    assert '_show_filtered_version_details' in source
    assert 'version_count_label(self._version_records, mode)' in source
    assert "self._draft_selection_changed()\n        if self.versions_app.currentData() != previous_app:" in source


def test_draft_publication_never_bypasses_ownership_or_user_consent():
    source = read_contract_module(contract_anchor(__file__), 'release_center_panel.py')
    method = source.split('    def _resume_selected_draft(', 1)[1].split('    def _render_versions(', 1)[0]
    assert 'matching_jobs(jobs, record, state)' in method
    assert "require_reviewed_candidate(candidate, app=app, version=record['version'])" in method
    assert 'QMessageBox.question(' in method
    assert 'self.host._publish_release_job()' in method
    assert 'self.host._verify_release_draft()' in method
