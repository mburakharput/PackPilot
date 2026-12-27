"""Operation journal, live log rendering, progress bars, and status indicators for MainWindow."""
from catalog import APPLICATIONS
from packpilot_core.ui.background_workers import GitHubLoginWorker
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFileDialog
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QInputDialog
from PySide6.QtWidgets import QLineEdit
from PySide6.QtWidgets import QMessageBox
from PySide6.QtGui import QTextCharFormat
from PySide6.QtGui import QTextCursor
from PySide6.QtCore import QThread
from PySide6.QtCore import QTimer
ROOT = Path(__file__).resolve().parents[2]
SIGNING_SETTINGS = Path.home() / ".paketleme-merkezi-signing.json"
from signing_manager import SigningError
from PySide6.QtCore import Slot
from stage_status_label import StageStatusLabel
from packpilot_core.ui.background_workers import _ExternalSignCancelled
from packpilot_core.ui.background_workers import _ExternalSignPreflightFailed
from signing_manager import enroll_key
from signing_manager import inspect_key
from signing_manager import key_status
import os
from signing_onboarding import provision_missing_key
import subprocess
import sys
import threading
import weakref

def _main_mod():
    import main as _m
    return _m



class JournalProgressMixin:
    def _refresh_compact_progress_rows(self):
        # These legacy per-operation rows are retained for state compatibility,
        # but the single journal stage panel now renders all visible statuses.
        # Never insert a second colored timeline above the compact journal.
        if not hasattr(self, 'automatic_progress_rows'):
            return
        for _key, (_title, row) in self.automatic_progress_rows.items():
            row.hide()

    def _refresh_progress_header(self):
        if not hasattr(self, 'progress_app_label'):
            return
        # A source-only test has two workflow steps, not the eight phases
        # in the full automatic packaging pipeline.
        if getattr(self, 'operation_kind', None) == 'source_test' and self._workflow_stage_plan:
            total = len(self._workflow_stage_plan)
            stages = getattr(self, '_current_journal_stages', ())
            completed = sum(row.get('status') == 'Tamamlandı' for row in stages)
            self.progress_stage_count.setText(f'Aşama {min(completed + 1, total)} / {total}')
            return
        app_name = self.app_choice.currentText()
        self.progress_app_label.setText(app_name if app_name in APPLICATIONS else 'Uygulama seçilmedi')
        self.progress_app_label.hide()
        self.progress_operation_label.setText(
            getattr(self, 'operation_description', '') or 'İşlem bekliyor')
        active = getattr(self, '_automatic_progress_active', None)
        if active in self.automatic_progress_rows:
            title = self.automatic_progress_rows[active][0]
            self.operation_phase.setText(title)
            self.progress_stage_count.setText(
                f'{list(self.automatic_progress_rows).index(active) + 1}/'
                f'{len(self.automatic_progress_rows)} aşama')
        completed = sum(value.casefold().startswith(('tamamlandı', 'doğrulandı'))
                         for value in self._automatic_progress_states.values())
        if active not in self.automatic_progress_rows:
            self.progress_stage_count.setText(
                f'{completed}/{len(self._automatic_progress_states)} aşama tamamlandı')

    def _toggle_journal_report(self, checked=None):
        """Switch between stages and the stored report inside the fixed journal."""
        if not getattr(self, '_journal_report_ready', False):
            self.journal_report_button.setChecked(False)
            return
        # Use the button's check state as the source of truth when Qt emits its
        # clicked(bool) signal. This makes the transition idempotent if a view
        # is initialized more than once; direct Python calls still toggle.
        self._journal_report_open = (
            not self._journal_report_open if checked is None else bool(checked))
        self._journal_open = True
        if self._journal_report_open and self.log_detail_visible:
            self._set_detail_log_visible(False)
        self.journal_report_button.setChecked(self._journal_report_open)
        self._update_compact_journal()

    def _save_journal_report(self):
        """Save only the already sanitized, user-facing result summary."""
        if not getattr(self, '_journal_report_ready', False):
            return
        target, _ = QFileDialog.getSaveFileName(
            self, 'İşlem raporunu kaydet', 'PackPilot-Islem-Raporu.txt', 'Metin (*.txt)')
        if not target:
            return
        try:
            Path(target).write_text(self.journal_report_view.toPlainText(), encoding='utf-8')
        except OSError as exc:
            QMessageBox.warning(self, 'Rapor kaydedilemedi', str(exc))

    def _toggle_journal_panel(self):
        """Show or hide the complete journal, without discarding its records."""
        self._journal_open = not getattr(self, '_journal_open', False)
        if not self._journal_open and self.log_detail_visible:
            self._set_detail_log_visible(False)
        else:
            self._update_compact_journal()

    def _set_detail_log_visible(self, visible):
        """Expand diagnostics in place. Never create a separate window or duplicate the stages."""
        self.log_detail_visible = bool(visible)
        if visible:
            self._journal_open = True
            # A finished job keeps ownership of its retained diagnostic log.
            # Delayed read-only source-preview callbacks cannot replace it.
            if (getattr(self, 'operation_log_lines', None)
                    and getattr(self, '_support_result_code', None) is not None):
                self._source_inspection_journal_active = False
        self.log_title.setVisible(True)
        self.detail_log_toggle.hide()
        self.log.setVisible(bool(visible) or (self.usage_mode == 'manual' and not bool(getattr(self, '_current_journal_stages', ()))))
        self.log_filter.setVisible(bool(visible))
        from journal_responsive_metrics import detail_view_height, journal_height
        detail_height = detail_view_height(journal_height(
            len(getattr(self, '_current_journal_stages', ())),
            detail=True, window_height=self.height()))
        self.log.setFixedHeight(detail_height if visible else 52)
        compact_stages = not visible and bool(getattr(self, '_current_journal_stages', ()))
        self.journal_stage_panel.setVisible(compact_stages)
        self.journal_stage_scroll.setVisible(compact_stages)
        self.log_copy.setVisible(bool(visible))
        self.log_toggle.setVisible(bool(visible))
        self.log_toggle.setText('Ayrıntıları gizle' if visible else 'Ayrıntılı günlük')
        self.log_clear.setVisible(bool(visible) and self.usage_mode == 'manual')
        self._pending_log_lines.clear()
        if visible:
            self._render_filtered_log()
        elif self.usage_mode == 'manual':
            self.log.setPlainText('\n'.join(self._summary_log_lines))
        else:
            self.log.clear()
        self._update_compact_journal()

    def _sync_journal_height(self):
        journal = self.log.parentWidget()
        stages = getattr(self, '_current_journal_stages', ())
        from journal_responsive_metrics import journal_height
        journal.setFixedHeight(journal_height(
            len(stages), detail=bool(getattr(self, 'log_detail_visible', False)),
            window_height=self.height()))
        if getattr(self, 'log_detail_visible', False):
            from journal_responsive_metrics import detail_view_height
            self.log.setFixedHeight(detail_view_height(journal.height()))

    def _update_compact_journal(self):
        """All menus share one initially closed journal; active work opens it."""
        if not hasattr(self, 'log'):
            return
        opened = bool(getattr(self, '_journal_open', False))
        detail = bool(getattr(self, 'log_detail_visible', False)) and opened
        journal = self.log.parentWidget()
        journal.setVisible(opened)
        self.log_title.setVisible(opened)
        self.journal_reveal.setVisible(True)
        self.journal_reveal.setText('Günlüğü gizle' if opened else 'Günlüğü göster')
        stages = bool(getattr(self, '_current_journal_stages', ()))
        self._sync_journal_height()
        report_open = bool(getattr(self, '_journal_report_open', False) and
                           getattr(self, '_journal_report_ready', False) and opened)
        self.journal_report_view.setVisible(report_open)
        self.journal_report_button.setVisible(opened and self._journal_report_ready)
        self.journal_report_button.setChecked(report_open)
        self.journal_report_button.setText('Aşamalara Dön' if report_open else 'İşlem Raporu')
        self.journal_save_report.setVisible(report_open)
        source_journal = bool(getattr(self, '_source_inspection_journal_active', False)
                              and getattr(self, '_source_inspection_events', ()))
        if source_journal and not detail and not stages and not report_open:
            self.log.setPlainText('\n'.join(self._source_inspection_events))
        self.log.setVisible(opened and not report_open and (detail or not stages))
        self.journal_stage_scroll.setVisible(opened and not report_open and not detail and stages)
        self.journal_stage_panel.setVisible(opened and not report_open and not detail and stages)
        self.log_filter.setVisible(detail)
        self.log_copy.setVisible(detail)
        self.log_clear.setVisible(detail and self.usage_mode == 'manual')
        self.log_toggle.setVisible(opened)
        self.log_toggle.setText('Ayrıntıları gizle' if detail else 'Ayrıntılı günlük')

    def _schedule_journal_auto_hide(self):
        """Collapse transient journal UI 30 seconds after completion; keep evidence."""
        self._journal_cleanup_generation += 1
        generation = self._journal_cleanup_generation
        QTimer.singleShot(self._journal_auto_hide_ms, self,
                          lambda: self._expire_completed_journal(generation))

    def _expire_completed_journal(self, generation):
        if generation != self._journal_cleanup_generation:
            return  # A new job started or another completion superseded this timer.
        if self.thread is not None or getattr(self, '_overall_progress', None) is not None:
            return  # Never clear progress during a live worker.
        if getattr(self, '_required_project_file', None):
            return  # A required-input prompt must remain visible until resolved.
        if getattr(self, '_journal_report_open', False):
            # Do not dismiss a report the user is actively inspecting.
            QTimer.singleShot(self._journal_auto_hide_ms, self,
                              lambda: self._expire_completed_journal(generation))
            return
        self._journal_open = False
        self.log_detail_visible = False
        self._current_journal_stages = ()
        self._summary_log_lines.clear()
        for row in self.journal_stage_rows:
            row.clear()
            row.hide()
        self.log.clear()  # Presentation only: operation_log_lines and report survive.
        self.progress_status.clear()
        self.progress_phase_title.clear()
        self.progress_stage_count.clear()
        self.operation_progress.setValue(0)
        self._update_compact_journal()

    def _render_filtered_log(self, *_args):
        if not getattr(self, 'log_detail_visible', False):
            return
        from journal_diagnostics import visible_log
        view = self.log_filter.currentData() or 'important'
        from journal_log_source import select_journal_lines
        lines = select_journal_lines(
            getattr(self, 'operation_log_lines', ()),
            getattr(self, '_source_inspection_events', ()),
            getattr(self, '_source_inspection_journal_active', False))
        if self.usage_mode == 'automatic':
            lines = [*getattr(self, '_automatic_full_log_history', ()), *lines]
        self._set_colored_log(visible_log(lines, view))
        bar = self.log.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _append_colored_log(self, lines):
        """Color event state in the detailed view without changing raw log evidence."""
        from journal_log_style import line_style
        cursor = self.log.textCursor()
        cursor.movePosition(QTextCursor.End)
        for line in lines:
            if not self.log.document().isEmpty():
                cursor.insertText('\n')
            color, bold = line_style(line)
            formatting = QTextCharFormat()
            if color:
                formatting.setForeground(QColor(color))
            formatting.setFontWeight(700 if bold else 400)
            cursor.insertText(str(line), formatting)
        self.log.setTextCursor(cursor)

    def _set_colored_log(self, text):
        self.log.clear()
        if text:
            self._append_colored_log(str(text).splitlines())

    def _append_summary_log(self, message):
        self._summary_log_lines.append(message)
        if not self.log_detail_visible and self.log.isVisible():
            self.log.appendPlainText(message)
            self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def _refresh_stage_journal(self, result=None):
        from journal_presentation import stage_summary_line
        from operation_result_summary import stage_summary
        from core_workflow_evidence import normalize_exit_code
        if result is not None:
            result = normalize_exit_code(result)
        plan = self._workflow_stage_plan
        from release_progress_ui import release_worker_journal_active, release_worker_stages, release_worker_footer
        release_worker = release_worker_journal_active(self)
        # An exited process is not a verified GitHub draft/publication without
        # its matching backend receipt. Do not paint the final stage green.
        effective_result = (1 if result == 0 and getattr(
            self, '_release_journal_verification_failed', False) else result)
        preparation = getattr(self, '_release_preparation_running', None)
        if (result == 0 and preparation and preparation[2] in
                ('universal-draft', 'universal-publish')):
            from automatic_release_journal import verified_universal_stage
            if not verified_universal_stage(
                    self.operation_log_lines, app=preparation[0],
                    version=preparation[1],
                    draft=preparation[2] == 'universal-draft',
                    target=self._release_preparation_context.get('target'), require_target=True):
                effective_result = 1
        stages = stage_summary(self.operation_log_lines, effective_result, plan,
                               preserve_titles=(getattr(self, 'operation_kind', None) in
                               ('universal_release_review', 'github_source_pr')
                               or getattr(self, '_external_sign_journal_active', False)))
        if release_worker:
            stages = release_worker_stages(self.operation_log_lines, effective_result, plan)
            self._automatic_journal_focus = None
        # The final universal-release marker can arrive before the remote receipt.
        # On verified exit, close every real backend stage (including the last
        # one) with the matching GitHub receipt, never with a mere exit code.
        verified = None
        if result == 0 and (preparation or getattr(self, '_release_verified_completion', None)):
            from release_progress_ui import verified_release_completion
            verified = getattr(self, '_release_verified_completion', None)
            if verified is None and preparation and preparation[2] in ('universal-draft', 'universal-publish'):
                verified = verified_release_completion(
                    self.operation_log_lines, app=preparation[0], version=preparation[1],
                    target=self._release_preparation_context.get('target'),
                    draft=preparation[2] == 'universal-draft', stages=plan)
            if verified is not None:
                stages = verified['stages']
        if release_worker and result == 0 and verified is None:
            effective_result = 1
            stages = release_worker_stages(self.operation_log_lines, effective_result, plan)
        if (self.usage_mode == 'automatic'
                and not release_worker
                and getattr(self, 'operation_kind', None) != 'github_source_pr'
                and getattr(self, '_automatic_live_ledger', None) is not None):
            from automatic_active_stage_journal import compact_snapshot
            focused = compact_snapshot(
                self._automatic_live_ledger,
                getattr(self, '_automatic_live_route', None),
                key_ready=bool(getattr(self, '_automatic_signing_key_ready', False)),
                source_kind=getattr(self, '_automatic_live_source_kind', None))
            stages = [dict(number=index, title=item['title'], status=item['status'],
                           detail=item['detail'])
                      for index, item in enumerate(focused['rows'], 1)]
            self._automatic_journal_focus = focused
        # Compact automatic journal is deliberately scoped to the CURRENT job.
        # Completed previous sections remain available only in the detailed log.
        waiting = getattr(self, '_automatic_release_journal_waiting', None)
        if (waiting and not release_worker and getattr(self, 'operation_kind', None) != 'github_source_pr'
                and getattr(self, '_automatic_release_journal_preparing', False)
                and not (self.usage_mode == 'automatic' and
                         getattr(self, '_automatic_live_ledger', None) is not None)):
            stages = [{'number': 1, 'title': waiting[0], 'status': waiting[1]}]
        self._current_journal_stages = stages
        from expert_stage_layout import refresh_build_context
        refresh_build_context(self)
        self._sync_journal_height()
        if not stages:
            self.journal_stage_scroll.hide()
            return False
        # In automatic mode one compact stage list REPLACES the old text log.
        compact = not self.log_detail_visible
        report_open = bool(getattr(self, '_journal_report_open', False))
        self.journal_stage_panel.setVisible(compact and not report_open)
        self.journal_stage_scroll.setVisible(compact and not report_open)
        self.log.setVisible(not compact and not report_open)
        while len(self.journal_stage_rows) < len(stages):
            line = StageStatusLabel()
            line.setObjectName('journalStageRow')
            line.setWordWrap(True)
            self.journal_stage_panel.layout().addWidget(line)
            self.journal_stage_rows.append(line)
        # Render all stages into a fixed-height scroll viewport. Keep the active
        # step on screen without changing the outer journal's dimensions.
        active = next((i for i, stage in enumerate(stages)
                       if stage['status'] in ('Çalışıyor', 'İşlem bekleniyor', 'Başarısız', 'Durduruldu')), None)
        if waiting is not None and stages and getattr(self, 'operation_kind', None) != 'github_source_pr':
            active = len(stages) - 1
        if active is None:
            active = max((i for i, stage in enumerate(stages)
                          if stage['status'] == 'Tamamlandı'), default=0)
        for index, row in enumerate(self.journal_stage_rows):
            if index >= len(stages):
                row.hide()
                continue
            stage = stages[index]
            state = stage['status']
            title = stage['title']
            tech_label = getattr(self, '_packaging_technology', '')
            if tech_label and stage['number'] == (4 if len(stages) <= 5 else 6):
                title += ' · ' + tech_label
            row.setText(f"{stage['number']:02d}  {title}")
            row.setProperty('stageNumber', stage['number'])
            row.setProperty('stageTitle', title)
            row.setAccessibleName(f"{title} · {state}")
            row.setToolTip(f"{stage['number']}. {title} — {state}" +
                           ((' · ' + stage.get('detail', '')) if stage.get('detail') else ''))
            self._set_journal_stage_percent(row, state, stage['number'])
            row.setProperty('stageStatus', state)
            row.setProperty('idleWarning', bool(getattr(self, '_idle_warning_issued', False) and state == 'Çalışıyor'))
            row.style().unpolish(row)
            row.style().polish(row)
            row.show()
        # Keep the journal viewport exactly the same size in every operation.
        # Additional stages scroll inside it without resizing the outer journal.
        # Fit visible rows within the existing 118px viewport; never enlarge the panel.
        from journal_responsive_metrics import stage_viewport_height
        self.journal_stage_scroll.setFixedHeight(stage_viewport_height(len(stages)))
        if compact:
            # Layout geometry is updated after the event loop finishes drawing.
            # ensureWidgetVisible follows the active row as each stage advances.
            QTimer.singleShot(0, lambda current=active: (
                self.journal_stage_scroll.ensureWidgetVisible(self.journal_stage_rows[current], 0, 4)
                if (self.journal_stage_scroll.isVisible()
                    and current < len(self.journal_stage_rows)) else None))
        from automatic_section_journal import section_for_operation
        section = section_for_operation(
            getattr(self, 'operation_description', ''),
            getattr(self, 'operation_kind', ''),
            getattr(self, '_automatic_stages', None))
        source_pr_job = getattr(self, 'operation_kind', None) == 'github_source_pr'
        op_desc = getattr(self, 'operation_description', '')
        source_pr_prefix = ('GitHub PR · ' if 'github pr' in op_desc.casefold() and 'yerel kaynak' not in op_desc.casefold()
                            else 'Kaynak Gönderimi · ')
        heading = (source_pr_prefix + op_desc
                   if source_pr_job else
                   'İşlem Günlüğü · ' + section if self.usage_mode == 'automatic'
                   else 'İş akışı')
        focus = getattr(self, '_automatic_journal_focus', None)
        if self.usage_mode == 'automatic' and focus:
            section = f"{focus['stage_number']}/8 · {focus['stage_title']}"
        active_work = getattr(self, '_active_work_detail', None)
        if result is None and active_work and any(item['status'] == 'Çalışıyor' for item in stages):
            section = section + ' · ' + active_work
        self.journal_stage_heading.setText(
            f'{heading} · {sum(x["status"] == "Tamamlandı" for x in stages)}/{len(stages)} alt işlem'
            if source_pr_job else
            f'ANA AŞAMA · {section} · {sum(x["status"] == "Tamamlandı" for x in stages)}/{len(stages)} alt işlem'
            if self.usage_mode == 'automatic' else
            f'{heading} · {sum(x["status"] == "Tamamlandı" for x in stages)}/{len(stages)} alt aşama')
        self.journal_stage_heading.setVisible(compact and not report_open)
        completed = sum(stage['status'] == 'Tamamlandı' for stage in stages)
        count = len(stages)
        self._summary_log_lines[:] = []
        for stage in stages:
            number = stage['number']
            title = stage['title']
            self._summary_log_lines.append(stage_summary_line(number, title, stage['status']))
        if not self.log_detail_visible and (self.usage_mode != 'automatic' or source_pr_job):
            self.log.setPlainText('\n'.join(self._summary_log_lines))
        self._set_stage_percentage(completed, count, effective_result if release_worker else result)
        # Release Center source/PR jobs have their own real worker steps. Do not
        # let the unrelated Expert Mode 8th (GitHub release) footer replace them.
        if getattr(self, 'operation_kind', None) == 'github_source_pr':
            from source_pr_stage_feedback import stage_footer
            self.progress_phase_title.setText(stage_footer(
                stages, outcome=result,
                description=getattr(self, 'operation_description', '')))
            self.progress_phase_title.show()
        # Automatic and Expert Mode share the same 26 fixed substep descriptions.
        # Apply this AFTER overall progress rendering, which can otherwise
        # overwrite the footer with a generic five-stage title.
        if release_worker:
            self.progress_phase_title.setText(release_worker_footer(stages, plan, effective_result))
            self.progress_phase_title.show()
        else:
            self._sync_automatic_substep_footer()
        return True

    def _set_journal_stage_percent(self, row, state, number):
        from journal_presentation import stage_percentage_label
        model = getattr(self, '_overall_progress', None)
        measured_stage = (model.stage + 1, model.stage_percent()) if model is not None else getattr(
            self, '_final_stage_percent', (None, None))
        snapshot = getattr(self, '_test_progress_snapshot', None)
        if (model is not None and model.stage == 2 and number == 3
                and isinstance(snapshot, dict) and snapshot.get('total')):
            measured_stage = (3, snapshot['completed'] * 100 // snapshot['total'])
        label = stage_percentage_label(state, number, measured_stage)
        if model is None and state == 'Çalışıyor':
            route = row.property('stageRoute')
            key = row.property('stageKey')
            observed = getattr(self, '_journal_measured_substeps', {}).get((route, key))
            if observed is not None:
                label = f'%{observed}'
        row.setProperty('stagePercent', label)
        row.setAccessibleName(f"{row.property('stageTitle')} · {label} · {state}")
        row.update()

    def _render_overall_progress(self):
        model = getattr(self, '_overall_progress', None)
        if model is None:
            return
        self.operation_progress.setRange(0, 100)
        self.operation_progress.setValue(model.percent())
        for row, stage in zip(self.journal_stage_rows, getattr(self, '_current_journal_stages', ())):
            self._set_journal_stage_percent(row, stage['status'], stage['number'])
        self.operation_progress.setVisible(True)
        self.progress_phase_title.show()
        self.progress_status.show()
        titles = ('Kaynak hazırlanıyor', 'Proje inceleniyor', 'Hazırlık ve testler', 'Derleme ve testler', 'Son kontroller')
        stages = getattr(self, '_current_journal_stages', [])
        active = next((stage for stage in stages if stage['status'] == 'Çalışıyor'), None)
        self.progress_phase_title.setText(active['title'] if active else titles[model.stage])
        self.progress_status.setText(f'%{model.percent()}')
        self.progress_status.setProperty('statusBadge', False)
        complete = sum(stage['status'] == 'Tamamlandı' for stage in getattr(self, '_current_journal_stages', []))
        total_stages = max(len(stages), 5)
        self.progress_stage_count.setText(f'Aşama {min(model.stage + 1, total_stages)} / {total_stages}')
        snapshot = getattr(self, '_test_progress_snapshot', None)
        if model.stage == 2 and isinstance(snapshot, dict) and snapshot.get('total'):
            done, total = snapshot['completed'], snapshot['total']
            if snapshot.get('unit') == 'tests':
                self.progress_estimate_hint.setText(
                    f'Testler: {snapshot["completed"]}/{snapshot["total"]} · '
                    f'%{snapshot["completed"] * 100 // snapshot["total"]}'
                    + (f' · Dosya {snapshot["files_completed"]}/{snapshot["files_total"]}'
                       if snapshot.get('files_total') is not None else ''))
            else:
                self.progress_estimate_hint.setText(
                    f'Test dosyaları: {snapshot["completed"]}/{snapshot["total"]} · '
                    f'%{snapshot["completed"] * 100 // snapshot["total"]}')
            self.progress_estimate_hint.setToolTip(
                str(snapshot.get('last_test') or snapshot.get('current_file') or '')[:500])
        else:
            self.progress_estimate_hint.setText(
                f'İşlem devam ediyor · ' + (getattr(self, '_build_milestone_label', '') or 'Doğrulanmış derleme adımı bekleniyor')
                if model.stage == 3 else
                f'Tamamlanan aşama: {complete}/5 · İşlem devam ediyor')
        # Show what is actually running; the overall percent remains separately
        # measured and is never inferred from elapsed time or this text.
        active_work = getattr(self, '_active_work_detail', None)
        if active_work and any(stage['status'] == 'Çalışıyor' for stage in stages):
            detail = self.progress_estimate_hint.text()
            self.progress_estimate_hint.setText(active_work + (' · ' + detail if detail else ''))
            self.progress_estimate_hint.setToolTip(active_work)
        self.progress_estimate_hint.setVisible(True)
        self.progress_status.setToolTip('')
        self._sync_automatic_substep_footer()

    def _append_detailed_log(self, message):
        if not self.log_detail_visible:
            return
        self._pending_log_lines.append(str(message))
        if not self._log_flush_scheduled:
            self._log_flush_scheduled = True
            QTimer.singleShot(60, self._flush_detailed_log)

    def _flush_detailed_log(self):
        self._log_flush_scheduled = False
        if not self.log_detail_visible or not self._pending_log_lines:
            self._pending_log_lines.clear()
            return
        from journal_diagnostics import journal_visible
        view = self.log_filter.currentData() or 'important'
        batch = [line for line in self._pending_log_lines if journal_visible(line, view)]
        self._pending_log_lines.clear()
        if batch:
            # Replace the initial no-events notice when first real event arrives.
            if self.log.toPlainText() in ('Henüz hata kaydı yok.',
                                          'Henüz görüntülenecek önemli olay yok.'):
                self.log.clear()
            self._append_colored_log(batch)
            self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def _start_catalog_discovery(self):
        """Refresh the shared catalog off the GUI thread, at most once per run."""
        if self._catalog_loading or self._inspection_shutting_down.is_set():
            return
        self._catalog_loading = True
        signal_ref = weakref.ref(self._profile_inspection_signals)
        stop = self._inspection_shutting_down

        def query():
            try:
                from github_project_catalog import available_repositories
                # Independent of the Qt close protocol; a slow gh command must
                # never hold the window open. Keep a finite request deadline.
                rows, error = available_repositories(timeout=12, inspect_extensions=True), ''
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                rows, error = [], str(exc)
            except Exception:
                rows, error = [], 'GitHub depo keşfi başarısız oldu.'
            if stop.is_set():
                return
            signals = signal_ref()
            if signals is not None:
                try:
                    signals.catalog_completed.emit(rows, error)
                except RuntimeError:
                    pass  # QObject was destroyed during shutdown.

        threading.Thread(target=query, name='packpilot-catalog-discovery',
                         daemon=True).start()

    @Slot(object, str)
    def _catalog_discovery_finished(self, rows, error):
        """Apply trusted catalog discovery only on Qt's GUI thread."""
        self._catalog_loading = False
        from catalog_refresh_policy import should_apply_discovery, changed_project_catalog
        if not should_apply_discovery(error=error,
                                      shutting_down=self._inspection_shutting_down.is_set()):
            if error and hasattr(self, 'recovery_panel'):
                self.recovery_panel.project_count.setToolTip(
                    'GitHub eşitlemesi yapılamadı. Kayıtlı uygulamalar korundu. '
                    'Uygulamalarım üzerinden yeniden deneyebilirsiniz.')
            return
        if not isinstance(rows, list):
            return
        from github_application_registry import sync_discovered
        from project_registry import load
        try:
            previous = load(_main_mod().registry_path())
            sync_discovered(_main_mod().registry_path(), rows)
            current = load(_main_mod().registry_path())
            if changed_project_catalog(previous, current):
                self.recovery_panel.refresh()
                # Canonical app model is shared by automatic and expert modes.
                self.recovery_panel._sync_host_projects()
                self.release_center_panel._navigation_cache_ready = False
                self._refresh_automatic_home()
        except (ValueError, OSError) as exc:
            if hasattr(self, 'recovery_panel'):
                self.recovery_panel.project_count.setToolTip(
                    'GitHub uygulama eşitlemesi tamamlanamadı: ' + str(exc))

    def _copy_log(self):
        self._flush_detailed_log()
        # Always copy the complete raw operation log, even while the compact view
        # only displays two status rows and the technical text widget is hidden.
        from journal_log_source import select_journal_lines
        complete_log = select_journal_lines(
            getattr(self, 'operation_log_lines', ()),
            getattr(self, '_source_inspection_events', ()),
            getattr(self, '_source_inspection_journal_active', False))
        if self.usage_mode == 'automatic':
            complete_log = [*getattr(self, '_automatic_full_log_history', ()), *complete_log]
        contents = '\n'.join(str(line) for line in complete_log) if complete_log else self.log.toPlainText()
        if not contents:
            self.statusBar().showMessage('Kopyalanacak günlük kaydı yok.', 4000)
            return
        QApplication.clipboard().setText(contents)
        self.statusBar().showMessage('İşlem günlüğü panoya kopyalandı.', 4000)

    def _clear_log(self):
        # Log view only: never delete build artifacts or evidence files.
        self._summary_log_lines.clear()
        self._pending_log_lines.clear()
        self.log.clear()
        self.statusBar().showMessage('Ekrandaki günlük temizlendi.', 4000)

    def _toggle_log_height(self):
        """Toggle the embedded technical log without opening a dialog (Ctrl+L)."""
        from journal_actions import toggle_detail_log
        toggle_detail_log(self)

    def _refresh_signing_status(self):
        name = self.app_choice.currentText()
        if not name or name not in APPLICATIONS:
            self.signing_status.setText('İmza işlemleri için uygulama seçin')
            self.signing_fingerprint.clear()
            for button in (self.sign_copy_button, self.sign_verify_button, self.sign_export_button):
                button.setEnabled(False)
            return
        try:
            record = key_status(SIGNING_SETTINGS, APPLICATIONS[name])
            if record:
                self.signing_status.setText('Kayıtlı anahtar · ' + APPLICATIONS[name])
                self.signing_fingerprint.setText(record['fingerprint'])
                self.sign_register_button.setText('Anahtarı değiştir…')
                for button in (self.sign_copy_button, self.sign_verify_button, self.sign_export_button):
                    button.setEnabled(True)
            else:
                self.signing_status.setText('Bu uygulama için imza anahtarı tanıtılmadı')
                self.signing_fingerprint.clear()
                self.sign_register_button.setText('İmza Anahtarını Tanıt…')
                for button in (self.sign_copy_button, self.sign_verify_button, self.sign_export_button):
                    button.setEnabled(False)
        except SigningError as exc:
            self.signing_status.setText(str(exc))
            self.signing_fingerprint.clear()
            for button in (self.sign_copy_button, self.sign_verify_button, self.sign_export_button):
                button.setEnabled(False)

    def _external_sign_package_dialogs(self):
        """Modal checks update the journal as each user action is completed."""
        from external_local_signing import (inspect_external_artifact,
                                            external_signing_identity, suggest_external_identity, ExternalArtifactError)
        from signing_dialog_default_folder import preferred_signing_folder
        chosen, _ = QFileDialog.getOpenFileName(
            self, 'Dışarıdan imzalanacak Windows paketini seç', preferred_signing_folder(self),
            'Windows paketleri (*.exe *.zip)')
        if not chosen:
            raise _ExternalSignCancelled()
        try:
            artifact, digest = inspect_external_artifact(chosen)
        except (ExternalArtifactError, OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Paket seçilemedi', str(exc))
            raise _ExternalSignPreflightFailed()
        self._external_sign_preflight_step(2, 'Uygulama kimliği bekleniyor')
        name, accepted = QInputDialog.getText(
            self, 'Paket kimliği', 'Bu dosyayı hangi uygulama kimliğiyle imzalayalım?\n'
            'Küçük harf, rakam, - veya _ kullanın. Bu işlem uygulamayı yayıma kaydetmez:',
            QLineEdit.EchoMode.Normal, suggest_external_identity(artifact))
        if not accepted:
            raise _ExternalSignCancelled()
        try:
            app = external_signing_identity(name)
            record = key_status(SIGNING_SETTINGS, app)
        except (ExternalArtifactError, SigningError, OSError) as exc:
            QMessageBox.warning(self, 'İmza kimliği geçersiz', str(exc))
            raise _ExternalSignPreflightFailed()
        self._external_sign_preflight_step(3, 'Ed25519 anahtarı kontrol ediliyor')
        if record is None:
            action, accepted = QInputDialog.getItem(
                self, 'İmza anahtarı',
                'Bu dış uygulama için kayıtlı Ed25519 anahtarı yok. Seçenek:',
                ['Yeni uygulama anahtarı oluştur', 'Var olan Ed25519 anahtarını içe aktar'], 0, False)
            if not accepted:
                raise _ExternalSignCancelled()
            if action.startswith('Var olan'):
                key_file, _ = QFileDialog.getOpenFileName(
                    self, 'Ed25519 özel anahtarını seç', str(Path.home()),
                    'Anahtar (*.pem *.key);;Tüm dosyalar (*)')
                if not key_file:
                    raise _ExternalSignCancelled()
                try:
                    info = inspect_key(key_file)
                except (SigningError, OSError) as exc:
                    QMessageBox.warning(self, 'Anahtar okunamadı', str(exc))
                    raise _ExternalSignPreflightFailed()
                question = ('Bu anahtarı yalnızca ' + app + ' için kullanmak üzere tanıtıyorsunuz.\n'
                            'Parmak izi: ' + info['fingerprint'] + '\n'
                            'Bağımsız olarak doğruladıysanız onaylayın.\n'
                            'Özel anahtar dosyası bu konumda kalacak. Devam edilsin mi?')
                if QMessageBox.question(self, 'Anahtar içe aktarma onayı', question,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    raise _ExternalSignCancelled()
                try:
                    record = enroll_key(SIGNING_SETTINGS, app, key_file, info['fingerprint'])
                except (SigningError, OSError) as exc:
                    QMessageBox.warning(self, 'Anahtar kaydedilemedi', str(exc))
                    raise _ExternalSignPreflightFailed()
            else:
                if QMessageBox.question(
                    self, 'Yeni anahtar oluşturma onayı',
                    'Yalnızca bu uygulama için yeni Ed25519 anahtarı oluşturulacak.\n'
                    'Windows Authenticode imzası değildir. Anahtarı yedeklemelisiniz.\n'
                    'Mevcut güncelleyiciler bu anahtara otomatik güvenmeyecek. Devam edilsin mi?',
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    raise _ExternalSignCancelled()
                try:
                    record, _ = provision_missing_key(SIGNING_SETTINGS, app)
                except (SigningError, OSError) as exc:
                    QMessageBox.warning(self, 'Anahtar oluşturulamadı', str(exc))
                    raise _ExternalSignPreflightFailed()
        elif QMessageBox.question(
            self, 'Kayıtlı anahtar kullanılacak',
            app + ' kimliğine ait kayıtlı Ed25519 anahtarı kullanılacak.\n'
            'Parmak izi: ' + str(record['fingerprint']) + '\nDevam edilsin mi?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            raise _ExternalSignCancelled()
        # These checks are repeated by the worker; modal-time evidence cannot
        # replace the worker's authoritative signature verification.
        try:
            current_artifact, current_digest = inspect_external_artifact(artifact)
            current_key = key_status(SIGNING_SETTINGS, app)
            if (current_artifact != artifact or current_digest != digest
                    or current_key is None or
                    current_key['fingerprint'] != record['fingerprint']):
                raise ExternalArtifactError('Dosya veya imza anahtarı ön kontrolden sonra değişti')
        except (ExternalArtifactError, SigningError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'İmzalama ön kontrolü başarısız', str(exc))
            raise _ExternalSignPreflightFailed()
        self._external_sign_preflight_step(4, 'Paket SHA-256 özeti kontrol edildi; imzalama onayı hazırlanıyor')
        self._external_sign_preflight_step(5, 'Kullanıcı imzalama onayı bekleniyor')
        if QMessageBox.question(
            self, 'Dış paket: yerel imzalama',
            f'Dosya: {artifact.name}\nSHA-256: {digest}\n\n'
            'Bu dosyanın PackPilot testleri, derleme kaydı, kaynağı ve yayın izni doğrulanmadı.\n'
            'Yalnızca yerel ayrık Ed25519 imzası (.sig) oluşturulacak.\n'
            'GitHub yayını veya Windows Authenticode imzası YAPILMAYACAK. Onaylıyor musunuz?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            raise _ExternalSignCancelled()
        self.progress_phase_title.setText('Yerel Ed25519 imzası oluşturuluyor')
        self._expert_external_signed = None
        self._expert_local_sign_pending = {
            'external': True, 'artifact': str(artifact), 'sha256': digest,
            'app': app, 'config': str(SIGNING_SETTINGS)}
        from external_signing_journal import EXTERNAL_SIGN_STAGES
        self._launch([sys.executable, str(ROOT / 'src' / 'signing' / 'signing_cli.py'), '--config', str(SIGNING_SETTINGS),
                      '--app', app, '--artifact', str(artifact), '--expected-sha256', digest,
                      '--external-journal', '--external-preflight-ui'],
                     'Dış paketin yalnızca yerel Ed25519 imzalanması',
                     workflow_stages=EXTERNAL_SIGN_STAGES, release_app=app)

    def _runner_status(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_status.py'), '--app', app],
                     'GitHub self-hosted runner durumu (salt okunur)',
                     workflow_stages=['GitHub runner durumunu sorgula'])

    def _inspect_review_evidence_status(self):
        job = self._select_release_job()
        if not job:
            return
        from common_job_workspace import validate
        try:
            path, owner = validate(job, app=self.current_app())
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Kanıt durumu', str(exc))
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'release' / 'release_job_cli.py'), 'evidence-status',
                      '--job', str(path), '--app', owner['app']],
                     'Yayın adayının bağlı kanıtlarını ve eksik aşamalarını kontrol et (yayın YOK)',
                     workflow_stages=['Yayın adayı kanıtlarını denetle'])

    def _open_release_status_page(self):
        self._release_status_page_widget.refresh()
        self._select_stage(self.stage_stack.indexOf(self._release_status_page))

    def _github_login(self):
        # The last explicit check is already verified; never invoke a CLI/network
        # command from the GUI thread merely because a login button was clicked.
        current = getattr(self, '_last_github_connection', None) or {'connected': False}
        if current['connected']:
            self._set_github_connection_ui(current)
            self.log.appendPlainText('GitHub hesabı zaten bağlı. Yeniden giriş gerekmiyor.')
            return
        if getattr(self, 'login_thread', None) is not None:
            return
        # OAuth client ID is public; create/enable device flow on an OAuth App.
        client_id = os.environ.get('PAKETLEME_GITHUB_CLIENT_ID', '').strip()
        if not client_id:
            client_id, ok = QInputDialog.getText(
                self, 'GitHub OAuth ayarı',
                'GitHub OAuth App Client ID (Device Flow açık olmalı):')
            if not ok or not client_id.strip():
                return
            client_id = client_id.strip()
        self.github_login_button.setEnabled(False)
        self.github_status.setText('Giriş başlatılıyor')
        self.login_thread = QThread(self)
        self.login_worker = GitHubLoginWorker(client_id)
        self.login_worker.moveToThread(self.login_thread)
        self.login_thread.started.connect(self.login_worker.run)
        self.login_worker.code_ready.connect(self._github_code_ready)
        self.login_worker.finished.connect(self._github_login_finished)
        self.login_worker.finished.connect(self.login_thread.quit)
        self.login_thread.finished.connect(self.login_worker.deleteLater)
        self.login_thread.finished.connect(self.login_thread.deleteLater)
        self.login_thread.finished.connect(self._github_login_cleanup)
        self.login_thread.start()

    @Slot(bool, str)
    def _github_login_finished(self, success, message):
        self.log.appendPlainText(message)
        if success:
            self._github_check()
        else:
            self._set_github_connection_ui({'connected': False, 'account': None})
            QMessageBox.warning(self, 'GitHub bağlantısı', message)
        if not success:
            self.github_login_button.setEnabled(True)

    @Slot()
    def _github_login_cleanup(self):
        self.login_thread = None
        self.login_worker = None

    def _sidebar_update_status_changed(self, message):
        """Mirror the signed updater's state without navigating away from the page."""
        summary = str(message).split('\n', 1)[0]
        panel = getattr(self, 'app_update_panel', None)
        normalized = summary.casefold()
        up_to_date = ('daha yeni kararlı sürüm bulunamadı' in normalized or
                      'güncel sürüm' in normalized)
        available = panel is not None and panel.candidate is not None
        staged = panel is not None and panel.staged_directory is not None
        busy = panel is not None and panel.worker is not None
        if busy:
            label = ('Güncelleme indiriliyor…' if panel.operation == 'download'
                     else 'Sürüm denetleniyor…')
        elif staged:
            label = ('Güncelleme indirildi ve doğrulandı' if getattr(sys, 'frozen', False)
                     else 'Güncelleme indirildi (kaynak modunda kurulum yok)')
        elif available:
            version = panel.candidate['manifest']['version']
            label = 'Yeni sürüm: ' + str(version)
        elif up_to_date:
            label = 'PackPilot güncel'
        elif 'güven politikası' in normalized or 'güvenilir yayın deposu' in normalized:
            label = 'Güncelleme kontrolü kullanılamıyor'
        elif 'durduruldu' in normalized or 'başlamadı' in normalized:
            label = 'Güncelleme hatası — ayrıntı için üzerine gelin'
        else:
            label = summary if len(summary) <= 55 else summary[:52] + '…'
        self.sidebar_update_status.setText(label)
        self.sidebar_update_status.setToolTip(summary)
        self.sidebar_update_status.setProperty('updateAvailable', bool(available))
        self.sidebar_update_status.style().unpolish(self.sidebar_update_status)
        self.sidebar_update_status.style().polish(self.sidebar_update_status)
        button = self.sidebar_update_button
        button.setToolTip(summary + '\nYeniden kontrol etmek için tıklayın')
        state = ('current' if up_to_date else 'available' if available else
                 'busy' if busy else 'idle')
        button.setProperty('updateState', state)
        if up_to_date:
            button.setText('✓')
            button.setIcon(QIcon())
        elif available:
            button.setText('')
            from navigation_icons import navigation_icon
            button.setIcon(navigation_icon('refresh-modern', dark=self.theme.currentIndex() == 0))
        else:
            button.setText('')
            from navigation_icons import navigation_icon
            button.setIcon(navigation_icon('refresh-modern', dark=self.theme.currentIndex() == 0))
        button.style().unpolish(button)
        button.style().polish(button)
        button.setEnabled(not busy and (panel is None or panel.pending_install is None))
        action = self.sidebar_update_action
        if staged and getattr(sys, 'frozen', False):
            action.setText('Güncellemeyi kur…')
            action.setToolTip('İmza ve SHA-256 yeniden doğrulanır; kurulum için onay istenir')
        elif available and not staged:
            action.setText('Güncellemeyi indir')
            action.setToolTip('Güncellemeyi geçici klasöre indir ve doğrula')
        else:
            action.setText('Güncellemeyi indir')
        action.setVisible(bool(available) and (not staged or getattr(sys, 'frozen', False)))
        action.setEnabled(not busy and (panel is None or panel.pending_install is None))
