"""Cross-technology verification: no build execution or network required."""
import json
from pathlib import Path
import pytest
from candidate_validation import preflight, verify_candidate, CandidateValidationError


def fake_pe(path):
    from tests.fixtures.pe_structure_fixture import structured_pe
    content = bytearray(structured_pe())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


@pytest.mark.parametrize('tech', ['python', 'electron', 'dotnet'])
def test_windows_outputs_verified_without_release_authorization(tmp_path, tech):
    fake_pe(tmp_path / 'App.exe')
    result = verify_candidate(tmp_path, tech)
    assert result['verified'] and not result['release_eligible']
    assert not result['signed'] and not result['published']
    assert result['files'][0]['sha256']


def test_bad_pe_rejected(tmp_path):
    (tmp_path / 'App.exe').write_bytes(b'not a PE')
    with pytest.raises(ValueError):
        verify_candidate(tmp_path, 'python')


def test_electron_rejects_only_unpacked_exe(tmp_path):
    fake_pe(tmp_path / 'win-unpacked' / 'App.exe')
    with pytest.raises(CandidateValidationError):
        verify_candidate(tmp_path, 'electron')


def test_nextjs_output_is_verified_as_web_not_installer(tmp_path):
    out = tmp_path / '.next'
    out.mkdir()
    (out / 'BUILD_ID').write_text('hash')
    result = verify_candidate(out, 'nextjs')
    assert result['output_kind'] == 'web-build-candidate'
    assert not result['release_eligible']
    with pytest.raises(CandidateValidationError):
        verify_candidate(out, 'nextjs', output_kind='electron-installer-candidate')


def test_node_static_site(tmp_path):
    (tmp_path / 'index.html').write_text('<p>ok</p>')
    assert verify_candidate(tmp_path, 'node')['verified']


def test_empty_output_and_links_are_rejected(tmp_path):
    with pytest.raises(CandidateValidationError):
        verify_candidate(tmp_path, 'dotnet')
    (tmp_path / 'example.js').write_text('a')
    outside = tmp_path.parent / 'outside-test.txt'
    outside.write_text('outside')
    (tmp_path / 'escape').symlink_to(outside)
    with pytest.raises(CandidateValidationError):
        verify_candidate(tmp_path, 'node')


def test_preflight_nextjs_lock_and_dependency(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'dependencies': {'next': '^16'}}))
    assert not preflight(tmp_path, 'nextjs')['ready']
    (tmp_path / 'package-lock.json').write_text('{}')
    assert preflight(tmp_path, 'nextjs')['ready']


def test_preflight_dotnet_requires_single_project(tmp_path):
    assert not preflight(tmp_path, 'dotnet')['ready']
    (tmp_path / 'App.csproj').write_text('<Project/>')
    assert preflight(tmp_path, 'dotnet')['ready']
    (tmp_path / 'Other.csproj').write_text('<Project/>')
    assert not preflight(tmp_path, 'dotnet')['ready']


def test_hash_changes_when_content_changes(tmp_path):
    f = tmp_path / 'index.html'
    f.write_text('a')
    a = verify_candidate(tmp_path, 'node')['inventory_sha256']
    f.write_text('b')
    b = verify_candidate(tmp_path, 'node')['inventory_sha256']
    assert a != b


def test_build_routes_share_candidate_validator():
    code = '\n'.join((Path(__file__).resolve().parents[2] / name).read_text('utf-8')
                     for name in ('src/packaging/generic_exe.py','packpilot_core/adapters/planned_builder.py','packpilot_core/adapters/python_builder.py'))
    assert "verify_candidate(artifact, 'python')" in code
    assert 'verify_candidate(folder, adapter, output_kind=kind)' in code
    assert "'web-build-candidate': [source / 'out', source / 'dist', source / 'build', source / '.next']" in code


def test_compact_progress_and_journal_actions_follow_current_layout():
    """Protect the current layout rather than an obsolete status-bar location."""
    code = '\n'.join((Path(__file__).resolve().parents[2] / name).read_text('utf-8')
                     for name in ('src/ui/operation_journal_setup.py', 'main.py', 'packpilot_core/ui/journal_progress_mixin.py'))
    assert 'progress_title_row.addWidget(self.progress_stage_count, 0, Qt.AlignRight)' in code
    assert 'self.statusBar().hide()' in code
    assert "self.log_toggle = QPushButton('Ayrıntılı günlük')" in code
    assert 'self.log_toggle.clicked.connect(self._toggle_log_height)' in code
    assert "self.detail_log_toggle.toggled.connect(self._set_detail_log_visible)" in code
    assert code.index('progress_column.addLayout(self._journal_progress_heading)') < code.index('compact_footer.addLayout(log_footer, 0)')
    assert 'self.operation_progress.setMaximumWidth(16777215)' in code
    method = code.split('    def _toggle_log_height(self):', 1)[1].split('    def ', 1)[0]
    assert 'toggle_detail_log(self)' in method
    assert 'QDialog(' not in method


def test_journal_toggle_executes_view_handler_without_dialog():
    """Exercise the button command's real state transition, with no Qt dependency."""
    from journal_actions import toggle_detail_log

    class FakeWindow:
        log_detail_visible = False
        def _set_detail_log_visible(self, visible):
            self.log_detail_visible = visible

    window = FakeWindow()
    toggle_detail_log(window)
    assert window.log_detail_visible is True
    toggle_detail_log(window)
    assert window.log_detail_visible is False


def test_cli_reports_failure_without_executing_build(tmp_path, capsys):
    from candidate_validation import main
    assert main(['dotnet', str(tmp_path)]) == 2
    result = json.loads(capsys.readouterr().out)
    assert not result['verified']
