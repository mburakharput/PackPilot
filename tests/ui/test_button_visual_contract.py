"""Regression coverage for the user's actual oversized/overlapping screenshots."""
import os
from pathlib import Path
import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication,QPushButton
from PySide6.QtCore import QCoreApplication,QEvent
from PySide6.QtGui import QFontDatabase,QFont

@pytest.fixture
def window(tmp_path,monkeypatch):
 import main
 from release_center_panel import ReleaseCenterPanel
 from app_update_panel import AppUpdatePanel
 monkeypatch.setattr(ReleaseCenterPanel,'_refresh_github_repositories',lambda self:None)
 monkeypatch.setattr(AppUpdatePanel,'automatic_check',lambda self:None)
 monkeypatch.setattr(main,'CONFIG_PATH',tmp_path/'config.json')
 monkeypatch.setattr(main.MainWindow,'_load_config',lambda self:{'saved_project_profiles':list(main.APPLICATIONS.values())})
 app=QApplication.instance() or QApplication([])
 QFontDatabase.addApplicationFont('C:/Windows/Fonts/segoeui.ttf')
 app.setFont(QFont('Segoe UI',9))
 widget=main.MainWindow()
 yield widget
 widget.close();widget.deleteLater()
 QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);app.processEvents()


def settle():
 for _ in range(4):QApplication.processEvents()

@pytest.mark.parametrize('width,height',[(1920,1080),(1280,850),(1024,768),(800,600)])
@pytest.mark.parametrize('theme',[0,1])
def test_every_stage_has_fixed_buttons_and_no_visible_orphan_tools(window,width,height,theme):
 from expert_stage_layout import STAGES
 from action_layout import ACTION_WIDTH,ACTION_HEIGHT,NAVIGATION_WIDTH
 window.theme.setCurrentIndex(theme);window.resize(width,height);window.show();settle()
 for index,route,_,_ in STAGES:
  window._navigation_activate_primary('manual');settle()
  window._navigation_activate_route(route);settle()
  assert window._navigation_current == ('manual', route)
  section=window._expert_stage_sections[index]
  toggle=section['toggle']
  # The inline package-customization stage has no legacy advanced toggle.
  if route == 'expert-customize':
   assert toggle is None
  else:
   assert toggle is not None
   assert toggle.size().toTuple()==(ACTION_WIDTH,ACTION_HEIGHT)
  assert section['advanced_widget'].isHidden()
  for button in window.stage_panels[index][1].findChildren(QPushButton):
   if not button.isVisible():continue
   if button.objectName() == 'expertStageProgressDot':
    assert button.size().toTuple() == (42, 42)
    continue
   target=NAVIGATION_WIDTH if button.property('buttonRole') in ('navigation','compact') else ACTION_WIDTH
   expected_width = {'expertSourceReturn': 208, 'expertSourceNext': 192}.get(button.objectName(), target)
   assert button.height() == ACTION_HEIGHT, button.text()
   assert 0 < button.width() <= max(ACTION_WIDTH, expected_width), button.text()
  if toggle is None:
   assert section['advanced_widget'].isHidden()
   continue
  toggle.click();settle()
  assert not section['advanced_widget'].isHidden()
  for button in section['advanced_widget'].findChildren(QPushButton):
   if not button.isVisible():
    continue
   if button.objectName() in ('expertSourceToolDisclosure', 'expertAdvancedGroupDisclosure'):
    assert button.isCheckable() and (button.accessibleName() or button.text()), button.text()
    assert button.width() <= button.parentWidget().contentsRect().width(), button.text()
   else:
    assert button.width() == ACTION_WIDTH, button.text()
  toggle.click();settle()
  assert section['advanced_widget'].isHidden()
 window._navigation_activate_route('expert-source');settle()
 advanced=window._expert_stage_sections[1]['advanced_widget']
 for button in (window.pr_review_button,window.pr_merge_button,window.pr_merge_candidate_button):
  assert advanced.isAncestorOf(button)
  assert not button.isVisible()


def test_sidebar_default_tab_matches_content_and_history_shortcut(window):
 window.show();settle()
 window._navigation_activate_primary('release-center');settle()
 assert window.stage_stack.currentWidget() is window.release_center_panel
 assert window._navigation_current==('release-center','publish-home')
 window._navigation_activate_primary('history');settle()
 assert window.stage_stack.currentWidget() is window._queue_page
 assert window._navigation_current==('history','history-queue')
 window._open_history_page();settle()
 assert window._navigation_current==('history','history-records')
 window._navigation_activate_primary('release-center');settle()
 window._navigation_activate_primary('history');settle()
 assert window.stage_stack.currentWidget() is window._queue_page
 assert window._navigation_current==('history','history-queue')


@pytest.mark.parametrize('group,route,attribute',[
 ('home','home-overview','dashboard_page'),
 ('automatic','auto-source','home_page'),
 ('manual',None,'expert_overview_page'),
 ('release-center','publish-home','release_center_panel'),
 ('history','history-queue','_queue_page'),
 ('settings','settings-appearance','settings_page'),
])
def test_first_tab_opens_immediately_and_matches_sidebar(window,group,route,attribute):
 window.show();settle()
 # Visit a different subsection first to expose stale/default-tab mismatches.
 window._navigation_activate_route('publish-new');settle()
 window.primary_nav_buttons[group].click();settle()
 assert window._navigation_current==(group,route)
 expected=getattr(window,attribute)
 assert window.stage_stack.currentWidget() is expected
 checked=[b.text() for b in window.section_tabs_body.findChildren(QPushButton) if b.isChecked() and b.isVisible()]
 assert len(checked)==(0 if group in ('automatic','manual','home','release-center') else 1)
 history_before=list(window._navigation_history)
 if route is None:
  window._navigation_activate_primary(group)
 else:
  window._navigation_activate_route(route)
 settle()
 assert window.stage_stack.currentWidget() is expected
 assert window._navigation_history==history_before


def test_all_expert_stage_surfaces_keep_footer_and_actions_reachable(window):
 window.resize(800,600);window.show();settle()
 from expert_stage_layout import STAGES
 for _index,route,_title,_description in STAGES:
  window._navigation_activate_primary('manual');settle()
  window._navigation_activate_route(route);settle()
  assert window._navigation_current == ('manual', route)
  page=window.stage_stack.currentWidget()
  section=next(value for value in window._expert_stage_sections.values() if value['route']==route)
  footer=page.layout().itemAt(page.layout().count()-1).layout()
  back = page.findChild(QPushButton, 'expertSourceReturn')
  previous, following = footer.itemAt(0).widget(), footer.itemAt(2).widget()
  assert back is not None
  assert all(button.isVisible() for button in (back,previous,following))
  assert section['advanced_widget'].isHidden()
  toggle=section['toggle']
  if toggle is not None:
   toggle.click();settle()
   assert not section['advanced_widget'].isHidden()
  else:
   assert route == 'expert-customize'
   assert section['advanced_widget'].isHidden()
  page.verticalScrollBar().setValue(page.verticalScrollBar().maximum());settle()
  assert all(button.isVisible() for button in (back,previous,following))
  if toggle is not None:
   toggle.click();settle()
   assert section['advanced_widget'].isHidden()


def test_expert_chooser_opens_each_stage_and_back_returns_to_chooser(window):
 from expert_stage_layout import STAGES
 window.show();settle()
 window._navigation_activate_primary('manual');settle()
 overview=window.expert_overview_page
 assert window.stage_stack.currentWidget() is overview
 assert window._navigation_current==('manual',None)
 assert not window.section_tabs_scroll.isVisible()
 cards=window.expert_stage_cards
 assert len(cards)==len(STAGES)
 assert all(card.mark is not None for card in cards)
 for position,(_index,route,name,_description) in enumerate(STAGES):
  cards[position].click();settle()
  assert window._navigation_current==('manual',route)
  assert window.stage_stack.currentWidget() is not overview
  assert window.section_heading.text()==name
  assert not window.section_tabs_scroll.isVisible()
  assert not overview.isVisible()
  assert not window.sidebar.isVisible()
  current=window.stage_stack.currentWidget()
  back=current.findChild(QPushButton,'expertSourceReturn')
  assert back is not None
  back.click();settle()
  assert window.stage_stack.currentWidget() is overview
  assert window._navigation_current==('manual',None)
  assert not window.section_tabs_scroll.isVisible()


def test_automatic_has_only_source_and_one_chain_action(window):
 from navigation_structure import NAVIGATION_GROUPS
 routes=next(children for group,_,children in NAVIGATION_GROUPS if group=='automatic')
 assert [route for route,_ in routes]==['auto-source']
 window._navigation_activate_primary('automatic');window.show();settle()
 visible=[b for b in window.automatic_action_cards.values() if b.isVisible()]
 assert len(visible)==1
 assert 'Hazırla ve yayımla' in visible[0].text()
 assert not window.recovery_panel.isVisible()


def test_automatic_publication_never_reuses_a_different_package(window, monkeypatch):
 monkeypatch.setattr(window, '_open_release_preparation', lambda **_: pytest.fail('wrong package opened'))
 window._release_preparation_context = {'artifact': 'Verified.exe'}
 window._offer_automatic_release_preparation(window._expert_profile_context(), 'Different.exe')



@pytest.mark.parametrize('width,height',[(800,600),(1280,850)])
def test_automatic_chain_button_visible_without_scrolling(window,width,height):
 window.resize(width,height);window._navigation_activate_primary('automatic');window.show();settle()
 button=window.automatic_action_cards['Yeni sürüm hazırla']
 viewport=window.home_page.viewport()
 assert viewport.rect().contains(button.mapTo(viewport,button.rect().topLeft()))
 assert viewport.rect().contains(button.mapTo(viewport,button.rect().bottomRight()))
