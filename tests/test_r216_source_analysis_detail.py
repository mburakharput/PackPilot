from pathlib import Path
from source_intelligence_detail import GROUPS, presentation, summary_label

ROOT = Path(__file__).resolve().parents[1]


def fake_snapshot():
    return {'execution_authorized': False, 'technology': 'Python / PySide6',
            'evidence': [{'field': 'name', 'value': 'RunDows',
                          'source': 'pyproject.toml', 'rule': 'python.name'}],
            'conflicts': {'name': ['A', 'B']},
            'capabilities': {'groups': {
                'build': [{'field': 'package', 'value': 'PyInstaller',
                           'source': 'RunDows.spec', 'rule': 'python.pyinstaller'}],
                'security': [{'field': 'private_key', 'value': 'DO-NOT-DISPLAY',
                              'source': 'secrets.ini', 'rule': 'static.security'}]},
                'routing': {'detected_families': ['python']}}}


def test_all_twelve_groups_exactly_once_and_in_two_columns():
    result = presentation(fake_snapshot())
    assert len(GROUPS) == 12
    assert [g['key'] for g in result['groups']] == [g[0] for g in GROUPS]
    assert result['total'] == 3
    assert result['conflicts'] == 1 and result['technologies'] == 1
    ui = (ROOT / 'src/packaging/source_intelligence_detail.py').read_text(encoding='utf-8')
    assert 'i % 6, i // 6' in ui


def test_redacts_secret_and_does_not_confuse_not_found_with_verified_absent():
    result = presentation(fake_snapshot())
    assert 'DO-NOT-DISPLAY' not in str(result)
    assert result['groups'][8]['rows'][0]['value'] == '[gizli değer gösterilmez]'
    assert result['groups'][1]['status'] == 'not_found'
    assert result['groups'][0]['status'] == 'observed'


def test_untrusted_and_unavailable_snapshots_are_not_evidence():
    assert not presentation(None)['ready']
    assert not presentation({'execution_authorized': True, 'capabilities': {'groups': {}}})['ready']
    assert 'Henüz kanıt yok' in summary_label(presentation(None), selected=True)
    assert 'Kaynak seçilmedi' in summary_label(presentation(None), selected=False)
    assert 'İnceleniyor' in summary_label(presentation(None), selected=True, pending=True)
    assert 'başarısız' in summary_label(presentation(None), selected=True, error=True)


def test_reader_never_authorizes_build_signing_or_release():
    text = (ROOT / 'src/packaging/source_intelligence_detail.py').read_text(encoding='utf-8')
    assert 'execution_authorized' in text
    assert 'derleme, imza veya yayın onayı değildir' in text
    assert 'eval(' not in text and 'subprocess.' not in text and 'os.system(' not in text


def test_source_stage_inline_analysis_and_sticky_actions():
    layout = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    assert "outer.addWidget(analysis_panel.frame)" in layout
    assert "outer.addWidget(primary_widget)" in layout
    assert "analysis_panel = SourceAnalysisPanel(page)" in layout
    assert 'host.current_source_intelligence()' in layout
    assert "analysis_panel.update(host.current_source_intelligence()" in layout
