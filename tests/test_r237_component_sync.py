"""Pure contract tests for the component selection controller without Qt runtime."""
import importlib
import sys
import types


def _controller(monkeypatch):
    core = types.ModuleType('PySide6.QtCore')
    core.Slot = lambda *args, **kwargs: lambda fn: fn
    qt = types.ModuleType('PySide6')
    qt.QtCore = core
    monkeypatch.setitem(sys.modules, 'PySide6', qt)
    monkeypatch.setitem(sys.modules, 'PySide6.QtCore', core)
    sys.modules.pop('expert_profile_actions', None)
    mod = importlib.import_module('expert_profile_actions')
    return mod.ExpertProfileActionsMixin


class Chooser:
    def __init__(self):
        self.items = []
        self.index = 0
        self.visible = False
        self.enabled = False

    def blockSignals(self, flag):
        pass

    def clear(self):
        self.items.clear()

    def addItem(self, name, data):
        self.items.append((name, data))

    def findData(self, data):
        return next((i for i, row in enumerate(self.items) if row[1] == data), -1)

    def setCurrentIndex(self, index):
        self.index = index

    def setVisible(self, flag):
        self.visible = flag

    def setEnabled(self, flag):
        self.enabled = flag

    def itemData(self, index):
        return self.items[index][1]


class Host:
    def __init__(self, controller):
        self.context = ('app', 'computer', '/sources/workspace')
        self.thread = None
        self._source_component_choices = (self.context, ['apps/alpha', 'apps/beta'])
        self._source_component_selection = None
        self._expert_profile_edits = {self.context: {'name': 'old'}}
        self._automatic_target = ('old', '1.0')
        self.automatic_component_choice = Chooser()
        self.expert_component_choice = Chooser()
        self.release_center_panel = types.SimpleNamespace(component_choice=Chooser())
        self.refreshes = []
        self.controller = controller

    def _expert_profile_context(self):
        return self.context

    def selected_source_component(self):
        return self.controller.selected_source_component(self)

    def _refresh_expert_profile(self, *, force=False):
        self.refreshes.append(force)

    def sender(self):
        return self.automatic_component_choice


def test_three_views_share_validated_selection_and_reset_target(monkeypatch):
    controller = _controller(monkeypatch)
    host = Host(controller)
    controller._refresh_source_component_controls(host)
    for chooser in (host.automatic_component_choice, host.expert_component_choice,
                    host.release_center_panel.component_choice):
        assert not chooser.visible and chooser.enabled
        # Component choices are shown only after the inspector confirms ambiguity.
        assert [row[1] for row in chooser.items] == [None, 'apps/alpha', 'apps/beta']
    controller._select_source_component(host, 2)
    assert host.selected_source_component() == 'apps/beta'
    assert host._automatic_target == (None, '')
    assert host.context not in host._expert_profile_edits
    assert host.refreshes == [True]
    controller._refresh_source_component_controls(host)
    assert all(chooser.index == 2 for chooser in (
        host.automatic_component_choice, host.expert_component_choice,
        host.release_center_panel.component_choice))
    controller._select_source_component(host, 2)
    assert host.refreshes == [True]  # no reinspection for same choice
    host.context = ('app', 'computer', '/sources/other')
    assert host.selected_source_component() is None
    controller._refresh_source_component_controls(host)
    assert all(not chooser.visible for chooser in (
        host.automatic_component_choice, host.expert_component_choice,
        host.release_center_panel.component_choice))


def test_stale_component_and_busy_operations_do_not_switch(monkeypatch):
    controller = _controller(monkeypatch)
    host = Host(controller)
    controller._refresh_source_component_controls(host)
    host.automatic_component_choice.items.append(('old', '../outside'))
    controller._select_source_component(host, 3)
    assert host.selected_source_component() is None
    host.thread = object()
    controller._select_source_component(host, 1)
    assert host.selected_source_component() is None


def test_actual_component_ambiguity_shows_inline_chooser(monkeypatch):
    controller = _controller(monkeypatch)
    host = Host(controller)
    host._source_component_required = True
    controller._refresh_source_component_controls(host)
    assert all(c.visible for c in (host.automatic_component_choice,
        host.expert_component_choice, host.release_center_panel.component_choice))
    host._source_component_required = False
    controller._refresh_source_component_controls(host)
    assert all(not c.visible for c in (host.automatic_component_choice,
        host.expert_component_choice, host.release_center_panel.component_choice))
