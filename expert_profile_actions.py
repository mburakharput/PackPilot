"""PackPilot main window expert profile actions — extracted without changing method bodies."""
from project_registry import registry_path
from PySide6.QtCore import Slot

class ExpertProfileActionsMixin:
    def _expert_repository_menu(self, position):
        if self.thread is not None or self.source_mode != 'github':
            return
        from PySide6.QtWidgets import QMenu, QInputDialog, QLineEdit
        menu = QMenu(self.expert_app_selection)
        manual = menu.addAction('GitHub depo adresini elle gir…')
        if menu.exec(self.expert_app_selection.mapToGlobal(position)) is manual:
            value, accepted = QInputDialog.getText(self, 'GitHub kaynağı', 'Depo adresi:',
                QLineEdit.Normal, self._expert_profile_context()[2])
            if accepted:
                self.expert_source_repository.setText(value)
                self._accept_expert_repository()

    def selected_source_component(self):
        selection = getattr(self, '_source_component_selection', None)
        return selection[1] if selection and selection[0] == self._expert_profile_context() else None

    def _select_source_component(self, index):
        if self.thread is not None:
            return
        chooser = self.sender()
        if chooser is None or index < 0:
            return
        component = chooser.itemData(index)
        if component is not None and not isinstance(component, str):
            return
        context = self._expert_profile_context()
        if component is not None:
            from source_components import reconcile_component_choice
            paths = getattr(self, '_source_component_choices', (None, []))
            available, _ = reconcile_component_choice(
                paths[1] if paths[0] == context else [], component)
            if component not in available:
                return
        if component == self.selected_source_component():
            return
        self._source_component_selection = (context, component) if component is not None else None
        self._source_logo_selection = None
        self._expert_profile_edits.pop(context, None)
        self._automatic_target = (None, '')
        self._refresh_expert_profile(force=True)

    def _refresh_source_component_controls(self):
        choices = getattr(self, '_source_component_choices', (None, []))
        paths = choices[1] if choices[0] == self._expert_profile_context() else []
        panel = getattr(self, 'release_center_panel', None)
        for chooser in (getattr(self, 'automatic_component_choice', None),
                        getattr(self, 'expert_component_choice', None),
                        getattr(panel, 'component_choice', None)):
            if chooser is None:
                continue
            chooser.blockSignals(True)
            chooser.clear()
            chooser.addItem('Uygulama bileşeni seçin…', None)
            for path in paths:
                chooser.addItem('Proje kökü' if path == '.' else path, path)
            chooser.setCurrentIndex(max(0, chooser.findData(self.selected_source_component())))
            # Multiple technologies are normal. Show one compact choice ONLY
            # when distinct application components genuinely remain ambiguous.
            # Never silently guess a packaging target or force Expert Mode.
            chooser.setVisible(bool(getattr(self, '_source_component_required', False)
                                    and len(paths) > 1))
            chooser.setEnabled(self.thread is None)
            chooser.blockSignals(False)

    def _select_source_logo(self, index):
        """Temporary per-context icon choice; actual image read is background-only."""
        if self.thread is not None or index < 0:
            return
        chooser = self.sender()
        if chooser is None:
            return
        candidate = chooser.itemData(index)
        if candidate is not None and not isinstance(candidate, str):
            return
        context = self._expert_profile_context()
        snapshot = self.current_source_intelligence()
        if candidate is not None:
            from source_logo_selection import reconcile_icon_choice
            if reconcile_icon_choice(snapshot, candidate) != candidate:
                return
        current = getattr(self, '_source_logo_selection', None)
        if current == ((context, self.selected_source_component()), candidate):
            return
        component = self.selected_source_component()
        from source_icon_preference import save_icon
        try:
            config = getattr(self, 'config', None)
            if isinstance(config, dict):
                save_icon(config, context, component, snapshot, candidate)
                save_config = getattr(self, '_save_config', None)
                if callable(save_config):
                    save_config()
        except (OSError, ValueError) as exc:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, 'Uygulama simgesi', str(exc))
            return
        self._source_logo_selection = ((context, component), candidate) if candidate else None
        self._refresh_expert_profile(force=True)

    def _refresh_source_logo_controls(self):
        from source_logo_selection import available_icons
        snapshot = self.current_source_intelligence()
        icons = available_icons(snapshot)
        ambiguous = bool(snapshot and snapshot.get('icon_ambiguous') and len(icons) > 1)
        context_key = (self._expert_profile_context(), self.selected_source_component())
        from source_icon_preference import chosen_icon
        chosen = chosen_icon(getattr(self, 'config', {}), *context_key, snapshot,
                             getattr(self, '_source_logo_selection', None))
        if chosen and getattr(self, '_source_logo_selection', None) != (context_key, chosen):
            self._source_logo_selection = (context_key, chosen)
        panel = getattr(self, 'release_center_panel', None)
        for chooser in (getattr(self, 'automatic_logo_choice', None),
                        getattr(self, 'expert_logo_choice', None),
                        getattr(panel, 'logo_choice', None)):
            if chooser is None:
                continue
            chooser.blockSignals(True)
            try:
                chooser.clear()
                chooser.addItem('Uygulama simgesi seçin…', None)
                for path in icons:
                    chooser.addItem(path.rsplit('/', 1)[-1] + ' · ' + path, path)
                chooser.setCurrentIndex(max(0, chooser.findData(chosen)))
                chooser.setVisible(ambiguous)
                chooser.setEnabled(self.thread is None)
            finally:
                chooser.blockSignals(False)

    def current_source_intelligence(self):
        """Return untrusted read-only source evidence for the selected context.

        Available to all panels; never an authority to build, sign or publish.
        """
        if (getattr(self, '_source_intelligence_context', None) !=
                self._expert_profile_context()):
            return None
        from copy import deepcopy
        return deepcopy(getattr(self, '_source_intelligence_current', None))

    def current_source_information(self):
        """Shared 12-group *display-only* evidence for all UI consumers.

        Source/component freshness is owned by the existing inspected-context
        guard; evidence is not a verified recipe or release authorization.
        """
        from source_evidence_contract import evidence_contract
        import json
        context = self._expert_profile_context()
        component = self.selected_source_component()
        revision = getattr(self, '_profile_inspection_id', 0)
        if (getattr(self, '_source_component_required', False)
                or getattr(self, '_source_information_request', None) != revision):
            return None
        commit = getattr(self, '_source_evidence_commit', '')
        binding = (context, component, revision, commit)
        cached = getattr(self, '_source_information_cached', None)
        if cached and cached[0] == binding:
            return json.loads(cached[1])
        information = evidence_contract(self.current_source_intelligence(), context=context,
                                        component=component, revision=revision, commit=commit)
        if information is not None:
            payload = json.dumps(information, ensure_ascii=True, sort_keys=True)
            self._source_information_cached = (binding, payload)
            return json.loads(payload)
        return None

    def current_source_information_group(self, group):
        """Get independent claim objects, never mutable shared state."""
        from source_evidence_contract import evidence_group
        return evidence_group(self.current_source_information(), group)

    def _expert_profile_context(self):
        from expert_project_profile import context_key
        app = self.selected_application_id()
        from github_sync import repositories
        from registered_project_sync import project_source
        registered = getattr(self, 'registered_projects', {}).get(app)
        registered_mode, registered_source = project_source(registered)
        if self.source_mode == 'computer':
            raw = (self._local_source_entries.get(app) or self._local_source_folders.get(app)
                   or (registered_source if registered_mode == 'computer' else '') or '')
        else:
            raw = (registered_source if registered_mode == 'github' else
                   repositories().get(app, '') if app else getattr(self, '_expert_direct_repository', ''))
        return context_key(app, self.source_mode, raw)
    def _record_source_inspection_event(self, message):
        """Expose source-worker results in the existing journal, on the GUI thread.

        This is display-only diagnostic history. It never grants source verification
        or overwrites build/release evidence. All messages are fixed, sanitized text.
        """
        lines = getattr(self, '_source_inspection_events', None)
        if lines is None:
            lines = []
            self._source_inspection_events = lines
        lines.append(str(message))
        # Source inspection is an independent read-only operation. Do not erase
        # an in-progress build/release journal or its stored evidence.
        if (getattr(self, 'thread', None) is None
                and getattr(self, '_release_read_worker', None) is None
                and not (getattr(self, 'operation_log_lines', None)
                         and getattr(self, '_support_result_code', None) is not None
                         and getattr(self, 'log_detail_visible', False))):
            self._source_inspection_journal_active = True
            if hasattr(self, '_current_journal_stages'):
                self._current_journal_stages = ()
            if hasattr(self, '_journal_report_open'):
                self._journal_report_open = False
            if getattr(self, 'log_detail_visible', False) and hasattr(self, '_render_filtered_log'):
                self._render_filtered_log()
            if hasattr(self, '_update_compact_journal'):
                self._update_compact_journal()

    @Slot(int, object, object, object)
    def _on_profile_inspected(self, request_id, context, detected, icon_path):
        """Update widgets only for the currently selected source; never from a worker."""
        if request_id != self._profile_inspection_id or context != self._expert_profile_context():
            return
        # Shared, read-only context snapshot for Automatic, Expert and Release
        # views. Never persist it as trusted evidence or mutate package settings.
        intelligence = detected.pop('_source_intelligence', None)
        self._source_information_cached = None
        self._source_information_request = request_id
        self._source_evidence_commit = detected.get('_commit', '')
        paths = detected.get('_application_components')
        if paths is None:
            paths = detected.get('_source_components') or (intelligence or {}).get('components', [])
        automatic = detected.get('_auto_component')
        # This is a DISPLAY product hint, not an implicit packaging target.
        # Preserve the workspace as the build source unless the user explicitly
        # selects an independent application component.
        self._source_auto_component_context = context if (
            isinstance(automatic, str) and automatic in paths) else None
        if not self.selected_source_component():
            # A successful reinspection replaces choices even if the product
            # became single-component. Never expose stale paths from a prior
            # inspection or allow a malformed component returned by an adapter.
            from source_components import reconcile_component_choice
            available, _ = reconcile_component_choice(paths, None)
            self._source_component_choices = (context, available)
        choices = getattr(self, '_source_component_choices', (None, []))
        self._source_component_required = (
            choices[0] == context and len(choices[1]) > 1
            and not self.selected_source_component()
            and self._source_auto_component_context != context)
        if self._source_component_required:
            # Component ambiguity blocks packaging authority, NOT the read-only
            # application card.  The dropdown is intentionally hidden, so
            # clearing all detected facts here made the card permanently empty
            # even after a successful source inspection.
            from source_card_identity import preserve_ambiguous_preview
            detected = preserve_ambiguous_preview(detected)
            detected['_commit'] = ''
        self._refresh_source_component_controls()
        self._source_intelligence_current = (
            intelligence if isinstance(intelligence, dict) and
            intelligence.get('execution_authorized') is False else None)
        self._source_intelligence_context = context if self._source_intelligence_current else None
        from source_preparation_plan import apply_missing_identity, preparation_plan
        information = self.current_source_information()
        if information is not None:
            detected = apply_missing_identity(detected, information)
        self._source_preparation_current = preparation_plan(information)
        self._refresh_source_logo_controls()
        from expert_project_profile import merge_edits
        inspection_error = detected.get('_inspection_error', '')
        if inspection_error:
            # The worker supplies only public stage/code labels, not raw API
            # error bodies, repository secrets, local paths or gh stderr.
            code = detected.get('_inspection_code') or 'GH_INSPECTION'
            stage = detected.get('_inspection_stage') or 'Kaynak inceleme'
            from source_inspection_worker import inspection_diagnostic
            known_code, known_stage, _ = inspection_diagnostic(context[1])
            if code not in ('GH_TIMEOUT', 'GH_AUTH', 'GH_FORBIDDEN', 'GH_NOT_FOUND',
                            'GH_NETWORK', 'GH_TREE', 'GH_REVISION', 'GH_MANIFEST',
                            'GH_MANIFEST_FETCH', 'GH_MANIFEST_PARSE', 'GH_MANIFEST_DECODE',
                            'GH_MANIFEST_SIZE', 'GH_MANIFEST_FORMAT', 'GH_MANIFEST_PATH',
                            'GH_REPOSITORY', 'GH_INSPECTION', 'LOCAL_READ'):
                code, stage = known_code, known_stage
            self._expert_source_error_detail = f'{stage} [{code}]: {inspection_error}'
            self._record_source_inspection_event('HATA · ' + self._expert_source_error_detail)
        else:
            self._expert_source_error_detail = ''
            if context[1] == 'github':
                failures = detected.get('_manifest_read_failures') or {}
                if isinstance(failures, dict) and failures:
                    # Never print parser errors / raw API responses. Paths are
                    # source-relative, validated upstream and revalidated here.
                    from pathlib import PurePosixPath
                    for path, kind in list(sorted(failures.items()))[:12]:
                        if (not isinstance(path, str) or len(path) > 256 or
                                any(ch in path for ch in ('\\', '\n', '\r', '\x00')) or
                                '..' in PurePosixPath(path).parts or
                                PurePosixPath(path).is_absolute()):
                            continue
                        code = {'fetch':'GH_MANIFEST_FETCH', 'parse':'GH_MANIFEST_PARSE',
                                'decode':'GH_MANIFEST_DECODE', 'size':'GH_MANIFEST_SIZE',
                                'format':'GH_MANIFEST_FORMAT', 'path':'GH_MANIFEST_PATH',
                                'unexpected':'GH_MANIFEST'}.get(kind, 'GH_MANIFEST')
                        self._record_source_inspection_event(
                            f'UYARI · Manifest okuma [{code}]: {path}')
                    self._record_source_inspection_event(
                        'GitHub kaynak incelemesi kısmi tamamlandı.')
                else:
                    self._record_source_inspection_event('GitHub kaynak incelemesi tamamlandı.')
        # An offline/private repository must not erase previously inspected
        # display hints. Cached facts are clearly labelled and NEVER satisfy
        # the fresh source/commit verification required for a build or release.
        from registered_project_sync import cached_profile_on_inspection_error
        from expert_project_profile import FIELD_NAMES
        used_cache = False
        if not self.selected_source_component() and not self._source_component_required:
            detected, used_cache = cached_profile_on_inspection_error(
                getattr(self, 'registered_projects', {}).get(context[0]),
                context[1], context[2], detected, FIELD_NAMES)
        if hasattr(self, 'expert_profile_inspection_warning'):
            hint = (inspection_error + (' Önceden kaydedilen kaynak bilgileri gösteriliyor; '
                                        'güncel kaynak doğrulanmadı.' if used_cache else '')
                    if inspection_error else '')
            if self._source_component_required:
                hint = ('Birden fazla bağımsız uygulama bulundu. '
                        'Bu ekrandaki uygulama bileşeni listesinden hedefi seçin.')
            if not inspection_error and not self._source_component_required and detected.get('_recipe_warning'):
                hint = 'Kaynak bilgileri okundu. Derleme tarifi: ' + detected['_recipe_warning']
            self.expert_profile_inspection_warning.setText(hint)
            self.expert_profile_inspection_warning.setVisible(bool(hint))
        # Source facts and packaging preferences are composed without Qt side effects.
        from expert_profile_state import inspected_profile
        from package_customization_panel import _app_id as package_profile_id
        saved_profiles = self.config.get('package_profiles', {})
        key = package_profile_id(self)
        saved_identity = saved_profiles.get(key, {}) if isinstance(saved_profiles, dict) else {}
        if self.selected_source_component() or self._source_component_required:
            saved_identity = {}
        detected, values = inspected_profile(
            detected, context, self._expert_profile_edits.get(context, {}), saved_identity)
        self._expert_source_detected_profile = dict(detected)
        self._expert_profile_busy = True
        try:
            for key, widget in self.expert_profile_inputs.items():
                widget.setText(values[key])
            # A single shared preview for every page; show its status without
            # implying source verification or changing packaging identity.
            technology_input = self.expert_profile_inputs.get('technology')
            if technology_input is not None:
                snapshot = self._source_intelligence_current
                if snapshot:
                    from source_intelligence_summary import shared_evidence_summary
                    information = self.current_source_information()
                    from source_intelligence_summary import shared_group_details
                    from source_preparation_hints import preparation_hint_text
                    from source_preparation_audit import preparation_audit_text
                    technology_input.setToolTip(shared_evidence_summary(information) +
                                               '\n' + shared_group_details(information) +
                                               '\n\n' + preparation_hint_text(information) + "\n\n" + preparation_audit_text(information))
                else:
                    technology_input.setToolTip('Kaynak tanıma kanıtı henüz yok.')
            from source_identity_version import display_version
            source_version = self.expert_profile_inputs['version']
            source_version.setPlaceholderText(display_version(detected, error=bool(inspection_error)))
            source_version.setToolTip('Hedef sürüm Paket Yapılandırması’nda seçilir.')
        finally:
            self._expert_profile_busy = False
        self._source_icon_cache.clear()
        if icon_path:
            self._source_icon_cache[context] = icon_path
        self._expert_native_name = detected.get('_native_name', '')
        from project_display_names import readable_name
        self._expert_display_name = readable_name(detected.get('name', ''))
        self._expert_detected_profile = dict(values)
        for key in ('_discovered_build_plan', '_discovered_test_plan', '_build_recipe_label', '_recipe_warning'):
            if key in detected:
                self._expert_detected_profile[key] = detected[key]
        # Preserve display-only GitHub release information separately from the
        # declared source version; it must never alter packaging fields.
        self._expert_detected_profile['_release_version'] = detected.get('_release_version', '')
        self._expert_source_commit = detected.get('_commit', '')
        self._expert_source_composite = bool(detected.get('_composite'))
        self._expert_source_pending = False
        self._expert_source_error = bool(inspection_error)
        if (context[1] == 'computer' and not inspection_error and not self._source_component_required
                and not self.version.text().strip()):
            source_version = values.get('version', '')
            if source_version:
                self.version.setText(source_version)
        if not inspection_error and not self.selected_source_component() and not self._source_component_required:
            self._sync_registered_project_facts(context, detected, icon_path)
        if hasattr(self, 'package_customization_version_refresh'):
            self.package_customization_version_refresh()
        # A fresh successful inspection is the source-stage evidence itself.
        # Requiring a separate `_expert_source_check_requested` marker left
        # 'İlerle' disabled after a GitHub repository had been inspected by
        # the automatic or shared source preview. Never accept cached facts,
        # ambiguous component selections, or an inspection without a commit.
        if getattr(self, '_expert_source_check_requested', None) == context:
            self._expert_source_check_requested = None
        from source_inspection_gate import fresh_inspection_verified
        if fresh_inspection_verified(
                error=inspection_error,
                component_required=self._source_component_required,
                source_mode=context[1], commit=self._expert_source_commit):
            self._expert_source_checked_context = context
            self._expert_source_checked_commit = self._expert_source_commit
        from expert_stage_layout import refresh_context
        refresh_context(self)
        self._refresh_automatic_home()
        self._refresh_source_logo_controls()
        if hasattr(self, 'release_center_panel'):
            self.release_center_panel.refresh_source_intelligence()
        self._automatic_source_ready(context)
        tests = getattr(self, 'regression_test_panel', None)
        if tests is not None:
            tests.refresh_source_information()
    def _sync_registered_project_facts(self, context, detected, icon_bytes=None):
        """Share inspected display metadata; never grant verification evidence."""
        from registered_project_sync import source_facts, project_source, project_display, cached_logo
        from project_registry import load, save_project
        from pathlib import Path
        app = context[0]
        registered = getattr(self, 'registered_projects', {}).get(app)
        if not registered or project_source(registered) != (context[1], context[2]):
            return
        facts = source_facts(detected, detected.get('_commit', ''))
        if not facts:
            return
        # The persistent catalog is display-only. Never overwrite user-selected
        # packaging identity, target version, trusted key or release evidence.
        path = registry_path()
        try:
            current = next((p for p in load(path) if p['id'] == app), None)
            if current is None or project_source(current) != (context[1], context[2]):
                return
            changes = {'source_facts': facts}
            icon = facts.get('icon')
            if (context[1] == 'github' and facts.get('commit_sha') and icon and icon_bytes
                    and (not cached_logo(current) or
                         (current.get('logo_source') and current['logo_source'] != icon))):
                from github_logo_cache import store_logo
                try:
                    cached = store_logo(app, icon, icon_bytes)
                except OSError:
                    cached = None
                if cached:
                    changes.update(logo=cached, logo_source=icon)
            if all(current.get(key) == value for key, value in changes.items()):
                return
            updated = save_project(path, {**current, **changes}, replace=True)
        except (OSError, ValueError):
            return
        # Refresh every catalog selector by stable ID, never by a stale/raw
        # caption; the shared model also updates Expert Mode immediately.
        if hasattr(self, 'recovery_panel'):
            self.recovery_panel._sync_host_projects()
        self.registered_projects[app] = updated
        self.project_meta[app] = {**project_display(updated), 'logo': cached_logo(updated)}
        from app_badges import make_app_icon
        from catalog import APPLICATIONS
        item_index = next((i for i in range(1, self.app_choice.count())
                           if APPLICATIONS.get(self.app_choice.itemText(i)) == app), -1)
        if item_index >= 0:
            self.app_choice.setItemIcon(item_index, make_app_icon(
                updated['name'], app, kind=updated.get('kind', 'windows'),
                logo_path=self.project_meta[app]['logo']))
        if hasattr(self, 'recovery_panel'):
            self.recovery_panel.update_registered_source_display(app, updated)
        if hasattr(self, 'release_center_panel'):
            self.release_center_panel.sync_application(app)

    def _refresh_expert_profile(self, *, force=False):
        if not hasattr(self, 'expert_profile_inputs'):
            return
        from expert_project_profile import FIELD_NAMES, inspect_profile
        context = self._expert_profile_context()
        if context == self._expert_profile_key and not force:
            return
        # A component chosen for source A must not revive if the user switches
        # to B and later selects A again. The previous selection and menu are
        # transient inspection results, never persistent packaging settings.
        if context != self._expert_profile_key:
            self._source_component_selection = None
            self._source_component_choices = (context, [])
        self._source_component_required = False
        self._expert_profile_key = context
        self._refresh_source_component_controls()
        automatic = getattr(self, '_automatic_stages', None)
        if automatic and automatic['context'] != context:
            self._automatic_stages = None
        if getattr(self, '_expert_source_check_requested', None) != context:
            self._expert_source_check_requested = None
        self._expert_source_checked_context = None
        self._expert_source_checked_commit = None
        self._source_icon_cache.clear()
        self._expert_source_commit = ''
        self._expert_native_name = ''
        self._expert_display_name = ''
        self._expert_source_composite = False
        self._expert_last_test = None
        self._expert_configuration_checked_context = None
        self._expert_configuration_checked_values = None
        self._expert_build_verified_context = None
        self._expert_sign_verified_context = None
        self._expert_recovered_signed = None
        self._expert_package_customization_verified = None
        self._expert_package_approval_commit = None
        self._expert_approved_setup = None
        if hasattr(self, 'expert_configuration_result'):
            self.expert_configuration_result.hide()
        self._expert_source_pending = bool(context[2])
        self._expert_source_error = False
        self._expert_source_error_detail = ''
        self._source_inspection_events = []
        self._source_inspection_journal_active = True
        self._profile_inspection_id += 1
        request_id = self._profile_inspection_id
        # Show saved edits immediately. Deep project scanning is NEVER performed
        # in the GUI event loop, even for large local folders (e.g. MediaSist).
        from expert_profile_state import pending_profile
        current = pending_profile(self._expert_profile_edits.get(context, {}))
        self._expert_profile_busy = True
        try:
            for key, widget in self.expert_profile_inputs.items():
                widget.setText(current[key])
            self.expert_profile_inputs['version'].setPlaceholderText('Kaynak inceleniyor…' if context[2] else '')
        finally:
            self._expert_profile_busy = False
        self._expert_detected_profile = dict(current)
        # Prevent stale source metadata appearing while a new ZIP is inspected.
        self._expert_source_detected_profile = {}
        # A/B/A source switches must not silently resurrect an old logo choice.
        previous_logo = getattr(self, '_source_logo_selection', None)
        if previous_logo and previous_logo[0][0] != context:
            self._source_logo_selection = None
        self._source_intelligence_current = None
        self._source_information_cached = None
        self._source_information_request = None
        self._source_preparation_current = None
        tests = getattr(self, 'regression_test_panel', None)
        if tests is not None:
            tests.refresh_source_information()
        self._source_intelligence_context = None
        if hasattr(self, 'release_center_panel'):
            self.release_center_panel.refresh_source_intelligence()
        if hasattr(self, 'automatic_intelligence_summary'):
            from source_intelligence_summary import shared_evidence_summary
            self.automatic_intelligence_summary.setText(shared_evidence_summary(None))
        if hasattr(self, 'package_customization_version_refresh'):
            self.package_customization_version_refresh()
        if hasattr(self, 'expert_profile_inspection_warning'):
            self.expert_profile_inspection_warning.hide()
        from expert_stage_layout import refresh_context
        refresh_context(self)
        if not context[2]:
            return
        self._record_source_inspection_event(
            'GitHub kaynak incelemesi başladı.' if context[1] == 'github'
            else 'Yerel kaynak incelemesi başladı.')

        # Qt signals are weakly held by the background inspection orchestrator.
        # MainWindow._on_profile_inspected retains the request/context freshness guard.
        from source_inspection_worker import start_source_inspection
        component = self.selected_source_component()
        if component is not None:
            from functools import partial
            inspect_profile = partial(inspect_profile, component=component)
        logo_context = (context, component)
        logo_selection = getattr(self, '_source_logo_selection', None)
        # Saved choices are hints only; verification happens in the fresh worker
        # inventory, never by trusting an old stored path.
        if not logo_selection or logo_selection[0] != logo_context:
            from source_icon_preference import preference_key, KEY
            prefs = self.config.get(KEY, {}) if isinstance(self.config, dict) else {}
            persisted = prefs.get(preference_key(context, component)) if isinstance(prefs, dict) else None
            if isinstance(persisted, str) and persisted:
                logo_selection = (logo_context, persisted)
                self._source_logo_selection = logo_selection
        if logo_selection and logo_selection[0] == logo_context:
            selected_icon_path = logo_selection[1]
            original_inspector = inspect_profile
            def inspect_with_selected_logo(source, *, mode, include_icon):
                inspected = original_inspector(source, mode=mode, include_icon=include_icon)
                from source_logo_selection import apply_icon_choice
                return apply_icon_choice(inspected, source=source, mode=mode,
                                         choice=selected_icon_path)
            inspect_profile = inspect_with_selected_logo
        start_source_inspection(
            signals=self._profile_inspection_signals,
            shutdown=self._inspection_shutting_down,
            threads=self._inspection_threads,
            threads_lock=self._inspection_threads_lock,
            request_id=request_id, context=context,
            inspect_profile=inspect_profile, field_names=FIELD_NAMES)
