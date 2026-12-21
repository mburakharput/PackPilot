"""r271: list-level filters, grounded version, and conditional actions."""
from registered_app_view import project_matches, project_version, sort_projects
from pathlib import Path


def _project(slug, *, kind='windows', technology='', version=''):
    return {'id': slug, 'name': slug, 'display_name': slug,
            'kind': kind, 'repository': f'acme/{slug}',
            'source_facts': {'technology': technology, 'version': version}}


def test_selection_filters_use_ids_and_dont_mutate_registry():
    windows = _project('alpha', technology='Python + PySide6', version='1.2.3')
    extension = _project('beta', kind='extension', technology='JavaScript')
    assert project_matches(windows, 'ALPHA', 'all', '')
    assert project_matches(windows, '1.2.3', 'windows', 'Python + PySide6')
    assert not project_matches(windows, '', 'extension', '')
    assert not project_matches(extension, '', 'windows', '')
    assert not project_matches(extension, '', 'all', 'Python + PySide6')
    assert windows['id'] == 'alpha'


def test_versions_are_only_from_source_evidence():
    assert project_version(_project('alpha', version='2.1.0')) == '2.1.0'
    assert project_version({'id': 'beta', 'name': 'beta'}) == ''
    assert project_version({'source_facts': {'version': None}}) == ''


def test_sort_preserves_contiguous_groups_in_reverse():
    values = [_project('z'), _project('b', kind='extension'), _project('a'),
              _project('c', kind='extension')]
    assert [p['id'] for p in sort_projects(values, 'name_desc')] == ['z', 'a', 'c', 'b']
    assert [p['id'] for p in sort_projects(values, 'name')] == ['a', 'z', 'b', 'c']
    assert [p['id'] for p in sort_projects(values, 'kind')] == ['a', 'z', 'b', 'c']


def test_presentational_controls_and_no_fabricated_last_updated():
    source = (Path(__file__).resolve().parents[1] / 'src/ui/recovery_panel.py').read_text('utf-8')
    assert 'self.selected_project_panel.setVisible(selected)' in source
    assert 'self.projects.setCurrentRow(-1)' in source
    assert "('all', 'Tümü'), ('windows', 'Windows'), ('extension', 'Eklenti')" in source
    assert "('Sürüm', 2)" in source
    assert "sync_button = QPushButton('Yenile')" in source
    assert "project_layout.addWidget(self.selected_project_panel)" in source
    assert "sync_row.addWidget(self.sync_github_button)" not in source
    assert 'Son Güncelleme' not in source
