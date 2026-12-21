"""Source selection display/drag-drop regression checks (no Qt dependency)."""
from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path
from source_path_display import SOURCE_PLACEHOLDER, format_source_selection

ROOT = Path(__file__).resolve().parents[1]
MAIN = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_page_builders.py', 'src/ui/main_workflow_actions.py', 'src/ui/source_drop_widgets.py')
)


def test_unselected_field_uses_requested_placeholder():
    assert SOURCE_PLACEHOLDER == 'Kaynak dosyası seç…'
    assert format_source_selection(None) == ''
    assert format_source_selection('') == ''
    assert MAIN.count('setPlaceholderText(SOURCE_PLACEHOLDER)') >= 2


def test_file_name_and_full_path_visible():
    path = r'C:\\Users\\Mehmet\\Downloads\\ornek.zip'
    # Path.name is host-platform dependent; real Windows resolves Windows paths.
    from pathlib import PureWindowsPath
    assert PureWindowsPath(path).name == 'ornek.zip'
    unix_path = '/home/user/Downloads/project.7z'
    assert format_source_selection(unix_path) == 'project.7z — /home/user/Downloads/project.7z'
    assert format_source_selection('/home/user/source') == 'source — /home/user/source'


def test_expert_and_automatic_views_format_selected_path():
    assert 'self.expert_source_path.setText(format_source_selection(chosen_path))' in MAIN
    assert "self.automatic_source_path.setText(Path(local_path).name if local_path else '')" in MAIN
    assert 'self.automatic_source_path.setToolTip(local_path' in MAIN
    assert 'self.expert_source_path.setToolTip(chosen_path or' in MAIN


def test_dropped_source_flows_through_validation_and_refresh():
    klass = MAIN.split('class AutomaticSourceDropField(',1)[1].split('class AutomaticSourceDropPage(',1)[0]
    assert 'self.sourceDropped.emit(selected)' in klass
    assert 'self.expert_source_path.sourceDropped.connect(self._accept_expert_local_source)' in MAIN
    assert 'self.automatic_source_path.sourceDropped.connect(self._accept_automatic_local_source)' in MAIN
    accept = MAIN.split('    def _accept_automatic_local_source(self, selected, *, independent=False):',1)[1].split('    def _choose_local_folder(self):',1)[0]
    assert 'path.exists()' in accept
    assert "self._set_source_mode('computer')" in accept
    assert 'refresh_source_identity(self)' in accept  # r232 targeted refresh avoids a full workflow rebuild
    assert 'self._local_source_entries[app] = str(entrypoint)' in accept


def test_expert_drop_preserves_independent_source_mode():
    handler = MAIN.split('def _accept_expert_local_source(', 1)[1].split('    def ', 1)[0]
    assert '_accept_automatic_local_source(selected, independent=True)' in handler
