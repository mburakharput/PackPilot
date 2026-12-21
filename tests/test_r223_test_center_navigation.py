"""r223 — standalone Test Center and renamed Expert project stage."""
from pathlib import Path
from navigation_structure import NAVIGATION_GROUPS, group_for

ROOT = Path(__file__).resolve().parents[1]

def read(name):
    return (ROOT / name).read_text(encoding='utf8')

def test_main_menu_has_standalone_test_center_after_expert():
    keys = [group for group, _, _ in NAVIGATION_GROUPS]
    assert keys.index('test-center') == keys.index('manual') + 1
    assert group_for('tests-home') == 'test-center'
    assert group_for('tests-security') == 'test-center'

def test_expert_test_stage_renamed_without_changing_route_or_order():
    from navigation_structure import NAVIGATION_GROUPS
    expert = next(children for group, _, children in NAVIGATION_GROUPS if group == 'manual')
    assert ('expert-test', 'Proje Testleri') in expert
    stages = read('src/ui/expert_stage_layout.py') + '\n' + read('packpilot_core/ui/stage_chrome.py')
    assert "(2, 'expert-test', 'Proje Testleri'" in stages
    assert "'expert-test': 'Proje testlerini ve sonuçlarını incele.'" in read('src/ui/expert_chooser_card.py')

def test_chooser_matches_approved_expert_cards_and_reuses_existing_windows_center():
    source = read('src/ui/test_center_workspace.py')
    assert 'ExpertChooserCard(' in source
    assert 'expert_card_columns(' in source
    assert 'host._open_windows_test_center()' in source
    assert 'host._windows_test_dialog' in source
    assert "open_test_center_overview(host)" in source
    assert '_open_extra_check_area(host, route)' in source
    assert "host._mark_primary_navigation('test-center', route=route)" in source

def test_existing_windows_test_center_remains_embedded():
    source = read('src/ui/integrated_tool_pages.py')
    assert 'WindowsTestCenterDialog(page)' in source
    assert 'tool.setWindowFlags(Qt.Widget)' in source
    assert 'page_layout.addWidget(scrollable_content(tool, page), 1)' in source
    assert 'tool.release_requested.connect' in source

def test_navigation_opens_test_home_from_sidebar_not_expert_project_stage():
    nav = read('src/packaging/navigation_controller.py')
    assert "if group == 'test-center':" in nav
    assert 'open_test_center_overview(self)' in nav
    assert 'open_test_center_route(self, route)' in nav
    assert "group not in ('home', 'release-center', 'test-center')" in nav

def test_no_automatic_test_execution_in_navigation():
    source = read('src/ui/test_center_workspace.py')
    for forbidden in ('tool.run_commands(', 'tool.start_independent(', 'tool.prepare(', 'subprocess.'):
        assert forbidden not in source


def test_exact_eight_approved_test_groups_in_order():
    import ast
    tree = ast.parse(read('src/ui/test_center_workspace.py'))
    areas = next(n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(x, ast.Name) and x.id == 'TEST_AREAS' for x in n.targets))
    TEST_AREAS = ast.literal_eval(areas.value)
    expected = ('Kaynak Kod Testleri', 'Paket Testleri', 'Windows Testleri',
                'Kurulum Testleri', 'Güvenlik Testleri', 'GitHub / CI Testleri',
                'Performans Testleri', 'Yayın Öncesi Kontrol')
    assert tuple(item[1] for item in TEST_AREAS) == expected
    children = next(c for g, _, c in NAVIGATION_GROUPS if g == 'test-center')
    # The outer sidebar keeps five short navigation entries; eight full-size
    # chooser cards are a separate, data-driven view.
    assert children[0] == ('tests-home', 'Genel Bakış')
    assert len(children) >= 1


def test_not_implemented_areas_do_not_fake_results_or_run_commands():
    src = read('src/ui/test_center_workspace.py')
    assert '_open_extra_check_area(host, route)' in src
    assert "('tests-ci', 'tests-performance', 'tests-release')" in src
    assert 'Kontrol tamamlanamadı:' in src
