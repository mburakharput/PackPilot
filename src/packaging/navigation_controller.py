"""Main-window navigation behaviour, isolated from application initialization.

The mixin methods run with the existing MainWindow as `self`; no extra Qt
widgets or navigation state is created. Keep the same public method names.
"""
from PySide6.QtWidgets import QMessageBox, QPushButton, QSizePolicy
from navigation_structure import NAVIGATION_GROUPS, group_for


class NavigationControllerMixin:
    def _open_nested_navigation(self, route):
        group = group_for(route)
        if route == 'home-overview':
            self._open_dashboard()
            return
        if group == 'manual':
            self._open_expert_section(route)
            return
        if group == 'test-center':
            from test_center_workspace import open_test_center_overview, open_test_center_route
            if route == 'tests-home':
                open_test_center_overview(self)
            else:
                open_test_center_route(self, route)
            return
        if route == 'auto-source':
            self._set_usage_mode('automatic')
        elif route == 'auto-projects':
            self._open_recovery(mark_navigation=False)
            self.recovery_panel.tabs.setCurrentIndex(0)
        elif route == 'auto-history':
            self._open_history_page(automatic=True)
        elif route == 'publish-projects':
            self._open_recovery(mark_navigation=False)
            self.recovery_panel.tabs.setCurrentIndex(0)
        elif route == 'publish-home':
            self._open_release_center()
        elif route in ('publish-new', 'publish-source', 'publish-jobs', 'publish-repos',
                       'publish-versions', 'publish-drafts', 'publish-published', 'publish-register'):
            self._open_release_center()
            self.release_center_panel.tabs.setCurrentIndex({
                'publish-new': 0, 'publish-jobs': 1, 'publish-repos': 2,
                'publish-versions': 3, 'publish-drafts': 4, 'publish-published': 5, 'publish-source': 6,
                'publish-register': self.release_center_panel.repository_import_index,
            }[route])
            if route in ('publish-versions', 'publish-drafts', 'publish-published'):
                self.release_center_panel.versions_filter.setCurrentIndex({
                    'publish-versions': 0, 'publish-drafts': 1, 'publish-published': 2}[route])
        elif route == 'history-queue':
            self._open_operation_queue()
        elif route in ('history-records', 'history-evidence'):
            self._open_history_page()
            self._history_page_widget.set_view('evidence' if route == 'history-evidence' else 'records')
            self.history_windows_test_button.setVisible(route == 'history-evidence')
        elif route.startswith('settings-'):
            if self.stage_stack.currentWidget() is not self.settings_page:
                self._open_settings()
            # The form is not rebuilt on every tab change: unsaved values survive.
            if route in ('settings-appearance', 'settings-packaging', 'settings-profile', 'settings-tools', 'settings-github', 'settings-update'):
                self.settings_tabs.setCurrentIndex({
                    'settings-appearance': 0, 'settings-packaging': 1,
                    'settings-profile': 2, 'settings-tools': 3,
                    'settings-github': 4, 'settings-update': 5,
                }[route])
        else:
            raise ValueError('Bilinmeyen alt menü: ' + str(route))
        self._mark_primary_navigation(group, route=route)

    def _navigation_can_leave(self, target_group):
        """Respect unsaved settings even when using the shared navigation."""
        if (getattr(self, 'settings_page', None) is not None
                and self.stage_stack.currentWidget() is self.settings_page
                and target_group != 'settings'
                and self._settings_form_values() != getattr(self, '_settings_snapshot', None)):
            answer = QMessageBox.question(
                self, 'Kaydedilmemiş ayarlar',
                'Kaydedilmemiş değişiklikler var. Kaydetmeden bu sayfadan çıkılsın mı?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            return answer == QMessageBox.Yes
        return True

    def _navigation_activate_primary(self, group):
        # Expert Mode has a single stage chooser. The chosen stage replaces it
        # entirely; the Back button returns to this chooser.
        if group == 'manual':
            if self._navigation_can_leave('manual'):
                self._open_expert_overview()
            return
        if group == 'test-center':
            self._navigation_activate_route('tests-home')
            return
        entries = next(children for key, _title, children in NAVIGATION_GROUPS if key == group)
        route = entries[0][0]
        self._navigation_activate_route(route)

    def _navigation_activate_route(self, route):
        from expert_stage_gate import ORDER, may_advance
        current = getattr(self, '_navigation_current', (None, None))
        if route in ORDER and current and current[1] in ORDER:
            if not may_advance(self, current[1], route):
                return
        if not self._navigation_can_leave(group_for(route)):
            return
        # Other page helpers may briefly mark a parent route; those are not
        # user visits and must not add phantom steps to the Back history.
        self._navigation_requested_route = route
        try:
            self._open_nested_navigation(route)
        finally:
            self._navigation_requested_route = None

    def _navigation_go_home(self, checked=False):
        if self._navigation_can_leave('home'):
            self._open_dashboard()

    def _navigation_go_back(self, checked=False):
        """Go to the actual previous destination without cancelling active work."""
        if (self._navigation_current and self._navigation_current[0] == 'manual'
                and self._navigation_current[1] is not None):
            self._navigation_history = [item for item in self._navigation_history if item[0] != 'manual']
            self._navigation_restoring = True
            try:
                self._open_expert_overview()
            finally:
                self._navigation_restoring = False
            self._navigation_current = ('manual', None)
            return
        if not self._navigation_history:
            self._navigation_go_home()
            return
        previous = self._navigation_history[-1]
        if not self._navigation_can_leave(previous[0]):
            return
        self._navigation_history.pop()
        self._navigation_restoring = True
        try:
            group, route = previous
            if route is not None:
                self._open_nested_navigation(route)
            else:
                self._primary_handlers[group]()
        finally:
            self._navigation_restoring = False
        self._navigation_current = previous
        self._refresh_section_navigation(group, route)

    def _refresh_section_navigation(self, group, route=None):
        """One consistent set of in-workspace tabs for every main menu."""
        if not hasattr(self, 'section_tabs_row'):
            return
        group_data = next((entry for entry in NAVIGATION_GROUPS if entry[0] == group), None)
        if group_data is None:
            return
        _key, title, entries = group_data
        self.section_heading.setText(title)
        is_home = group == 'home'
        # The heading and sidebar always show the same symbol; refresh on
        # navigation and theme changes rather than caching a stale color.
        if hasattr(self, 'section_heading_icon'):
            from navigation_icons import navigation_icon
            dark = getattr(self, 'theme', None) is None or self.theme.currentIndex() == 0
            self.section_heading_icon.setPixmap(
                navigation_icon(group, dark=dark, selected=True).pixmap(25, 25))
        self.section_back_button.setVisible(not is_home)
        self.section_home_button.setVisible(not is_home)
        self.section_refresh_button.setVisible(is_home)
        self.section_settings_button.hide()  # Settings is in the primary sidebar.
        if hasattr(self, 'expert_actions_panel') and group != 'manual':
            self.expert_actions_panel.hide()
        while self.section_tabs_row.count():
            item = self.section_tabs_row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # Deferred deletion alone leaves old, clickable tabs over the new row.
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        active_route = route or self._section_last_route.get(group)
        if entries and group not in ('home', 'release-center', 'test-center') and group != 'manual':
            valid = {child_route for child_route, _label in entries}
            if active_route not in valid:
                active_route = entries[0][0]
            self._section_last_route[group] = active_route
            for child_route, label in entries:
                button = QPushButton(label)
                button.setObjectName('sectionTabButton')
                button.setProperty('navigationRoute', child_route)
                button.setProperty('navigationOnly', True)
                button.setCheckable(True)
                button.setChecked(child_route == active_route)
                button.setProperty('activeSectionTab', child_route == active_route)
                button.setMinimumHeight(32)
                button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
                button.clicked.connect(lambda checked=False, r=child_route: self._navigation_activate_route(r))
                self.section_tabs_row.addWidget(button)
            self.section_tabs_row.addStretch(1)
            self.section_tabs_scroll.show()
        else:
            self.section_tabs_scroll.hide()
        self.section_back_button.setEnabled(bool(self._navigation_history))
        self.section_home_button.setEnabled(group != 'home')
        if group == 'automatic':
            self.section_tabs_scroll.hide()
        elif group == 'manual':
            if route is None:
                # Seven choices are shown only on the stage-selection page.
                self.section_heading.setText('Uzman Modu')
                self.section_tabs_scroll.hide()
                for index in range(self.section_tabs_row.count()):
                    button = self.section_tabs_row.itemAt(index).widget()
                    if isinstance(button, QPushButton):
                        button.setChecked(False)
                        button.setProperty('activeSectionTab', False)
            else:
                # Selected stage: its title and work area take over the page.
                self.section_heading.setText(next(
                    (label for child_route, label in entries if child_route == route), title))
                self.section_tabs_scroll.hide()

    def _mark_primary_navigation(self, key, *, route=None):
        group = group_for(key) or key
        if group not in self.primary_nav_buttons:
            return
        # The expert page owns its application selector. Other screens retain
        # the existing global selector; its model remains alive for handlers.
        if hasattr(self, 'app_choice_label'):
            # The former global horizontal Category / Application controls are
            # not part of Home or any other navigation surface.
            for control in (self.app_choice_label, self.app_choice,
                            self.category_choice_label, self.tools_check_button):
                control.hide()
            # Reuse the *same* category combo/model inside the Source stage.
            self.category_choice.setVisible(group == 'manual' and route == 'expert-source' and self.source_mode == 'github')
        self._active_nested_route = route
        destination = (group, route)
        requested = getattr(self, '_navigation_requested_route', None)
        record_final_destination = requested is None or route == requested
        if (record_final_destination and destination != self._navigation_current
                and not self._navigation_restoring):
            if self._navigation_current is not None:
                self._navigation_history.append(self._navigation_current)
                self._navigation_history = self._navigation_history[-50:]
            self._navigation_current = destination
        for item_key, button in getattr(self, 'primary_nav_buttons', {}).items():
            button.setChecked(item_key == group)
        for item_key, action in getattr(self, 'compact_nav_actions', {}).items():
            action.setChecked(item_key == group)
        self._refresh_section_navigation(group, route)
        release_home = (group == 'release-center' and self.stage_stack.currentWidget() is self.release_center_panel
                        and self.release_center_panel.tabs.currentIndex() == self.release_center_panel.home_tab_index)
        self.section_navigation.setVisible(release_home or
            (group != 'release-center' and not (group == 'manual' and route is not None)))
        from navigation_icons import apply_navigation_icons
        apply_navigation_icons(self)

