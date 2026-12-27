"""Source comparison, GitHub PR/sync, branch, and repository management for ReleaseCenterPanel."""
from pathlib import Path
from PySide6.QtWidgets import QFileDialog
from PySide6.QtWidgets import QLabel
from PySide6.QtWidgets import QMessageBox
from PySide6.QtWidgets import QPushButton
from PySide6.QtWidgets import QVBoxLayout
from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt
import re
from project_registry import registry_path
from github_sync import repositories

def _rcp_mod():
    import release_center_panel as _m
    return _m



class ReleaseCenterSourceMixin:
    def _source_instruction(self, title, description=''):
        """Non-interactive source-step caption, not a fake clickable card."""
        wrapper = QWidget(self)
        wrapper.setObjectName('releaseSourceInstruction')
        body = QVBoxLayout(wrapper)
        body.setContentsMargins(2, 5, 2, 3)
        body.setSpacing(3)
        heading = QLabel(title)
        heading.setObjectName('releaseArtifactSectionHeading')
        body.addWidget(heading)
        if description:
            hint = QLabel(description)
            hint.setWordWrap(True)
            hint.setObjectName('releaseChooserSubtitle')
            body.addWidget(hint)
        return wrapper

    def _refresh_source_publish(self):
        app = self.host.selected_application_id()
        meta = getattr(self.host, 'project_meta', {}).get(app, {})
        self.source_release_app.setText(meta.get('name') or 'Yeni uygulama / kayıt henüz seçilmedi')
        if not self.source_release_version.text().strip():
            self.source_release_version.setText(self.host.version.text().strip())
        self._set_source_publish_mode(self.host.source_mode, update_host=False)

    def _set_source_publish_mode(self, mode, *, update_host=True):
        if update_host:
            self.host._set_source_mode(mode)
        self.source_release_github.setChecked(mode == 'github')
        self.source_release_local.setChecked(mode == 'computer')
        local = mode == 'computer'
        self.source_release_path.setVisible(local)
        self.source_release_browse.setVisible(local)
        app = self.host.selected_application_id()
        raw = (self.host._local_source_entries.get(app) or
               self.host._local_source_folders.get(app, ''))
        self.source_release_path.setText(str(raw or ''))
        self.source_release_version.setVisible(bool(raw) if local else bool(app))
        self.source_release_version_label.setVisible(self.source_release_version.isVisible())
        self.source_release_status.setText(
            ('Yerel kaynak seçildi.' if raw else 'Bir ZIP dosyası veya klasör seçin.') if local
            else ('Kayıtlı GitHub deposu kullanılacak.' if app else
                  'GitHub kaynağından yayın için bir uygulama kaydı seçin.'))
        if local and raw and (not self._source_profile_pending or self._source_profile_pending != str(raw)):
            self._inspect_local_release_source(str(raw))
        elif not local:
            self.source_release_detected.clear()
            self.source_release_detected.hide()
            self.source_release_register.hide()
        elif not raw:
            self.source_release_detected.clear()
            self.source_release_detected.hide()

    def _choose_source_publish_path(self):
        """Source browsing must work without a pre-registered application."""
        app = self.host.selected_application_id()
        self.host._choose_unified_local_source(independent=not bool(app))
        self._set_source_publish_mode(self.host.source_mode, update_host=False)

    def _inspect_local_release_source(self, source):
        if source == self._source_profile_pending:
            return
        self._source_profile_pending = source
        self._source_profile_result = {}
        self.source_release_register.hide()
        self.source_release_detected.setText('Proje bilgileri okunuyor…')
        self.source_release_detected.show()
        if self._source_profile_worker is not None:
            return  # Queued source gets inspected after the current worker exits.
        self._start_local_profile_worker()

    def _start_local_profile_worker(self):
        if not self._source_profile_pending or self._source_profile_worker is not None:
            return
        worker = _rcp_mod().SourceProfileWorker(self._source_profile_pending, self)
        self._source_profile_worker = worker
        worker.completed.connect(self._local_profile_completed)
        worker.finished.connect(self._local_profile_finished)
        self._run_release_read(worker, 'Yerel kaynak kimliğini oku', show=False)

    def _local_profile_completed(self, source, profile, error):
        if source != self._source_profile_pending:
            return
        if error:
            self.source_release_detected.setText('Kaynak bilgileri okunamadı: ' + error)
            return
        self._source_profile_result = dict(profile)
        self.source_release_register.setVisible(bool(profile.get('name') and profile.get('app_id')
                                                    and 'eklentisi' not in str(profile.get('technology') or '').casefold()))
        name = profile.get('name') or 'Belirlenemedi'
        technology = profile.get('technology') or 'Belirlenemedi'
        version = profile.get('version') or 'Belirlenemedi'
        self.source_release_detected.setText(
            f'{name} · {version} · {technology}')
        self.source_release_version.setVisible(True)
        self.source_release_version_label.setVisible(True)
        if profile.get('version') and not self.source_release_version.text().strip():
            self.source_release_version.setText(profile['version'])

    def _local_profile_finished(self):
        finished = self._source_profile_worker
        self._source_profile_worker = None
        if finished is not None and finished.source != self._source_profile_pending:
            self._start_local_profile_worker()

    def _register_local_release_source(self):
        import hashlib
        from project_registry import load, save_project
        from local_source_prepare import _path_has_link_component
        from path_safety import resolve_existing

        source = self.source_release_path.text().strip()
        profile = self._source_profile_result
        if source != self._source_profile_pending or not profile.get('app_id') or not profile.get('name'):
            return
        if getattr(self.host, 'thread', None) is not None:
            return
        registry = registry_path()
        try:
            path = resolve_existing(source)
            if _path_has_link_component(path):
                raise ValueError('Kaynak bağlantı içeriyor.')
            existing = load(registry)
            if any(p.get('app_id') == profile['app_id'] or p['repository'].casefold() == str(path).casefold()
                   for p in existing):
                raise ValueError('Bu uygulama kimliği veya kaynak zaten kayıtlı.')
            from generic_exe import repository
            from github_sync import repositories
            url = profile.get('url', '')
            if url.startswith('https://github.com/'):
                if repository(url).casefold() in {repo.casefold() for repo in repositories().values()}:
                    raise ValueError('Kaynak deposu mevcut bir uygulamaya ait. Yeni kayıt yerine o kaydı kullanın.')
            if QMessageBox.question(self, 'Uygulama kaydı',
                    f"{profile['name']}\nUygulama kimliği: {profile['app_id']}\n{path}\n\n"
                    'Bu yerel kaynak ayrı bir uygulama olarak kaydedilsin mi?',
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
            slug = 'local-' + hashlib.sha256(profile['app_id'].encode()).hexdigest()[:16]
            save_project(registry, {'id': slug, 'name': profile['name'], 'source_type': 'local',
                                    'source_path': str(path), 'app_id': profile['app_id'],
                                    'kind': 'windows', 'enabled': True})
            self.host._load_project_choices()
            self.host._changed_category(self.host.category_choice.currentText())
            self.refresh()
            self.source_release_register.hide()
            self.source_release_status.setText('Uygulama kaydı oluşturuldu. İmza ve yayın güven profili ayrıca doğrulanır.')
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, 'Uygulama kaydedilemedi', str(exc))

    def _start_source_publish(self):
        if getattr(self.host, 'thread', None) is not None:
            QMessageBox.warning(self, 'İşlem sürüyor', 'Önce mevcut işlemi tamamlayın.')
            return
        app = self.host.selected_application_id()
        if self.host.source_mode == 'computer':
            raw = (self.host._local_source_entries.get(app) or self.host._local_source_folders.get(app)
                   or self.source_release_path.text().strip())
            if not raw:
                QMessageBox.warning(self, 'Kaynak gerekli', 'Yerel ZIP veya klasör seçin.')
                return
        else:
            from github_sync import repositories
            from registered_project_sync import registered_repository
            raw = registered_repository(app, getattr(self.host, 'project_meta', {}), repositories())
            if not raw or Path(raw).is_absolute():
                QMessageBox.warning(self, 'GitHub kaynağı gerekli', 'Kaynak deposu kayıtlı uygulamayı seçin.')
                return
        if self.host.source_mode == 'computer' and not self.host._expert_profile_context()[2]:
            self.host._local_source_entries[app] = raw
        self.host._start_automatic_stages(release=True, target_version=self.source_release_version.text().strip(),
                                          setup=True)

    def _security_audit_target(self, source_dir=None):
        target = Path(source_dir) if source_dir else Path(__file__).resolve().parents[2]
        if source_dir is None:
            ctx_fn = getattr(self.host, '_expert_profile_context', None)
            ctx = ctx_fn() if callable(ctx_fn) else ()
            if len(ctx) >= 3 and ctx[1] == 'computer' and ctx[2] and Path(str(ctx[2])).is_dir():
                target = Path(str(ctx[2]))
        return target

    @staticmethod
    def _security_audit_result(target):
        from packpilot_core.services.security_service import generate_cyclonedx_sbom, generate_spdx_sbom, scan_secrets
        report = scan_secrets(target, offline_mode=True)
        cdx = generate_cyclonedx_sbom(target, app_name=target.name, version='0.0.0')
        spdx = generate_spdx_sbom(target, app_name=target.name, version='0.0.0')
        status = 'ENGELLENDİ (gizli bilgi tespit edildi)' if report.blocked else 'TEMİZ (çevrimdışı tarama)'
        summary = (
            f'Güvenlik: {status} · Bulgu: {len(report.findings)} · '
            f'CycloneDX 1.5: {len(cdx["components"])} · SPDX 2.3: {len(spdx["packages"])}'
        )
        return {'report': report, 'cyclonedx': cdx, 'spdx': spdx, 'summary': summary}

    def run_security_and_sbom_audit(self, source_dir=None):
        """Synchronous explicit API for non-GUI callers and tests."""
        result = self._security_audit_result(self._security_audit_target(source_dir))
        if hasattr(self, 'security_sbom_status'):
            self.security_sbom_status.setText(result['summary'])
        return result

    def _start_security_sbom_audit(self):
        """Button path: perform scan off the GUI thread, render only on GUI."""
        from packpilot_core.ui.background_workers import CallableTaskWorker
        if getattr(self, '_security_audit_worker', None) is not None:
            return
        target = self._security_audit_target()
        self.security_sbom_button.setEnabled(False)
        self.security_sbom_status.setText('Kaynak ve bağımlılıklar inceleniyor…')
        worker = CallableTaskWorker(lambda: self._security_audit_result(target), parent=self)
        worker.completed.connect(self._security_audit_completed)
        worker.finished.connect(self._security_audit_worker_finished)
        self._security_audit_worker = worker
        worker.start()

    def _security_audit_completed(self, _context, result, error):
        if error is not None:
            self.security_sbom_status.setText(f'Güvenlik denetimi tamamlanamadı: {error}')
        else:
            self.security_sbom_status.setText(result['summary'])

    def _security_audit_worker_finished(self):
        worker = self.sender()
        if getattr(self, '_security_audit_worker', None) is worker:
            self._security_audit_worker = None
        self.security_sbom_button.setEnabled(True)
        if worker is not None:
            worker.deleteLater()

    def _reflow_source_context(self):
        # Keep repo confirmation and the six step labels usable at 800x600.
        if not hasattr(self, 'source_target_row'):
            return
        from PySide6.QtWidgets import QBoxLayout
        # The actual Release Center content is narrower than this widget by its
        # navigation sidebar, scroll frame and padding.
        narrow = self.width() < 880
        direction = (QBoxLayout.Direction.TopToBottom if narrow else
                     QBoxLayout.Direction.LeftToRight)
        if self.source_target_row.direction() != direction:
            self.source_target_row.setDirection(direction)
        for caption in getattr(self, 'source_flow_captions', ()):
            caption.setVisible(not narrow)
        for connector in getattr(self, 'source_flow_connectors', ()):
            connector.setMinimumWidth(2 if narrow else 0)
        self.source_repo_verification_status.setMinimumWidth(0)

    def _reflow_source_actions(self):
        """Show the three source actions in one balanced row when room permits.

        At narrow widths reflow rather than allowing the global 320px action
        standard or Qt minimum sizes to squeeze and overlap the labels.
        """
        if not hasattr(self, 'source_action_grid'):
            return
        width = max(0, self.width())
        columns = 3 if width >= 740 else (2 if width >= 520 else 1)
        if getattr(self, '_source_action_columns', None) == columns:
            return
        self._source_action_columns = columns
        for button in self.source_action_buttons:
            self.source_action_grid.removeWidget(button)
        for index, button in enumerate(self.source_action_buttons):
            self.source_action_grid.addWidget(button, index // columns, index % columns)
        for index in range(3):
            self.source_action_grid.setColumnStretch(index, 1 if index < columns else 0)
            self.source_action_grid.setColumnMinimumWidth(index, 0)

    def _sync_home_application(self):
        """Mirror saved/enabled built-in and custom apps, not static catalog."""
        if not hasattr(self, 'home_application'):
            return
        from app_badges import make_app_icon
        previous = self.host.selected_application_id()
        combo = self.home_application
        # Cache identity includes all displayed names, icon paths and category.
        profiles = dict(getattr(self.host, 'project_meta', {}))
        selected_category = self.host.category_choice.currentText()
        fingerprint = (previous, selected_category, tuple(sorted(
            (identity, str(meta.get('name')), str(meta.get('kind')),
             str(meta.get('logo'))) for identity, meta in profiles.items())))
        if getattr(self, '_home_selector_signature', None) == fingerprint:
            return
        combo.blockSignals(True)
        combo.clear()
        combo.addItem('Uygulama seçin…', '')
        # The host owns one active application catalog. Do not inject
        # unregistered built-ins or unrelated GitHub repositories here: those
        # belong to explicit add/import operations, not the active selector.
        profiles = dict(getattr(self.host, 'project_meta', {}))
        category_box = getattr(self, 'home_category', None)
        selected_category = self.host.category_choice.currentText()
        if category_box is not None:
            category_box.blockSignals(True)
            match = category_box.findText(selected_category)
            if match >= 0:
                category_box.setCurrentIndex(match)
            category_box.blockSignals(False)
        is_extension = selected_category == 'Tarayıcı Eklentileri'
        for identity, meta in sorted(profiles.items(), key=lambda item: item[1]['name'].casefold()):
            if (meta.get('kind') == 'extension') != is_extension:
                continue
            name = meta['name']
            app_icon = make_app_icon(name, identity, kind=meta.get('kind', 'windows'), logo_path=meta.get('logo'))
            combo.addItem(app_icon, name, identity)
        index = combo.findData(previous)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.blockSignals(False)
        self._home_selector_signature = fingerprint
        summary = getattr(self, 'home_selection_summary', None)
        if summary is not None:
            selected = combo.currentText() if combo.currentData() else ''
            summary.setText(
                f'Seçili uygulama: {selected} · Yayın işlemleri son onay gerektirir.'
                if selected else 'Uygulama seçilmedi · Kaynaktan yayımlama için doğrudan kaynak da seçebilirsiniz.')

    def refresh_source_intelligence(self, *, force=False):
        """Display only the currently selected source's fresh preview.

        No GitHub request, build, signing, or publication is performed here.
        """
        if not hasattr(self, 'home_source_intelligence'):
            return
        # Source analysis is expensive and must not rerun on every navigation.
        # The selected source, component, commit, app and metadata fingerprint
        # form the in-memory cache identity. Explicit refresh bypasses cache.
        context = (self.host._expert_profile_context()
                   if hasattr(self.host, '_expert_profile_context') else ())
        meta = getattr(self.host, 'project_meta', {}).get(
            self.host.selected_application_id(), {})
        signature = (self.host.selected_application_id(), context,
                     getattr(self.host, '_expert_source_commit', ''),
                     repr(sorted(meta.items())))
        if not force and getattr(self, '_source_preview_signature', None) == signature:
            return
        if hasattr(self.host, '_refresh_source_component_controls'):
            self.host._refresh_source_component_controls()
        from source_intelligence_summary import shared_evidence_summary
        information = self.host.current_source_information()
        self.home_source_intelligence.setText(shared_evidence_summary(information))
        from source_intelligence_summary import shared_group_details
        from source_preparation_hints import preparation_hint_text
        from source_preparation_audit import preparation_audit_text
        self.home_source_intelligence.setToolTip(shared_group_details(information) + "\n\n" + preparation_hint_text(information) + "\n\n" + preparation_audit_text(information))
        self._source_preview_signature = signature

    def _selected_draft_record(self):
        view = self._version_views.get(1)
        if not view or self._version_app != self.versions_app.currentData():
            return None
        row = view['table'].currentRow()
        drafts = [record for record in self._version_records if record['draft']]
        return drafts[row] if 0 <= row < len(drafts) else None

    def _draft_selection_changed(self):
        chosen = self._selected_draft_record()
        view = self._version_views.get(1)
        if view:
            for key in ('verify', 'publish'):
                view[key].setEnabled(chosen is not None and
                    self._version_worker is None and
                    getattr(self.host, 'thread', None) is None)

    def _resume_selected_draft(self, operation):
        """Bind a GitHub draft to its exact owned local job; never publish from list metadata."""
        record = self._selected_draft_record()
        app = self.versions_app.currentData()
        if not record or not app or not record['draft']:
            QMessageBox.warning(self, 'Taslak seçimi', 'Önce bir GitHub taslağı seçin.')
            return
        if getattr(self.host, 'thread', None) is not None:
            QMessageBox.warning(self, 'Devam eden işlem', 'Aktif işlem tamamlanmadan yayın başlatılamaz.')
            return
        try:
            from release_center_jobs import list_managed_jobs
            from common_job_workspace import state
            from packpilot_core.services.job_review import require_reviewed_candidate
            from release_draft_recovery import matching_jobs, matching_pending_drafts
            directory = Path(__file__).resolve().parents[2] / 'Jobs'
            jobs = list_managed_jobs(directory, app)
            matches = matching_jobs(jobs, record, state)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            QMessageBox.warning(self, 'Taslak kanıtları', str(exc))
            return
        if not matches and operation == 'publish':
            pending = matching_pending_drafts(self.host.config, app, record)
            if len(pending) > 1:
                QMessageBox.warning(self, 'Birden fazla paket', 'Aynı taslağa uyan birden fazla Setup kaydı bulundu. Yeni Yayın ekranından doğru Setup dosyasını seçin.')
                return
            if pending:
                resume = pending[0]
                if not Path(resume['artifact']).is_file():
                    filename, _ = QFileDialog.getOpenFileName(self, 'Mevcut Setup dosyasını seç', str(Path(resume['artifact']).parent), 'Windows Setup (*.exe)')
                    if not filename:
                        return
                    resume = {**resume, 'artifact': filename}
                if QMessageBox.question(self, 'Mevcut taslaktan devam et',
                        f'{record["repository"]} / {record["tag"]}\n\n'
                        'Yerel Setup ve kayıtlı yayın kanıtları yeniden kontrol edilecek. Yayın kendiliğinden başlatılmaz. Devam edilsin mi?',
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    return
                try:
                    self._bind_draft_application(app, record['version'])
                except ValueError as exc:
                    QMessageBox.warning(self, 'Uygulama eşleşmedi', str(exc))
                    return
                self.host._open_release_preparation(resume=resume)
                return
        if not matches:
            QMessageBox.warning(self, 'Yerel yayın işi bulunamadı',
                f'{record["version"]} taslağı GitHub üzerinde mevcut; ancak bu taslağa ait '
                'doğrulanabilir yerel yayın işi bulunamadı. Taslağı silmeyin. '
                'Orijinal Jobs/job-… klasörünü geri yükleyip tekrar deneyin. '
                'Yalnızca GitHub dosya listesiyle doğrudan yayın yapılamaz.')
            return
        if len(matches) != 1:
            QMessageBox.warning(self, 'Birden fazla yayın işi',
                'Taslağa uyan birden fazla yerel iş bulundu. Doğrulanmış İşler ekranından '
                'doğru işi açıkça seçin; otomatik seçim yapılmadı.')
            return
        candidate = matches[0]
        try:
            require_reviewed_candidate(candidate, app=app, version=record['version'])
        except (ValueError, OSError, KeyError, TypeError) as exc:
            QMessageBox.warning(self, 'Yayın kanıtları geçersiz', str(exc))
            return
        message = (f'{record["repository"]} / {record["tag"]}\n'
                   f'Yerel yayın işi: {Path(candidate).name}\n\n'
                   'İşin imzası ve GitHub dosyalarının bütünlüğü yeniden doğrulanacak. '
                   'Bu işlem kendiliğinden herkese açık yayın yapmaz. Devam edilsin mi?')
        if QMessageBox.question(self, 'Mevcut taslaktan devam et', message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            self._bind_draft_application(app, record['version'])
            from release_session_bridge import adopt_job
            require_reviewed_candidate(candidate, app=app, version=record['version'])
            new_session = adopt_job(self.host._release_session, candidate, app)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            QMessageBox.warning(self, 'Yayın bağlamı eşleşmedi', str(exc))
            return
        self.host._release_session = new_session
        if hasattr(self.host, 'recovery_panel') and hasattr(self.host.recovery_panel, 'job'):
            self.host.recovery_panel.job.setText(str(candidate))
        if operation == 'verify':
            self.host._verify_release_draft()
        else:
            # The existing publish handler independently rechecks the draft,
            # trusted key, Windows evidence and *typed* target-bound approval.
            self.host._publish_release_job()

    def _bind_draft_application(self, app, version):
        from catalog import CATEGORIES
        from release_preparation_dialog import select_application
        # Keep the selected draft list stable while the canonical selector changes.
        self._versions_local_choice = True
        if self.host.selected_application_id() != app:
            select_application(self.host, CATEGORIES, app, version)
        elif self.host.version.text().strip() != version:
            self.host.version.setText(version)
        if (self.host.selected_application_id() != app or
                self.host.version.text().strip() != version):
            raise ValueError('Seçili taslağın uygulama ve sürümü etkin kayıtla eşleşmedi.')

    def show_source_plan(self, plan):
        sections = (('added', 'Eklenecek dosyalar'), ('modified', 'Değiştirilecek dosyalar'),
                    ('deleted', 'Silinecek dosyalar'), ('workflow_changes', 'GitHub Actions workflow değişiklikleri (ayrı onay gerekli)'),
                    ('protected', 'Korunacak dosyalar'))
        self.source_plan_details.setPlainText('\n\n'.join(
            title + '\n' + ('\n'.join(plan.get(key, [])) or 'Yok') for key, title in sections))

    def _open_source_pr_actions(self):
        # Opens only the user's verified repository Actions page. Opening does
        # not dispatch a workflow or make a remote mutation.
        app = self.source_pr_app.currentData()
        repo = repositories().get(app) if app else None
        if not isinstance(repo, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
            QMessageBox.warning(self, 'GitHub Actions', 'Önce kayıtlı bir GitHub uygulaması seçin.')
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        if not QDesktopServices.openUrl(QUrl(f'https://github.com/{repo}/actions')):
            QMessageBox.warning(self, 'GitHub Actions', 'GitHub Actions sayfası açılamadı.')

    def _source_pr_refresh(self):
        if self._source_pr_list_worker is not None or self.host.thread is not None:
            return
        app = self.source_pr_app.currentData()
        from registered_project_sync import registered_repository
        repo = registered_repository(app, getattr(self.host, 'project_meta', {}), repositories()) if app else None
        if not repo:
            self.source_pr_status.setText('Önce yukarıdan kaynak deposu kayıtlı bir uygulama seçin.')
            return
        self._source_pr_application_changed()
        self.source_pr_status.setText('GitHub PR listesi okunuyor…')
        self.source_pr_buttons[0].setEnabled(False)
        worker = _rcp_mod().SourcePRListWorker(app, repo, self)
        self._source_pr_list_worker = worker
        worker.completed.connect(self._source_pr_loaded)
        worker.finished.connect(self._source_pr_finished)
        self._run_release_read(worker, 'GitHub PR listesini oku', show=False)

    def _source_pr_loaded(self, app, repo, records, error):
        from registered_project_sync import registered_repository
        if (self.source_pr_app.currentData() != app or
                registered_repository(app, getattr(self.host, 'project_meta', {}), repositories()) != repo):
            self.source_pr_status.setText('Uygulama/depo değişti; PR listesini yenileyin.')
            return
        self.source_pr_combo.blockSignals(True)
        previous = self.source_pr_combo.currentData()
        self.source_pr_combo.clear()
        self.source_pr_combo.addItem('PR seçin…', None)
        if error:
            self.source_pr_status.setText(error)
            self._source_pr_records = {}
            self._populate_source_chain_pr(app, repo, [])
        else:
            self._source_pr_records = {row['number']: row for row in records}
            self._source_pr_context = (app, repo)
            # Keep Source Sending's chain synchronized with PR Management.
            self._populate_source_chain_pr(app, repo, records)
            for row in records:
                label = ('Taslak' if row.get('isDraft') else row.get('state'))
                self.source_pr_combo.addItem(f"#{row['number']} · {label} · {row.get('title') or 'Başlıksız'}", row['number'])
            index = self.source_pr_combo.findData(previous)
            if index >= 0:
                self.source_pr_combo.setCurrentIndex(index)
            self.source_pr_status.setText(f'{repo} · {len(records)} PR listelendi. Son işlem için yeniden kontrol gerekir.')
        self.source_pr_combo.blockSignals(False)
        self._source_pr_selected()

    def _source_pr_finished(self):
        self._source_pr_list_worker = None
        self.source_pr_buttons[0].setEnabled(bool(self.source_pr_app.currentData()))

    def _source_pr_application_changed(self):
        self._source_pr_context = None
        self._source_pr_records.clear()
        self.source_pr_combo.clear()
        self.source_pr_combo.addItem('Önce PR listesini yenileyin', None)
        self.source_pr_detail.clear()
        selected = bool(self.source_pr_app.currentData())
        self.source_pr_status.setText('PR listesini yenileyin.' if selected else 'Önce bir uygulama seçin.')
        self.source_pr_buttons[0].setEnabled(selected and self._source_pr_list_worker is None)
        self._source_pr_selected()

    def _select_source_pr_application(self):
        self._pr_local_choice = True
        self._source_pr_application_changed()

    def _selected_source_pr(self):
        app = self.source_pr_app.currentData()
        if self._source_pr_context != (app, repositories().get(app)):
            return None
        return self._source_pr_records.get(self.source_pr_combo.currentData())

    def _source_pr_selected(self):
        record = self._selected_source_pr()
        for button in self.source_pr_buttons[1:]:
            button.setEnabled(bool(record))
        if not record:
            self.source_pr_detail.clear()
            return
        self.source_pr_detail.setPlainText(
            f"PR #{record['number']} · {record.get('title') or ''}\n"
            f"Durum: {record.get('state')} · Taslak: {'Evet' if record.get('isDraft') else 'Hayır'}\n"
            f"Dal: {record.get('headRefName')} → {record.get('baseRefName')}\n"
            f"Commit: {record.get('headRefOid')}\n"
            f"Adres: {record.get('url')}")

    def _source_pr_check(self):
        record = self._selected_source_pr()
        if not record or self.host.thread is not None:
            return
        import sys
        from pathlib import Path
        app, repo = self._source_pr_context
        self.host._launch([sys.executable, str(Path(__file__).resolve().parents[2] / 'src' / 'github' / 'github_pr_gate.py'),
                           '--app', app, '--pr', str(record['number']), '--expected-repo', repo],
                          'GitHub PR ve CI durum kontrolü',
                          workflow_stages=['GitHub PR kaydını oku', 'Değişen dosyaları ve CI sonucunu göster'])

    def _populate_source_chain_pr(self, app, repo, records):
        if not hasattr(self, 'source_chain_pr'):
            return
        from registered_project_sync import registered_repository
        selected_app = self.source_app_choice.currentData()
        expected = registered_repository(selected_app, getattr(self.host, 'project_meta', {}), repositories()) if selected_app else None
        if (app, repo) != (selected_app, expected):
            return
        combo = self.source_chain_pr
        previous = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem('PR seçin…', None)
        for row in records:
            if row.get('state') == 'OPEN':
                label = 'Taslak' if row.get('isDraft') else 'İncelemeye hazır'
                combo.addItem(f"#{row['number']} · {label} · {row.get('title') or ''}", row['number'])
        idx = combo.findData(previous)
        if idx < 0 and combo.count() == 2:
            idx = 1
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)
        self._source_chain_pr_changed()

    def _source_chain_source_changed(self, _path):
        self._source_flow_verified = set()
        # Changing the upload input invalidates the PR selection displayed
        # for that specific source. Existing GitHub PRs are not modified.
        if not hasattr(self, 'source_chain_pr'):
            return
        self.source_chain_pr.clear()
        self.source_chain_pr.addItem('Kaynak değişti · PR listesini yenileyin', None)
        self._source_chain_pr_changed()
        self.source_chain_note.setText('Yeni kaynak seçildi. Önce değişiklikleri inceleyin; PR işlemlerinde güncel liste gerekir.')

    def _source_chain_refresh(self):
        # Reuse PR Management's asynchronous list worker (no second GitHub
        # request and no custom, weaker PR state reader).
        app = self.source_app_choice.currentData()
        if not app or not hasattr(self, 'source_pr_app'):
            return
        index = self.source_pr_app.findData(app)
        if index < 0:
            self.source_chain_note.setText('Uygulamanın PR deposu bulunamadı.')
            return
        if self.source_pr_app.currentIndex() != index:
            self.source_pr_app.setCurrentIndex(index)
        self._source_pr_refresh()
        self.source_chain_note.setText('Güncel PR listesi okunuyor. GitHub durumuna göre sonraki adımı seçin.')

    def _selected_chain_pr(self):
        if not hasattr(self, 'source_chain_pr'):
            return None
        app = self.source_app_choice.currentData()
        from registered_project_sync import registered_repository
        repo = registered_repository(app, getattr(self.host, 'project_meta', {}), repositories()) if app else None
        if not repo or self._source_pr_context != (app, repo):
            return None
        return self._source_pr_records.get(self.source_chain_pr.currentData())

    def _source_chain_pr_changed(self):
        if not hasattr(self, 'source_chain_ready_button'):
            return
        record = self._selected_chain_pr()
        available = bool(record) and self.host.thread is None
        self.source_chain_ready_button.setEnabled(available and bool(record.get('isDraft')))
        # Do not use a stale list isDraft flag to block the merge button:
        # the merge worker authoritatively rechecks current GitHub state.
        self.source_chain_merge_button.setEnabled(available)
        if record:
            self.source_chain_note.setText(
                f"PR #{record['number']} · {'Taslak' if record.get('isDraft') else 'İncelemeye hazır (liste anı)'} · "
                'GitHub kontrolü ve açık kullanıcı onayı olmadan birleştirilmez.')

    def _source_pr_action(self, action, *, from_chain=False):
        record = self._selected_chain_pr() if from_chain else self._selected_source_pr()
        if not record or self.host.thread is not None:
            return
        from github_pr_management import _repo, SHA
        import sys
        app, repo = self._source_pr_context
        if repo != _repo(app):
            return
        number = record['number']
        sha = record.get('headRefOid') or ''
        branch = record.get('headRefName') or ''
        if not SHA.fullmatch(sha) or record.get('baseRefName') != 'main':
            QMessageBox.warning(self, 'PR doğrulama', 'PR commit veya hedef dal bilgisi geçerli değil.')
            return
        if action in ('ready', 'close') and record.get('state') != 'OPEN':
            QMessageBox.warning(self, 'PR durumu', 'Bu işlem yalnızca açık PR için kullanılabilir.')
            return
        if action == 'ready' and not record.get('isDraft'):
            QMessageBox.warning(self, 'PR durumu', 'Seçilen PR zaten taslak değil.')
            return
        # PR lists are snapshots. A PR can be marked ready after the list was
        # fetched, so never reject a merge based on its stale isDraft flag.
        # github_pr_merge.py fetches live GitHub PR state, target and SHA; branch protection stays remote.
        if action == 'merge' and record.get('state') != 'OPEN':
            QMessageBox.warning(self, 'PR durumu', 'Merge için açık bir PR seçin ve durumunu yenileyin.')
            return
        if action == 'delete-branch' and record.get('state') not in ('CLOSED', 'MERGED'):
            QMessageBox.warning(self, 'PR durumu', 'Kaynak dalı yalnızca kapanmış veya birleştirilmiş PR için silinebilir.')
            return
        labels = {'ready': 'İncelemeye hazır yap', 'merge': 'ANA DEPOYA BİRLEŞTİR',
                  'close': 'PR’ı kapat', 'delete-branch': 'PR kaynak dalını SİL'}
        message = (f"Depo: {repo}\nPR #{number}: {record.get('title') or ''}\n"
                   f"Hedef: main\nCommit: {sha}\nKaynak dal: {branch}\n\n"
                   f"İşlem: {labels[action]}\n"
                   'Sunucudaki commit işlemden hemen önce yeniden denetlenecek. '
                   'Bu işlem GitHub Release yayımlamaz. Devam edilsin mi?')
        if QMessageBox.question(self, 'GitHub PR işlem onayı', message,
              QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
              QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        root = Path(__file__).resolve().parents[2]
        if action == 'merge':
            command = [sys.executable, str(root / 'src' / 'github' / 'github_pr_merge.py'),
                       '--app', app, '--pr', str(number), '--expected-sha', sha, '--expected-repo', repo]
        else:
            command = [sys.executable, str(root / 'src' / 'github' / 'github_pr_management.py'),
                       '--app', app, '--repo', repo, '--pr', str(number),
                       '--expected-sha', sha, '--action', action]
            if action == 'delete-branch':
                command += ['--expected-branch', branch]
        self.source_pr_status.setText('PR işlemi ortak işlem günlüğünde başlatılıyor; bitince listeyi yenileyin.')
        if from_chain:
            self.source_chain_note.setText('İşlem başlatıldı. Tamamlanınca PR listesini yenileyin; otomatik birleştirme yapılmaz.')
            self._set_source_active_step(5 if action == 'ready' else 6)
        self.host._launch(command, 'GitHub PR · ' + labels[action],
                          workflow_stages=['PR ve depoyu doğrula', 'Commit ve güvenlik koşullarını denetle',
                                           'Onaylanan işlemi GitHub’a gönder', 'GitHub sonucunu işle'])

    def _sync_source_application_selector(self):
        """Mirror the canonical registered app catalog on the PR screen."""
        if not hasattr(self, 'source_app_choice'):
            return
        from app_badges import make_app_icon
        combo = self.source_app_choice
        selected = self.host.selected_application_id()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem('Uygulama seçin…', '')
        for identity, meta in sorted(getattr(self.host, 'project_meta', {}).items(),
                                     key=lambda pair: pair[1].get('name', '').casefold()):
            name = meta.get('name') or identity
            combo.addItem(make_app_icon(name, identity, kind=meta.get('kind', 'windows'),
                                        logo_path=meta.get('logo')), name, identity)
        idx = combo.findData(selected)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)

    def _source_application_changed(self):
        """Use the already vetted shared-catalog application selection path."""
        if hasattr(self, 'source_chain_pr'):
            self.source_chain_pr.clear()
            self.source_chain_pr.addItem('Kaynak değişti · PR listesini yenileyin', None)
            self._source_chain_pr_changed()
        app = self.source_app_choice.currentData()
        if not app or app == self.host.selected_application_id():
            return
        idx = self.home_application.findData(app)
        if idx < 0:
            # The source may be of a different category; switch the canonical
            # category first and let the existing selector refresh itself.
            meta = getattr(self.host, 'project_meta', {}).get(app, {})
            kind = 'Tarayıcı Eklentileri' if meta.get('kind') == 'extension' else 'Windows Uygulamaları'
            cat = self.home_category.findText(kind)
            if cat >= 0:
                self.home_category.setCurrentIndex(cat)
            idx = self.home_application.findData(app)
        if idx >= 0:
            self.home_application.setCurrentIndex(idx)
        else:
            self.source_repo_verification_status.setText(
                'Uygulama seçilemedi. Kayıtlı uygulamaları yenileyin.')
            self._sync_source_application_selector()

    def _verify_private_source_repository(self):
        """Check only selected repository metadata; never push or create a PR."""
        if self._private_repo_check_worker is not None:
            return
        app = self.host.selected_application_id()
        from registered_project_sync import registered_repository
        repo = registered_repository(app, getattr(self.host, 'project_meta', {}), repositories()) if app else None
        self._private_repo_check_result = None
        if self.host.thread is not None:
            self.source_repo_verification_status.setText(
                'Devam eden işlem bitmeden depo doğrulaması yapılamaz.')
            return
        if not app:
            self.source_repo_verification_status.setText(
                'Önce yukarıdaki Uygulama alanından kayıtlı bir uygulama seçin.')
            self.source_app_choice.setFocus()
            return
        if not repo:
            self.source_repo_verification_status.setText(
                'Bu uygulamaya kayıtlı hedef GitHub deposu bulunamadı. Uygulamalarım bölümünden depo bağlantısı ekleyin.')
            return
        self.source_repo_verification_status.setText('GitHub özel depo erişimi kontrol ediliyor…')
        self.source_repo_verify_button.setEnabled(False)
        worker = _rcp_mod().PrivateRepositoryVerificationWorker(app, repo, self)
        self._private_repo_check_worker = worker
        worker.completed.connect(self._private_source_repository_checked)
        worker.finished.connect(self._private_source_repository_check_finished)
        self._run_release_read(worker, 'Özel GitHub deposunu doğrula', show=False)

    def _private_source_repository_checked(self, app, repo, result, error):
        # Ignore responses belonging to a previous app/depot selection.
        current_app = self.host.selected_application_id()
        from registered_project_sync import registered_repository
        if current_app != app or registered_repository(current_app, getattr(self.host, 'project_meta', {}), repositories()) != repo:
            return
        if error or not result.get('verified') or not result.get('private'):
            self._private_repo_check_result = None
            self.source_repo_verification_status.setText(
                error or 'Hedef depo doğrulanamadı.')
            return
        self._private_repo_check_result = (app, repo)
        self.source_repo_verification_status.setText(
            '✓ Özel depo doğrulandı: ' + repo +
            ' · GitHub erişimi ve depo kimliği kontrol edildi. PR henüz açılmadı.')
        self._source_flow_verified.add(2)
        self._set_source_active_step(2)

    def _private_source_repository_check_finished(self):
        self._private_repo_check_worker = None
        self.source_repo_verify_button.setEnabled(True)

    def observe_source_pr_worker_step(self, number, description):
        text = str(description or '').casefold()
        # Only local-to-PR preview/upload jobs drive the Source Sending 6-step
        # timeline. PR management/merge/gate actions belong to steps 5/6.
        if 'yerel kaynak' not in text:
            return
        from source_pr_stage_feedback import source_pr_step_for_worker
        stage = source_pr_step_for_worker(
            number, uploading='taslak pr' in text and 'ön incelemesi' not in text)
        if stage is not None:
            self._set_source_active_step(stage)

    def source_pr_preview_verified(self):
        self._source_flow_verified.add(3)
        self._set_source_active_step(3)

    def source_pr_draft_verified(self):
        # A backend-reported confirmed draft is not the same as final publication.
        self._source_flow_verified.add(4)
        self._set_source_active_step(4)

    def _set_source_active_step(self, number):
        # Workflow labels must not imply that inspection or GitHub submission succeeded.
        for index, dot in enumerate(getattr(self, 'source_flow_dots', ()), 1):
            dot.setProperty('activeStep', index == number)
            dot.setProperty('verifiedStep', index in getattr(self, '_source_flow_verified', set()))
            dot.style().unpolish(dot)
            dot.style().polish(dot)
            dot.update()

    def _accept_source_upload_path(self, selected):
        """One validation gate for dialog selection, field click and drag/drop."""
        from archive_source import is_source_archive
        from local_source_prepare import _path_has_link_component
        try:
            path = Path(selected).expanduser().absolute()
            if not path.exists() or _path_has_link_component(path):
                raise ValueError('Kaynak bulunamadı veya bağlantılı bir yol içeriyor.')
            if not (path.is_dir() or is_source_archive(path)):
                raise ValueError('Yalnızca klasör veya ZIP/RAR/7z arşivi kabul edilir.')
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Geçersiz kaynak', str(exc))
            return False
        self.source_folder.setText(str(path))
        self._source_flow_verified.add(1)
        self._set_source_active_step(2)
        # Local file selection is a genuine validation event, unlike an
        # unverified repo/PR action. Show it immediately in the common journal.
        recorder = getattr(self.host, '_record_source_pr_selection', None)
        if callable(recorder):
            recorder()
        return True

    def _choose_source_upload_path(self):
        """Choose a file or the selected/current directory in the same dialog."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox
        current = Path(self.source_folder.text()).expanduser() if self.source_folder.text() else Path.home()
        directory = current if current.is_dir() else current.parent
        dialog = QFileDialog(self, 'Gönderilecek kaynak klasörü veya arşivi seç', str(directory))
        dialog.setOption(QFileDialog.DontUseNativeDialog, True)
        dialog.setFileMode(QFileDialog.ExistingFile)
        dialog.setNameFilters(['Kaynak arşivleri (*.zip *.rar *.7z *.tar *.tar.gz *.tgz *.tar.bz2 *.tar.xz)',
                               'Tüm dosyalar (*)'])
        chosen_folder = []
        button_box = dialog.findChild(QDialogButtonBox)
        if button_box is not None:
            folder_button = QPushButton('Bu klasörü seç')
            button_box.addButton(folder_button, QDialogButtonBox.ActionRole)
            def choose_folder():
                options = [Path(value) for value in dialog.selectedFiles()]
                selected = next((value for value in options if value.is_dir()),
                                Path(dialog.directory().absolutePath()))
                chosen_folder.append(str(selected))
                dialog.done(QDialog.Accepted)
            folder_button.clicked.connect(choose_folder)
        if dialog.exec() != QDialog.Accepted:
            return
        candidate = chosen_folder[0] if chosen_folder else next(iter(dialog.selectedFiles()), '')
        if candidate:
            self._accept_source_upload_path(candidate)

    def _choose_source_folder(self):
        self._choose_source_upload_path()

    def _choose_source_zip(self):
        self._choose_source_upload_path()

    def _download_source(self):
        if self.host.thread is not None or not self.host._require_application():
            return
        self.host._set_source_mode('github')
        self.host._sync()

    def _source_action(self, upload):
        if self.host.thread is not None or not self.host._require_application():
            return
        source = self.source_folder.text().strip()
        folder = bool(source) and Path(source).is_dir()
        from archive_source import is_source_archive
        archive = bool(source) and is_source_archive(source)
        if not (folder or archive):
            QMessageBox.warning(self, 'Kaynak gerekli', 'Önce güncel kaynak klasörünü veya ZIP/RAR/7z arşivini seçin.')
            return
        # Show the requested operation phase, never a false completion state.
        self._set_source_active_step(4 if upload else 3)
        self.host._local_to_github_pr(upload, source=source,
                                      source_mode='folder' if folder else 'zip-files',
                                      sync=self.source_upload_method.currentData() == 'sync')

    def _create_contract_delta_draft(self):
        """Use the independently verified delta CLI, never the full-Setup receipt path."""
        selected = self.app_combo.currentData()
        if (not selected or self.host.selected_application_id() != selected
                or self.host.current_app() != selected):
            QMessageBox.warning(self, 'Uygulama seçimi',
                'Önce Yayın Merkezi ile ana ekranda aynı uygulamayı seçin.')
            return
        if getattr(self.host, 'thread', None) is not None or self._version_worker is not None:
            QMessageBox.warning(self, 'Devam eden işlem',
                'Aktif paketleme veya yayın işlemi tamamlanmadan yeni taslak başlatılamaz.')
            return
        from contract_delta_draft_dialog import DeltaDraftDialog
        dialog = DeltaDraftDialog(self, expected_app=selected)
        if dialog.exec() != dialog.DialogCode.Accepted or not dialog.command:
            return
        # The worker and CLI re-verify all evidence. No publishing authority is granted.
        self.host._launch(dialog.command,
            'DELTA_ONLY GitHub taslağı · yeniden imza ve uzak dosya doğrulaması',
            workflow_stages=['Yerel iş ve paket kanıtlarını doğrula',
                             'Yeniden imzalama ve manifesti denetle',
                             'GitHub taslağını oluştur ve doğrula'],
            release_app=selected)

    def _load_previous_jobs(self):
        # No automatic selection: the user must explicitly adopt a job.
        from release_center_jobs import list_managed_jobs
        app = self.app_combo.currentData()
        self.previous_job_combo.clear()
        self.previous_job_combo.addItem('İş seçin…', '')
        if not app:
            self.previous_job_status.setText('Önce bir uygulama seçin.')
            return
        jobs = list_managed_jobs(Path(__file__).resolve().parents[2] / 'Jobs', app)
        for item in jobs:
            self.previous_job_combo.addItem(
                f"{item['version']} · {item['stage']} · {Path(item['path']).name}",
                item['path'])
        self.previous_job_status.setText(
            f'{len(jobs)} yönetilen iş bulundu. Devam etmek için bir işi açıkça seçin. '
            'Gerekli test, imza ve bütünlük kanıtları yayın öncesinde yeniden doğrulanacak.')

    def _review_previous_job(self):
        """Read-only worker review; neither unlock nor execute the selected job."""
        import sys
        candidate = self.previous_job_combo.currentData()
        app = self.app_combo.currentData()
        if not candidate or not app or self.host.current_app() != app:
            QMessageBox.warning(self, 'İş seçimi', 'Önce aynı uygulamaya ait bir yönetilen işi seçin.')
            return
        if getattr(self.host, 'thread', None) is not None:
            QMessageBox.warning(self, 'Devam eden işlem', 'Aktif işlem bitmeden inceleme başlatılamaz.')
            return
        from common_job_workspace import validate
        try:
            validate(candidate, app=app)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'İş doğrulaması başarısız', str(exc))
            return
        command = [sys.executable, str(Path(__file__).resolve().parents[2] / 'src' / 'release' / 'recovery_cli.py'),
                   'resume-review', '--job', str(candidate), '--app', app]
        self.host._launch(command, 'Yerel iş kanıtlarını incele',
                          workflow_stages=['İş klasörü ve kanıtlarını doğrula'])

    def _recover_previous_job(self):
        """Explicit local recovery only; worker rechecks the lease and marker."""
        import sys
        candidate = self.previous_job_combo.currentData()
        app = self.app_combo.currentData()
        if not candidate or not app or self.host.current_app() != app:
            QMessageBox.warning(self, 'İş seçimi', 'Önce aynı uygulamaya ait bir yönetilen işi seçin.')
            return
        if getattr(self.host, 'thread', None) is not None:
            QMessageBox.warning(self, 'Devam eden işlem', 'Aktif işlem bitmeden kurtarma başlatılamaz.')
            return
        try:
            from job_lock import local_recovery_arguments
            options = local_recovery_arguments(candidate, app=app,
                version=self.host.version.text().strip() or None)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Kurtarma engellendi', str(exc))
            return
        if QMessageBox.question(self, 'Kesinti kurtarma onayı',
                'Önceki PackPilot işleminin ve başlattığı TÜM alt süreçlerin durduğunu bağımsız olarak kontrol ettiniz mi? '
                'Kesilen aşama ve sonrasındaki kanıtlar geçersiz kılınacak; dosyalar korunacak. '
                'Test, derleme veya yayın otomatik başlatılmayacak.',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        command = [sys.executable, str(Path(__file__).resolve().parents[2] / 'src' / 'release' / 'recovery_cli.py'),
                   'recover-local-lock', *options, '--confirm-processes-stopped']
        self.host._launch(command, 'Kesilen yerel işin kilidini kurtar',
                          workflow_stages=['İş kilidi ve kesinti işaretini kurtar'])

    def _adopt_previous_job(self):
        from release_session_bridge import adopt_job
        candidate = self.previous_job_combo.currentData()
        app = self.app_combo.currentData()
        if not candidate or not app:
            QMessageBox.warning(self, 'İş seçimi', 'Önce bir yönetilen işi seçin.')
            return
        if getattr(self.host, 'thread', None) is not None:
            QMessageBox.warning(self, 'Devam eden işlem', 'Aktif işlem bitmeden başka bir işe geçilemez.')
            return
        if self.host.current_app() != app:
            QMessageBox.warning(self, 'Uygulama seçimi uyuşmuyor',
                                'Önce ana paketleme ekranından aynı uygulamayı seçin.')
            return
        try:
            from packpilot_core.services.job_review import require_reviewed_candidate
            require_reviewed_candidate(candidate, app=app, version=self.host.version.text().strip() or None)
            session = adopt_job(self.host._release_session, candidate, app)
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'İş doğrulaması başarısız', str(exc))
            return
        self.host._release_session = session
        if hasattr(self.host, 'recovery_panel'):
            self.host.recovery_panel.job.setText(session['job'])
        self.previous_job_status.setText('Yayın işi seçildi: ' + Path(session['job']).name +
            '. Yayın kontrolleri kanıtları yeniden doğrular; taslak veya yayın başlatılmadı.')

    def _open_github_new_repository(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl('https://github.com/new'))

    def sync_application(self, app):
        """All release views use the shared header; invalidate stale local context."""
        changed = app != self._selected_context
        self._selected_context = app
        for combo in (self.app_combo, self.mapping_app):
            combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(app) if app else -1)
            combo.blockSignals(False)
        meta = getattr(self.host, 'project_meta', {}).get(app, {}) if app else {}
        source_details = ''
        if meta.get('technology'):
            source_details += ' · Teknoloji: ' + str(meta['technology'])
        if meta.get('source_version'):
            source_details += ' · Kaynak sürümü: ' + str(meta['source_version'])
        self.application_context.setText(
            'Seçili uygulama: ' + self.host.app_choice.currentText() + source_details if app else
            'Başlangıç ekranından bir uygulama seçin.')
        from registered_project_sync import registered_repository
        repo = registered_repository(app, getattr(self.host, 'project_meta', {}), repositories()) if app else ''
        self._refresh_release_app_choices(app)
        self.source_target.setText('Hedef özel GitHub deposu: ' + (repo or 'Seçilmedi'))
        if getattr(self, '_private_repo_check_result', None) != (app, repo):
            self._private_repo_check_result = None
            self.source_repo_verification_status.setText('Henüz doğrulanmadı' if repo else
                                                        'Önce kayıtlı uygulama ve depo seçin.')
        self._sync_source_application_selector()
        self.source_repo_verify_button.setEnabled(
            self._private_repo_check_worker is None and self.host.thread is None)
        if changed:
            self.source_folder.clear()
            self.previous_job_combo.clear()
            self.previous_job_combo.addItem('İş seçin…', '')
            self.previous_job_status.setText('Seçili uygulamanın işlerini yeniden listeleyin.')
        self._show_target()
        self._show_mapping()
        self._sync_home_application()
        self.refresh_source_intelligence(force=changed)

    def _refresh_github_repositories(self, *, after_login=False):
        """Read-only GitHub repository discovery outside the GUI thread."""
        if self._repository_worker is not None:
            if after_login:
                self._repository_refresh_pending = True
            return
        self.repository_status.setText('GitHub depoları alınıyor…')
        self.refresh_repos_button.setEnabled(False)
        worker = _rcp_mod().RepositoryListWorker(self)
        self._repository_worker = worker
        worker.completed.connect(self._repositories_loaded)
        worker.finished.connect(self._repository_worker_finished)
        stack = getattr(self.host, 'stage_stack', None)
        self._run_release_read(worker, 'GitHub depolarını oku', show=False)

    def _repository_worker_finished(self):
        self._repository_worker = None
        self.refresh_repos_button.setEnabled(True)
        if getattr(self, '_repository_refresh_pending', False):
            self._repository_refresh_pending = False
            self._refresh_github_repositories()

    def _source_selected(self):
        self._confirmed_preview = None
        self._registered_source = None
        self.register_source_button.setEnabled(False)
        self.package_registered_button.setEnabled(False)
        repository = self.source_repo.currentData()
        if not repository:
            self.source_identity.clear()
            return
        self._preview_pending = repository
        self._start_next_preview()

    def _start_next_preview(self):
        if self._preview_worker is not None or not self._preview_pending:
            return
        repository = self._preview_pending
        self._preview_pending = None
        self._preview_repository = repository
        self._preview_expired = False
        self._preview_timer.start(55000)
        self.source_identity.setPlainText('GitHub proje bilgileri okunuyor…')
        worker = _rcp_mod().RepositoryPreviewWorker(repository, self)
        self._preview_worker = worker
        worker.preliminary.connect(self._preview_preliminary, Qt.ConnectionType.QueuedConnection)
        worker.completed.connect(self._preview_loaded)
        worker.finished.connect(self._preview_finished)
        stack = getattr(self.host, 'stage_stack', None)
        self._run_release_read(worker, 'GitHub kaynak deposunu incele', show=False)

    def _preview_timed_out(self):
        # Never forcibly kill a QThread inside a native OS call.
        if self._preview_worker is None:
            return
        self._preview_expired = True
        self._confirmed_preview = None
        self.register_source_button.setEnabled(False)
        self.package_registered_button.setEnabled(False)
        if self.source_repo.currentData() == self._preview_repository:
            self.source_identity.setPlainText(
                'GitHub proje bilgileri belirlenen sürede okunamadı. '
                'Bağlantıyı kontrol edip depoyu yeniden seçin. Kayıt yapılmadı.')

    def _preview_preliminary(self, data):
        # A provisional profile cannot authorize application registration.
        if self._preview_expired or self.source_repo.currentData() != self._preview_repository:
            return
        labels = (('Uygulama adı', 'name'), ('Sürüm', 'version'),
                  ('Teknoloji', 'technology'), ('Yayıncı', 'publisher'),
                  ('Simge', 'icon'), ('Güncelleme kimliği', 'app_id'))
        self.source_identity.setPlainText('GitHub incelemesi sürüyor…\n' + '\n'.join(
            f'{label}: {data.get(key) or "İnceleniyor / bulunamadı"}' for label, key in labels))

    def _preview_loaded(self, data, error):
        if self._preview_expired:
            return
        # A stale result must never overwrite the newly selected repository.
        if self.source_repo.currentData() != self._preview_repository:
            return
        if error:
            self._confirmed_preview = None
            self.source_identity.setPlainText('Proje bilgileri alınamadı: ' + error)
            return
        self._confirmed_preview = dict(data)
        self.register_source_button.setEnabled(True)
        labels = (('Uygulama adı', 'name'), ('Sürüm', 'version'),
                  ('Teknoloji', 'technology'), ('Yayıncı', 'publisher'),
                  ('Simge', 'icon'), ('Güncelleme kimliği', 'app_id'),
                  ('Kaynak commit', 'commit_sha'))
        self.source_identity.setPlainText('\n'.join(
            f'{label}: {data.get(key) or "Belirlenemedi"}' for label, key in labels))

    def _preview_finished(self):
        self._preview_timer.stop()
        self._preview_worker = None
        self._start_next_preview()

    def _repositories_loaded(self, repositories, error):
        if error:
            self.repository_status.setText('Depolar alınamadı: ' + error)
            return
        self._available_repositories = list(repositories)
        old_source = self.source_repo.currentData()
        self.source_repo.blockSignals(True)
        self.source_repo.clear()
        self.source_repo.addItem('GitHub deposu seçin…', '')
        for item in repositories:
            from app_badges import make_app_icon
            repository = item['repository']
            label = repository + (' · Özel' if item.get('private') else ' · Herkese açık')
            self.source_repo.addItem(make_app_icon(item['name'], repository), label, repository)
        chosen = self.source_repo.findData(old_source)
        self.source_repo.setCurrentIndex(chosen if chosen >= 0 else 0)
        self.source_repo.blockSignals(False)
        if old_source and chosen < 0:
            self._confirmed_preview = None
            self.register_source_button.setEnabled(False)
            self.package_registered_button.setEnabled(False)
            self.source_identity.clear()
        self._sync_home_application()
        public = [r for r in repositories if not r.get('private')]
        # Never silently substitute a different repository for a saved mapping.
        for combo, available in ((self.default_repo, public), (self.mapping_repo, public)):
            previous = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            if combo is self.mapping_repo:
                combo.addItem('')
            for repo in available:
                combo.addItem(repo['repository'], repo['repository'])
            combo.setEditText(previous)
            combo.blockSignals(False)
        self.repository_status.setText(
            f'{len(repositories)} erişilebilir depo bulundu; {len(public)} herkese açık yayın deposu listelendi. '
            'Özel depolar kaynak seçiminde kullanılabilir, herkese açık yayın hedefi olarak önerilmez.')

    def _register_preview(self):
        """Registration requires explicit confirmation and never starts publishing."""
        repo = self.source_repo.currentData()
        preview = self._confirmed_preview
        if not repo or not preview or preview.get('repository', '').casefold() != repo.casefold():
            QMessageBox.warning(self, 'Kaynak doğrulaması', 'Geçerli bir GitHub kaynak önizlemesi seçin.')
            return
        from release_center_registration import registration_candidate, register_preview
        try:
            candidate = registration_candidate(preview, repo)
            answer = QMessageBox.question(
                self, 'Uygulama kaydı',
                f"{candidate['name']}\nKaynak: {repo}\nCommit: {preview['commit_sha'][:12]}\n\n"
                'Uygulama yerel Projelerim listesine kaydedilsin mi? '
                'Bu işlem kod çalıştırmaz veya GitHub yayını oluşturmaz.',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
            path = registry_path()
            result = register_preview(path, preview, repo)
            self._registered_source = result
            self.package_registered_button.setEnabled(True)
            if result['created'] and hasattr(self.host, 'recovery_panel'):
                self.host.recovery_panel.refresh()
            self.refresh()
            QMessageBox.information(self, 'Uygulama profili',
                                    'Proje kaydedildi.' if result['created']
                                    else 'Bu GitHub deposu zaten kayıtlı. Mevcut profil kullanılacak.')
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Uygulama kaydı', str(exc))

    def _package_registered_source(self):
        """Navigate to the existing packaging preview, not an automatic execution."""
        result = getattr(self, '_registered_source', None)
        repo = self.source_repo.currentData()
        if not result or not repo or repo.casefold() != result['repository'].casefold():
            QMessageBox.warning(self, 'Kaynak seçimi', 'Önce seçili kaynağı uygulama olarak kaydedin.')
            return
        if getattr(self.host, 'thread', None) is not None:
            QMessageBox.warning(self, 'Devam eden işlem', 'Mevcut işlem bitmeden paketlemeye geçilemez.')
            return
        # Align the selected application with the registered source; the packaging
        # form must not silently inherit an unrelated application's profile.
        self.host._load_project_choices()
        catalog = self.host._load_project_choices.__globals__
        CATEGORIES, APPLICATIONS = catalog['CATEGORIES'], catalog['APPLICATIONS']
        for category, apps in CATEGORIES.items():
            if result['app'] in apps.values():
                self.host.category_choice.setCurrentText(category)
                self.host._changed_category(category)
                break
        for title, app_id in APPLICATIONS.items():
            if app_id == result['app']:
                self.host.app_choice.setCurrentText(title)
                break
        if APPLICATIONS.get(self.host.app_choice.currentText()) != result['app']:
            QMessageBox.warning(self, 'Proje seçimi', 'Kaynak uygulama seçimi doğrulanamadı.')
            return
        self.host._project_package_source_pending = repo
        self.host._open_generic_package()

    def _artifact_progress(self, filename, percent):
        if filename == self._artifact_active_path:
            self.inspection.setPlainText(f'Dosya güvenli biçimde okunuyor… %{percent}\n'
                                         'Bu adım henüz test, kurulum veya imza doğrulaması değildir.')

    def _open_existing_release_preparation(self):
        # Separate managed publisher flow; inspect_setup rechecks package receipt,
        # application identity and version before displaying any signing actions.
        path = self.artifact_path.text().strip()
        result = self._artifact_result
        if (not result or not path or not self._artifact_active_path
                or Path(path) != Path(self._artifact_active_path)
                or Path(path).name != result.get('name')
                or not path.lower().endswith('.exe')):
            QMessageBox.warning(self, 'Setup incelemesi gerekli',
                                'Önce mevcut Setup EXE dosyasını inceleyin.')
            return
        if self.host.thread is not None:
            QMessageBox.warning(self, 'Devam eden işlem', 'Önce mevcut işlemi tamamlayın.')
            return
        path = self._artifact_active_path
        context = self.host._release_preparation_context
        if context.get('artifact') != path:
            context = {'artifact': path}
        context['inspected_artifact_sha256'] = result['sha256']
        self.host._release_preparation_context = context
        self.host._open_release_preparation()
        # Preparation can recover a matching saved draft without launching a
        # worker. Reflect that evidence as soon as the modal closes.
        self._update_artifact_publish_continuation()
