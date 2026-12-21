from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'main.py').read_text(encoding='utf-8')
PRECHECK = (ROOT / 'src/ui/precheck_panel_actions.py').read_text(encoding='utf-8')


def test_precheck_page_is_installed_in_preparation_stage():
    assert "self._install_precheck_panel()" in SOURCE
    assert "page = self.stage_stack.widget(0)" in PRECHECK
    assert "content.insertWidget(0, heading)" in PRECHECK


def test_precheck_is_category_aware_and_read_only():
    assert "extension = self.category_choice.currentText() == 'Chrome / Edge Eklentileri'" in PRECHECK
    assert "required = ['git'] if self.source_mode == 'github' else []" in PRECHECK
    assert "if actions_mode:" in PRECHECK
    assert "required.append('gh')" in PRECHECK
    assert "GitHub bağlantısı: Kontrol edilmedi." in PRECHECK
    assert "Bu kontrol paket oluşturmaz, kurulum veya yayın başlatmaz." in PRECHECK


def test_precheck_refreshes_with_selected_application_and_workflow():
    assert "self._refresh_signing_status()\n        self.bridge_sign_button.setEnabled(APPLICATIONS[name] == 'mizansen')\n        self.bridge_sign_button.setToolTip('Doğrulanmış eski güven anahtarı: Mizansen' if APPLICATIONS[name] == 'mizansen' else 'Bu projede eski anahtar geçiş politikası tanımlanmamış; güvenli imza kapalı')\n        self._update_category_workflow()\n        self._refresh_prechecks()" in SOURCE
    assert "self._select_stage(current_index if current_index in visible_indexes else fallback)\n        self._refresh_prechecks()" in (ROOT / 'src/ui/main_workflow_actions.py').read_text(encoding='utf-8')
    assert "refresh.clicked.connect(lambda: self._refresh_prechecks(force=True))" in PRECHECK
