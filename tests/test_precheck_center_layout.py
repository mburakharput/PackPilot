from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')


def test_precheck_page_is_installed_in_preparation_stage():
    assert "self._install_precheck_panel()" in SOURCE
    assert "page = self.stage_stack.widget(0)" in SOURCE
    assert "content.insertWidget(0, heading)" in SOURCE


def test_precheck_is_category_aware_and_read_only():
    assert "extension = self.category_choice.currentText() == 'Chrome / Edge Eklentileri'" in SOURCE
    assert "required = ['git'] if self.source_mode == 'github' else []" in SOURCE
    assert "if actions_mode:" in SOURCE
    assert "required.append('gh')" in SOURCE
    assert "GitHub bağlantısı: Kontrol edilmedi." in SOURCE
    assert "Bu kontrol paket oluşturmaz, kurulum veya yayın başlatmaz." in SOURCE


def test_precheck_refreshes_with_selected_application_and_workflow():
    assert "self._refresh_signing_status()\n        self.bridge_sign_button.setEnabled(APPLICATIONS[name] == 'mizansen')\n        self.bridge_sign_button.setToolTip('Doğrulanmış eski güven anahtarı: Mizansen' if APPLICATIONS[name] == 'mizansen' else 'Bu projede eski anahtar geçiş politikası tanımlanmamış; güvenli imza kapalı')\n        self._update_category_workflow()\n        self._refresh_prechecks()" in SOURCE
    assert "self._select_stage(current_index if current_index in visible_indexes else fallback)\n        self._refresh_prechecks()" in SOURCE
    assert "refresh.clicked.connect(self._refresh_prechecks)" in SOURCE
