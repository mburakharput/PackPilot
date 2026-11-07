# UI bağlantı envanteri

Statik kaynak envanteri. Test referansı çalışırlık kanıtı değildir; canlı Qt testi yalnız bağlantı ve gezinmeyi sınar.

## app_badges.py

| Satır | UI / sinyal veya menü öğesi | Bağlantı | Backend dosyaları | Test referansları |
|---|---|---|---|---|

### Diyaloglar ve işlem yöntemleri

| Yöntem | Satır | Diyalog / gerçek işlem çağrıları |
|---|---|---|
## build_recipes.py

| Satır | UI / sinyal veya menü öğesi | Bağlantı | Backend dosyaları | Test referansları |
|---|---|---|---|---|
| 8 | manifest.json | 'popup.html' | Doğrudan Python / aşağıdaki yöntem | test_eokul.py, test_extension_zip_review.py, test_github_sync.py, test_local_delivery.py, test_local_source_menu.py |
| 10 | packaging/build_windows.py | 'release-config.json' | packaging/build_windows.py | test_automatic_signing.py, test_auto_release_readiness.py, test_build_recipes.py, test_fresh_workflow.py, test_local_delivery.py |
| 15 | packaging/build_windows.py | 'release-config.json' | packaging/build_windows.py | test_automatic_signing.py, test_auto_release_readiness.py, test_build_recipes.py, test_fresh_workflow.py, test_local_delivery.py |
| 16 | packaging/build_windows.py | 'release-config.json' | packaging/build_windows.py | test_automatic_signing.py, test_auto_release_readiness.py, test_build_recipes.py, test_fresh_workflow.py, test_local_delivery.py |
| 17 | packaging/build_windows.py | 'release-config.json' | packaging/build_windows.py | test_automatic_signing.py, test_auto_release_readiness.py, test_build_recipes.py, test_fresh_workflow.py, test_local_delivery.py |

### Diyaloglar ve işlem yöntemleri

| Yöntem | Satır | Diyalog / gerçek işlem çağrıları |
|---|---|---|
## instance_lock.py

| Satır | UI / sinyal veya menü öğesi | Bağlantı | Backend dosyaları | Test referansları |
|---|---|---|---|---|

### Diyaloglar ve işlem yöntemleri

| Yöntem | Satır | Diyalog / gerçek işlem çağrıları |
|---|---|---|
## main.py

| Satır | UI / sinyal veya menü öğesi | Bağlantı | Backend dosyaları | Test referansları |
|---|---|---|---|---|
| 165 | 'Otomatik' | self.automatic_mode_button | Buton oluşturma | Bağlantı aşağıda |
| 166 | 'Manuel' | self.manual_mode_button | Buton oluşturma | Bağlantı aşağıda |
| 182 | 'Kontrol et' | self.github_status_button | Buton oluşturma | Bağlantı aşağıda |
| 187 | '⚙ Ayarlar' | self.settings_button | Buton oluşturma | Bağlantı aşağıda |
| 190 | '☷ İşlem Kuyruğu' | self.operation_queue_button | Buton oluşturma | Bağlantı aşağıda |
| 194 | 'Windows Test Merkezi' | self.windows_test_button | Buton oluşturma | Bağlantı aşağıda |
| 199 | (ikon / dinamik metin) | self.theme_toggle | Buton oluşturma | Bağlantı aşağıda |
| 256 | 'Güvenli işlemi durdur' | self.cancel_button | Buton oluşturma | Bağlantı aşağıda |
| 278 | 'Çıktı klasörünü aç' | self.result_folder_button | Buton oluşturma | Bağlantı aşağıda |
| 281 | 'Otomatik Mod ana ekranına dön' | self.result_home_button | Buton oluşturma | Bağlantı aşağıda |
| 288 | 'Projeler ve yerel işler' | self.recovery_button | Buton oluşturma | Bağlantı aşağıda |
| 293 | 'GitHub ile Bağlan' | self.github_login_button | Buton oluşturma | Bağlantı aşağıda |
| 297 | 'Bağlantıyı Kontrol Et' | self.github_check_button | Buton oluşturma | Bağlantı aşağıda |
| 316 | '＋ Yayıncı profilini göster' | self.source_advanced_toggle | Buton oluşturma | Bağlantı aşağıda |
| 337 | 'Yayıncıyı Kaydet' | self.publisher_save_button | Buton oluşturma | Bağlantı aşağıda |
| 341 | 'Geliştirici Profili: Tüm Depolarımda Kullan' | self.publisher_owner_button | Buton oluşturma | Bağlantı aşağıda |
| 349 | 'GitHub son yayınına göre sürüm öner' | self.suggest_version_button | Buton oluşturma | Bağlantı aşağıda |
| 363 | '＋ Gelişmiş ayarları göster' | self.build_advanced_toggle | Buton oluşturma | Bağlantı aşağıda |
| 395 | 'Konumu Değiştir' | self.output_choose_button | Buton oluşturma | Bağlantı aşağıda |
| 399 | 'Çıktı Klasörünü Aç' | self.output_open_button | Buton oluşturma | Bağlantı aşağıda |
| 409 | 'Kontrolü başlat' | self.go | Buton oluşturma | Bağlantı aşağıda |
| 412 | 'GitHub’dan Kaynakları Al / Güncelle' | self.sync_button | Buton oluşturma | Bağlantı aşağıda |
| 423 | 'Kaynakları Al ve Kontrol Et' | self.source_check_button | Buton oluşturma | Bağlantı aşağıda |
| 426 | 'TEST Paketini Oluştur' | self.automate | Buton oluşturma | Bağlantı aşağıda |
| 429 | 'Gerekli Araçları Kontrol Et' | self.tools_button | Buton oluşturma | Bağlantı aşağıda |
| 432 | 'GitHub Runner Durumu' | self.runner_button | Buton oluşturma | Bağlantı aşağıda |
| 435 | 'Runner Kurulum Ön Kontrolü' | self.runner_ready_button | Buton oluşturma | Bağlantı aşağıda |
| 438 | 'Runner Güvenli Kurulum Rehberi' | self.runner_plan_button | Buton oluşturma | Bağlantı aşağıda |
| 441 | 'Runner ZIP Doğrula…' | self.runner_bundle_button | Buton oluşturma | Bağlantı aşağıda |
| 444 | 'Runner Geçici Kurulum Kontrolü…' | self.runner_stage_button | Buton oluşturma | Bağlantı aşağıda |
| 447 | 'Runner Dosyalarını Kur…' | self.runner_install_button | Buton oluşturma | Bağlantı aşağıda |
| 450 | 'Runner Kayıt Hazırlığını Kontrol Et…' | self.runner_registration_button | Buton oluşturma | Bağlantı aşağıda |
| 453 | 'GitHub İş Akışı Güvenlik Kontrolü' | self.workflow_ready_button | Buton oluşturma | Bağlantı aşağıda |
| 456 | 'Workflow Dosyası Politika Kontrolü…' | self.workflow_policy_button | Buton oluşturma | Bağlantı aşağıda |
| 459 | 'GitHub Commit + Runner Kontrolü…' | self.live_preflight_button | Buton oluşturma | Bağlantı aşağıda |
| 462 | 'GitHub Derleme Planını Hazırla' | self.job_plan_button | Buton oluşturma | Bağlantı aşağıda |
| 465 | 'GitHub Derleme Durumunu İzle' | self.monitor_button | Buton oluşturma | Bağlantı aşağıda |
| 468 | 'Artifact ZIP Güvenlik Kontrolü…' | self.artifact_check_button | Buton oluşturma | Bağlantı aşağıda |
| 471 | 'GitHub Son Başarılı Paketi Bul' | self.artifact_select_button | Buton oluşturma | Bağlantı aşağıda |
| 474 | 'Son Paketi Bul ve Geçici Doğrula' | self.artifact_auto_button | Buton oluşturma | Bağlantı aşağıda |
| 477 | 'Actions Adayını İçe Aktar…' | self.artifact_import_button | Buton oluşturma | Bağlantı aşağıda |
| 480 | 'İndirilmiş ZIP Dosyasını İçe Aktar…' | self.artifact_local_zip_button | Buton oluşturma | Bağlantı aşağıda |
| 483 | 'Doğrulanmış Paketi İncele…' | self.actions_setup_review_button | Buton oluşturma | Bağlantı aşağıda |
| 486 | 'Kanıtları Yayın Adayına Bağla…' | self.review_link_button | Buton oluşturma | Bağlantı aşağıda |
| 490 | 'Yayın Adayı Kanıt Durumunu Kontrol Et…' | self.evidence_status_button | Buton oluşturma | Bağlantı aşağıda |
| 494 | 'Eksik Kanıtlar ve Sonraki Adım…' | self.evidence_next_button | Buton oluşturma | Bağlantı aşağıda |
| 498 | 'Önerilen Güvenli İşlemi Başlat…' | self.evidence_go_button | Buton oluşturma | Bağlantı aşağıda |
| 502 | 'GitHub Artifact Geçici İndir ve Doğrula…' | self.artifact_download_button | Buton oluşturma | Bağlantı aşağıda |
| 505 | 'GitHub Derleme Kanıtını İncele…' | self.evidence_review_button | Buton oluşturma | Bağlantı aşağıda |
| 508 | 'GitHub Paketi ve İş Kanıtını Birlikte Doğrula' | self.candidate_review_button | Buton oluşturma | Bağlantı aşağıda |
| 511 | 'GitHub Kanıtını Yerel Paketle Eşleştir…' | self.candidate_bridge_button | Buton oluşturma | Bağlantı aşağıda |
| 521 | 'Seçilen Aracı Kur' | self.install_button | Buton oluşturma | Bağlantı aşağıda |
| 533 | 'Parmak izini kopyala' | self.sign_copy_button | Buton oluşturma | Bağlantı aşağıda |
| 535 | 'Kayıtlı anahtarı doğrula' | self.sign_verify_button | Buton oluşturma | Bağlantı aşağıda |
| 537 | 'Açık anahtarı dışa aktar' | self.sign_export_button | Buton oluşturma | Bağlantı aşağıda |
| 543 | 'Anahtarı tanıt / değiştir…' | register | Buton oluşturma | Bağlantı aşağıda |
| 547 | 'Yeni Benzersiz Anahtar Oluştur…' | generate | Buton oluşturma | Bağlantı aşağıda |
| 549 | 'Seçilen Paketi İmzala…' | self.sign_button | Buton oluşturma | Bağlantı aşağıda |
| 551 | 'Doğrulanmış Adayı İmzala…' | self.candidate_sign_button | Buton oluşturma | Bağlantı aşağıda |
| 596 | 'GitHub' | self.github_source_button | Buton oluşturma | Bağlantı aşağıda |
| 598 | 'Bilgisayarımda' | self.local_source_button | Buton oluşturma | Bağlantı aşağıda |
| 617 | 'Ana dosyayı seç…' | self.local_source_browse | Buton oluşturma | Bağlantı aşağıda |
| 635 | 'Yerelde ilerle' | self.local_mode_button | Buton oluşturma | Bağlantı aşağıda |
| 639 | 'Actions ile ilerle' | self.actions_mode_button | Buton oluşturma | Bağlantı aşağıda |
| 688 | 'PR ve testleri kontrol et' | self.pr_review_button | Buton oluşturma | Bağlantı aşağıda |
| 691 | 'PR’ı onayla ve birleştir' | self.pr_merge_button | Buton oluşturma | Bağlantı aşağıda |
| 705 | 'Onaylı PR → main’den testli Setup hazırla' | self.pr_merge_candidate_button | Buton oluşturma | Bağlantı aşağıda |
| 713 | 'Yerel değişiklikleri GitHub için ön incele' | self.local_pr_review_button | Buton oluşturma | Bağlantı aşağıda |
| 716 | 'Yerel değişiklikler için GitHub taslak PR oluştur…' | self.local_pr_upload_button | Buton oluşturma | Bağlantı aşağıda |
| 727 | 'Yerelden derle ve GitHub taslağına yükle…' | self.local_delivery_button | Buton oluşturma | Bağlantı aşağıda |
| 730 | 'Seçili yerel adayın yüklemesini tekrar dene…' | self.local_delivery_retry | Buton oluşturma | Bağlantı aşağıda |
| 733 | 'Yüklenen adayın geçici kaynak kopyasını temizle…' | self.local_cleanup_button | Buton oluşturma | Bağlantı aşağıda |
| 741 | 'Yerel paket ve iş kanıtlarını incele' | self.local_package_review | Buton oluşturma | Bağlantı aşağıda |
| 743 | 'Son Yerel Eklenti ZIP’ini Doğrula' | self.local_extension_verify | Buton oluşturma | Bağlantı aşağıda |
| 756 | 'Tek tık: Test → Setup → Ed25519 → GitHub taslağı' | self.full_draft_button | Buton oluşturma | Bağlantı aşağıda |
| 759 | 'Tek tık: GitHub’dan al → Test et → Setup hazırla' | self.candidate_pipeline_button | Buton oluşturma | Bağlantı aşağıda |
| 762 | 'Test edilmiş Setup’ı Ed25519 ile imzala' | self.managed_sign_button | Buton oluşturma | Bağlantı aşağıda |
| 764 | 'Geçiş Anahtarıyla İmzala…' | self.bridge_sign_button | Buton oluşturma | Bağlantı aşağıda |
| 767 | 'Tek tık: İmzala → GitHub taslağı → Uzak doğrula' | self.draft_pipeline_button | Buton oluşturma | Bağlantı aşağıda |
| 770 | 'Yönetilen yayın işini denetle (Jobs)' | self.release_inspect_button | Buton oluşturma | Bağlantı aşağıda |
| 773 | 'Onaylı taslak GitHub Release oluştur' | self.release_draft_button | Buton oluşturma | Bağlantı aşağıda |
| 775 | 'Taslağın uzak dosyalarını doğrula' | self.release_verify_button | Buton oluşturma | Bağlantı aşağıda |
| 777 | 'İmzalı test kanıtlarıyla yayını onayla' | self.release_publish_button | Buton oluşturma | Bağlantı aşağıda |
| 787 | '← İş akışına dön' | self.recovery_back_button | Buton oluşturma | Bağlantı aşağıda |
| 832 | 'Ayrıntılı Günlüğü Göster' | self.detail_log_toggle | Buton oluşturma | Bağlantı aşağıda |
| 839 | 'Kopyala' | self.log_copy | Buton oluşturma | Bağlantı aşağıda |
| 844 | 'Temizle' | self.log_clear | Buton oluşturma | Bağlantı aşağıda |
| 849 | 'Günlüğü büyüt' | self.log_toggle | Buton oluşturma | Bağlantı aşağıda |
| 925 | 'Sürüm öner' | suggest | Buton oluşturma | Bağlantı aşağıda |
| 939 | 'GitHub' | self.automatic_github_source_button | Buton oluşturma | Bağlantı aşağıda |
| 944 | 'Bilgisayarımdan' | self.automatic_local_source_button | Buton oluşturma | Bağlantı aşağıda |
| 951 | 'Proje dosyası seç…' | self.automatic_source_browse | Buton oluşturma | Bağlantı aşağıda |
| 1438 | 'Bu depo için kaydet' | repo_button | Buton oluşturma | Bağlantı aşağıda |
| 1439 | 'Hesabımın tüm depolarında kullan' | owner_button | Buton oluşturma | Bağlantı aşağıda |
| 1467 | '.env.local seç' | teacher_pick | Buton oluşturma | Bağlantı aşağıda |
| 1469 | 'Seçimi temizle' | teacher_clear | Buton oluşturma | Bağlantı aşağıda |
| 1498 | '← İş akışına dön' | self.settings_back_button | Buton oluşturma | Bağlantı aşağıda |
| 1503 | 'Ayarları kaydet' | save | Buton oluşturma | Bağlantı aşağıda |
| 2101 | 'Yayın işini veya açık anahtarı değiştir…' | self.release_change_job_button | Buton oluşturma | Bağlantı aşağıda |
| 2268 | 'Ön kontrolleri yenile' | refresh | Buton oluşturma | Bağlantı aşağıda |
| 2273 | 'Gerekli araçlar ve ayarlar' | settings | Buton oluşturma | Bağlantı aşağıda |
| 2370 | f'{step.strip()}  ·  {short_names.get(full_name.strip(), full_name.strip())}' | header | Buton oluşturma | Bağlantı aşağıda |
| 3750 | 'Seçili paketi Windows Test Merkezi’nde aç' | open_test | Buton oluşturma | Bağlantı aşağıda |
| 984 | f'{title}\n{hint}' | button | Buton oluşturma | Bağlantı aşağıda |
| 3700 | '← İş akışına dön' | back | Buton oluşturma | Bağlantı aşağıda |
| 3732 | '← İşlem kuyruğuna dön' | back | Buton oluşturma | Bağlantı aşağıda |
| 2452 | panel | secondary_toggle | Buton oluşturma | Bağlantı aşağıda |
| 172 | self.automatic_mode_button.clicked | lambda: self._set_usage_mode('automatic') | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 173 | self.manual_mode_button.clicked | lambda: self._set_usage_mode('manual') | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 185 | self.github_status_button.clicked | self._github_check | Doğrudan Python / aşağıdaki yöntem | test_github_header_control.py, test_runner_job_plan.py, test_runner_live_preflight.py, test_runner_plan_live.py, test_sidebar_back_github_live.py |
| 189 | self.settings_button.clicked | self._open_settings | Doğrudan Python / aşağıdaki yöntem | test_embedded_settings_645.py, test_main_history_integration_903.py, test_precheck_settings_navigation.py, test_settings_tabs_649.py, test_settings_ui.py |
| 192 | self.operation_queue_button.clicked | self._open_operation_queue | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 196 | self.windows_test_button.clicked | self._open_windows_test_center | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 204 | self.theme_toggle.clicked | self._toggle_theme | Doğrudan Python / aşağıdaki yöntem | test_ui_application_selector_compact.py |
| 217 | self.category_choice.currentTextChanged | self._changed_category | Doğrudan Python / aşağıdaki yöntem | test_operation_ui_lock.py, test_startup_category_preference.py, test_unselected_application_guard.py |
| 221 | self.app_choice.currentTextChanged | self._changed_app | Doğrudan Python / aşağıdaki yöntem | test_operation_ui_lock.py |
| 235 | self.theme.currentIndexChanged | self._apply_theme | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 260 | self.cancel_button.clicked | self._cancel_safe_operation | Doğrudan Python / aşağıdaki yöntem | test_safe_cancel.py |
| 279 | self.result_folder_button.clicked | self._open_output | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 283 | self.result_home_button.clicked | self._return_to_automatic_home | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode.py |
| 290 | self.recovery_button.clicked | self._open_recovery | Doğrudan Python / aşağıdaki yöntem | test_embedded_settings_645.py, test_mode_specific_content.py |
| 296 | self.github_login_button.clicked | self._github_login | Doğrudan Python / aşağıdaki yöntem | test_github_source_live_sync.py, test_sidebar_back_github_live.py |
| 298 | self.github_check_button.clicked | self._github_check | Doğrudan Python / aşağıdaki yöntem | test_github_header_control.py, test_runner_job_plan.py, test_runner_live_preflight.py, test_runner_plan_live.py, test_sidebar_back_github_live.py |
| 328 | self.source_advanced_toggle.toggled | lambda checked: self._toggle_secondary_actions(checked, self.source_advanced_panel, self.source_advanced_toggle) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 338 | self.publisher_save_button.clicked | self._save_publisher_profile | Doğrudan Python / aşağıdaki yöntem | test_settings_publisher_ui_642.py |
| 343 | self.publisher_owner_button.clicked | self._save_owner_publisher_profile | Doğrudan Python / aşağıdaki yöntem | test_embedded_settings_645.py, test_settings_publisher_ui_642.py |
| 350 | self.suggest_version_button.clicked | self._suggest_version | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode.py, test_unselected_application_guard.py |
| 376 | self.build_advanced_toggle.toggled | lambda checked: self._toggle_secondary_actions(checked, self.build_advanced_panel, self.build_advanced_toggle) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 396 | self.output_choose_button.clicked | self._choose_output | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 400 | self.output_open_button.clicked | self._open_output | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 410 | self.go.clicked | self._start | workflow.py | test_approved_pr_candidate.py, test_auto_release_readiness.py, test_github_auto_source_ui.py, test_operation_ui_lock.py, test_release_session_selection.py |
| 413 | self.sync_button.clicked | self._sync | github_sync.py, local_source_prepare.py | test_attestation_issuer.py, test_auto_release_readiness.py, test_build_recipes.py, test_candidate_bridge.py, test_candidate_bridge_review.py |
| 424 | self.source_check_button.clicked | lambda: self._automate(check_only=True) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 427 | self.automate.clicked | lambda: self._automate(check_only=False) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 430 | self.tools_button.clicked | self._check_tools | tool_check.py | Ayrı davranış testi eşlenmedi |
| 433 | self.runner_button.clicked | self._runner_status | runner_status.py | test_auto_release_readiness.py |
| 436 | self.runner_ready_button.clicked | self._runner_preflight | runner_preflight.py | Ayrı davranış testi eşlenmedi |
| 439 | self.runner_plan_button.clicked | self._runner_setup_plan | runner_setup_plan.py | test_runner_setup_plan.py |
| 442 | self.runner_bundle_button.clicked | self._runner_bundle_verify | runner_bundle.py | test_runner_bundle_ui.py |
| 445 | self.runner_stage_button.clicked | self._runner_stage_check | runner_stage.py | Ayrı davranış testi eşlenmedi |
| 448 | self.runner_install_button.clicked | self._runner_install_files | runner_install.py | Ayrı davranış testi eşlenmedi |
| 451 | self.runner_registration_button.clicked | self._runner_registration_readiness | runner_registration.py | Ayrı davranış testi eşlenmedi |
| 454 | self.workflow_ready_button.clicked | self._workflow_preflight | runner_workflow_check.py | test_runner_bundle_ui.py |
| 457 | self.workflow_policy_button.clicked | self._workflow_policy_check | runner_workflow_policy.py | Ayrı davranış testi eşlenmedi |
| 460 | self.live_preflight_button.clicked | self._live_dispatch_preflight | runner_live_preflight.py | Ayrı davranış testi eşlenmedi |
| 463 | self.job_plan_button.clicked | self._prepare_live_job_plan | runner_plan_live.py | Ayrı davranış testi eşlenmedi |
| 466 | self.monitor_button.clicked | self._monitor_runs | runner_monitor.py | Ayrı davranış testi eşlenmedi |
| 469 | self.artifact_check_button.clicked | self._verify_artifact_zip | runner_artifact_verify.py | Ayrı davranış testi eşlenmedi |
| 472 | self.artifact_select_button.clicked | self._select_latest_artifact | runner_artifact_select.py | Ayrı davranış testi eşlenmedi |
| 475 | self.artifact_auto_button.clicked | self._inspect_latest_artifact | runner_artifact_auto.py | Ayrı davranış testi eşlenmedi |
| 478 | self.artifact_import_button.clicked | self._import_actions_candidate | github_actions_import.py | Ayrı davranış testi eşlenmedi |
| 481 | self.artifact_local_zip_button.clicked | self._import_actions_local_zip | github_actions_import.py | Ayrı davranış testi eşlenmedi |
| 484 | self.actions_setup_review_button.clicked | self._review_imported_actions_setup | actions_setup_review.py | Ayrı davranış testi eşlenmedi |
| 488 | self.review_link_button.clicked | self._link_review_evidence | release_job_cli.py | test_common_evidence_dispatch.py, test_review_link_gui.py |
| 492 | self.evidence_status_button.clicked | self._inspect_review_evidence_status | release_job_cli.py | test_common_evidence_status.py |
| 496 | self.evidence_next_button.clicked | self._inspect_evidence_next | release_job_cli.py | test_common_evidence_next.py |
| 500 | self.evidence_go_button.clicked | self._dispatch_evidence_next | Doğrudan Python / aşağıdaki yöntem | test_common_evidence_dispatch.py |
| 503 | self.artifact_download_button.clicked | self._download_artifact_candidate | runner_artifact_download.py | test_common_evidence_dispatch.py, test_review_link_gui.py |
| 506 | self.evidence_review_button.clicked | self._review_build_evidence | runner_evidence_review.py | Ayrı davranış testi eşlenmedi |
| 509 | self.candidate_review_button.clicked | self._review_candidate | runner_candidate_review.py | Ayrı davranış testi eşlenmedi |
| 512 | self.candidate_bridge_button.clicked | self._bridge_local_candidate | candidate_bridge_review.py | Ayrı davranış testi eşlenmedi |
| 522 | self.install_button.clicked | self._install_tool | tool_install.py | Ayrı davranış testi eşlenmedi |
| 534 | self.sign_copy_button.clicked | self._copy_signing_fingerprint | Doğrudan Python / aşağıdaki yöntem | test_signing_key_ui_745.py |
| 536 | self.sign_verify_button.clicked | self._verify_registered_key | Doğrudan Python / aşağıdaki yöntem | test_signing_key_ui_745.py |
| 538 | self.sign_export_button.clicked | self._export_public_key | Doğrudan Python / aşağıdaki yöntem | test_signing_key_ui_745.py |
| 546 | register.clicked | self._register_key | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 548 | generate.clicked | self._generate_key | Doğrudan Python / aşağıdaki yöntem | test_ui_advanced_panels_625.py |
| 550 | self.sign_button.clicked | self._sign_package | signing_cli.py | test_settings_publisher_ui_642.py, test_ui_advanced_panels_625.py |
| 552 | self.candidate_sign_button.clicked | self._sign_reviewed_candidate | candidate_signing_cli.py | test_candidate_signing_cli.py |
| 606 | self.github_source_button.clicked | lambda: self._set_source_mode('github') | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 607 | self.local_source_button.clicked | lambda: self._set_source_mode('computer') | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 619 | self.local_source_browse.clicked | self._choose_local_source | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode.py |
| 638 | self.local_mode_button.clicked | lambda: self._set_execution_mode('local') | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 642 | self.actions_mode_button.clicked | lambda: self._set_execution_mode('actions') | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 690 | self.pr_review_button.clicked | self._review_github_pr | github_pr_gate.py | Ayrı davranış testi eşlenmedi |
| 694 | self.pr_merge_button.clicked | self._merge_github_pr | github_pr_merge.py | Ayrı davranış testi eşlenmedi |
| 708 | self.pr_merge_candidate_button.clicked | self._merge_pr_and_prepare_candidate | approved_pr_candidate.py | Ayrı davranış testi eşlenmedi |
| 715 | self.local_pr_review_button.clicked | lambda: self._local_to_github_pr(False) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 718 | self.local_pr_upload_button.clicked | lambda: self._local_to_github_pr(True) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 728 | self.local_delivery_button.clicked | self._prepare_local_draft | local_delivery.py | test_pilotage_identity.py |
| 731 | self.local_delivery_retry.clicked | self._retry_local_draft | local_delivery.py | Ayrı davranış testi eşlenmedi |
| 734 | self.local_cleanup_button.clicked | self._cleanup_local_candidate | local_delivery.py | Ayrı davranış testi eşlenmedi |
| 742 | self.local_package_review.clicked | self._open_local_package_review | Doğrudan Python / aşağıdaki yöntem | test_mode_specific_content.py |
| 744 | self.local_extension_verify.clicked | self._verify_local_extension | extension_zip_review.py | Ayrı davranış testi eşlenmedi |
| 758 | self.full_draft_button.clicked | self._prepare_full_draft | managed_full_draft_pipeline.py | test_automatic_mode.py, test_automatic_mode_ui.py, test_pilotage_identity.py |
| 760 | self.candidate_pipeline_button.clicked | self._prepare_managed_candidate | managed_candidate_pipeline.py | test_common_evidence_dispatch.py, test_managed_candidate_pipeline_699.py |
| 763 | self.managed_sign_button.clicked | self._sign_managed_candidate | managed_candidate_sign_cli.py | test_managed_candidate_sign_cli.py |
| 765 | self.bridge_sign_button.clicked | self._sign_mizansen_bridge | bridge_sign_cli.py | Ayrı davranış testi eşlenmedi |
| 768 | self.draft_pipeline_button.clicked | self._sign_and_prepare_draft | managed_draft_pipeline.py | test_managed_draft_pipeline.py |
| 772 | self.release_inspect_button.clicked | self._inspect_release_job | release_job_cli.py | Ayrı davranış testi eşlenmedi |
| 774 | self.release_draft_button.clicked | self._create_release_draft | release_job_cli.py | test_release_job_cli_ui.py |
| 776 | self.release_verify_button.clicked | self._verify_release_draft | release_job_cli.py | Ayrı davranış testi eşlenmedi |
| 778 | self.release_publish_button.clicked | self._publish_release_job | release_job_cli.py | test_release_job_cli_ui.py |
| 790 | self.recovery_back_button.clicked | self._close_recovery | Doğrudan Python / aşağıdaki yöntem | test_embedded_settings_645.py |
| 836 | self.detail_log_toggle.toggled | self._set_detail_log_visible | Doğrudan Python / aşağıdaki yöntem | test_compact_journal_layout_source.py |
| 842 | self.log_copy.clicked | self._copy_log | Doğrudan Python / aşağıdaki yöntem | test_ui_log_utilities.py |
| 847 | self.log_clear.clicked | self._clear_log | Doğrudan Python / aşağıdaki yöntem | test_ui_log_utilities.py |
| 852 | self.log_toggle.clicked | self._toggle_log_height | Doğrudan Python / aşağıdaki yöntem | test_ui_log_utilities.py, test_ui_responsive_layout.py |
| 874 | self._log_shortcut.activated | self._toggle_log_height | Doğrudan Python / aşağıdaki yöntem | test_ui_log_utilities.py, test_ui_responsive_layout.py |
| 922 | self.automatic_version_input.textChanged | self._automatic_version_changed | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 923 | self.version.textChanged | self._sync_automatic_version | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 928 | suggest.clicked | self._suggest_version | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode.py, test_unselected_application_guard.py |
| 942 | self.automatic_github_source_button.clicked | lambda: self._set_source_mode('github') | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 949 | self.automatic_local_source_button.clicked | lambda: self._set_source_mode('computer') | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 955 | self.automatic_source_browse.clicked | self._choose_local_source | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode.py |
| 1440 | repo_button.clicked | lambda: self._save_settings_publisher(False) | Doğrudan Python / aşağıdaki yöntem | test_settings_tabs_649.py |
| 1441 | owner_button.clicked | lambda: self._save_settings_publisher(True) | Doğrudan Python / aşağıdaki yöntem | test_settings_tabs_649.py |
| 1468 | teacher_pick.clicked | self._pick_teacher_env | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1470 | teacher_clear.clicked | lambda: self.settings_teacher_env.clear() | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1501 | self.settings_back_button.clicked | self._close_settings | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode.py, test_settings_back_navigation.py |
| 1505 | save.clicked | self._save_settings | Doğrudan Python / aşağıdaki yöntem | test_precheck_settings_navigation.py, test_settings_back_navigation.py, test_settings_tabs_649.py |
| 2104 | self.release_change_job_button.clicked | self._change_release_job | Doğrudan Python / aşağıdaki yöntem | test_release_session_selection.py |
| 2272 | refresh.clicked | self._refresh_prechecks | Doğrudan Python / aşağıdaki yöntem | test_github_source_live_sync.py, test_precheck_center_layout.py, test_sidebar_back_github_live.py, test_unselected_application_guard.py |
| 2276 | settings.clicked | self._open_required_tools_settings | Doğrudan Python / aşağıdaki yöntem | test_precheck_settings_navigation.py |
| 2513 | header.clicked | lambda _=False, i=stage_index: self._select_stage(i) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 3751 | open_test.clicked | self._open_selected_history_artifact_in_windows_test | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 3905 | self.login_thread.started | self.login_worker.run | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 3906 | self.login_worker.code_ready | self._github_code_ready | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 3907 | self.login_worker.finished | self._github_login_finished | Doğrudan Python / aşağıdaki yöntem | test_github_source_live_sync.py |
| 3908 | self.login_worker.finished | self.login_thread.quit | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 3909 | self.login_thread.finished | self.login_worker.deleteLater | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 3910 | self.login_thread.finished | self.login_thread.deleteLater | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 3911 | self.login_thread.finished | self._github_login_cleanup | Doğrudan Python / aşağıdaki yöntem | test_github_source_live_sync.py |
| 4033 | self.thread.started | self.worker.run | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 4034 | self.worker.line | self._worker_line | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode.py, test_automatic_mode_ui.py, test_release_session_bridge.py |
| 4035 | self.worker.completed | self._finished | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode.py, test_github_source_live_sync.py, test_operation_result_summary.py, test_operation_ui_lock.py, test_ui_compact_source_and_theme.py |
| 4036 | self.worker.completed | self.thread.quit | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 4037 | self.thread.finished | self.worker.deleteLater | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 4038 | self.thread.finished | self.thread.deleteLater | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 4039 | self.thread.finished | self._clear_thread | Doğrudan Python / aşağıdaki yöntem | test_operation_ui_lock.py, test_safe_cancel.py |
| 127 | automatic | 'manual' | Doğrudan Python / aşağıdaki yöntem | test_audit_20261105.py, test_automatic_mode.py, test_automatic_mode_ui.py |
| 130 | local | 'actions' | Doğrudan Python / aşağıdaki yöntem | test_mode_specific_content.py, test_stage_primary_actions.py, test_workflow_mode_ui.py |
| 878 | shortcut.activated | lambda index=stage_number - 1: self._select_stage(index) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 994 | button.clicked | handler | Doğrudan Python / aşağıdaki yöntem | test_common_evidence_dispatch.py, test_ui_advanced_panels_625.py |
| 1012 | source | 'Kaynaklar hazırlanıyor' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1013 | app | 'Uygulama kontrol ediliyor' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1014 | tests | 'Testler çalıştırılıyor' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1015 | setup | 'Kurulum dosyası oluşturuluyor' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1016 | security | 'Güvenlik kontrolü yapılıyor' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1017 | files | 'Dosyalar doğrulanıyor' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1018 | result | 'Sonuç hazırlanıyor' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1019 | cleanup | 'Geçici dosyalar temizleniyor' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1268 | automatic | 'manual' | Doğrudan Python / aşağıdaki yöntem | test_audit_20261105.py, test_automatic_mode.py, test_automatic_mode_ui.py |
| 2114 | github | 'computer' | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode_ui.py, test_local_github_pr_automation.py, test_pilotage_identity.py |
| 2163 | local | 'actions' | Doğrudan Python / aşağıdaki yöntem | test_mode_specific_content.py, test_stage_primary_actions.py, test_workflow_mode_ui.py |
| 2287 | #7d2733 | '#ffdddd' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 2288 | #6c4b0f | '#fff0bd' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 2289 | #344863 | '#e8f0ff' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 2290 | #414954 | '#f0f1f3' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 3703 | back.clicked | lambda _=False: self._select_stage(0) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 4387 |  | final_detail | Doğrudan Python / aşağıdaki yöntem | test_operation_result_summary.py, test_ui_compact_source_and_theme.py |
| 4482 | #252c37 | '#313945' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 4482 | #f1f2f4 | '#e3e6ea' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1096 | tamamlandı | 'doğrulandı' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1198 | GitHub commit doğrulandı: | 'LOCAL_SOURCE_VERIFIED=' | Doğrudan Python / aşağıdaki yöntem | test_workflow.py |
| 3735 | back.clicked | self._history_back | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 3737 | back.clicked | self._open_operation_queue | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1130 | tamamlandı | 'doğrulandı' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 1200 | SIGNING_STAGE=key-check | 'SIGNING_STAGE=signing' | Doğrudan Python / aşağıdaki yöntem | test_automatic_signing.py |
| 1540 | NEXT_PUBLIC_SUPABASE_URL | 'NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY' | Doğrudan Python / aşağıdaki yöntem | test_teacher_managed_build_route.py, test_teacher_public_env.py |
| 2433 | search.textChanged | lambda _value, stage=stage_index: self._refresh_stage_tool_group(stage) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 2491 | secondary_toggle.toggled | lambda checked, pane=secondary_panel, toggle=secondary_toggle: self._toggle_secondary_actions(checked, pane, toggle) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 2709 | rundows | 'paranoya' | Doğrudan Python / aşağıdaki yöntem | test_paranoya_build.py, test_standard_workflow_route.py, test_ui_package_checkbox.py, test_windows_artifact_check.py |
| 1098 | başarısız | 'hazırlanamadı' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 2496 | search.textChanged | lambda query, toggle=secondary_toggle: toggle.setChecked(True) if query.strip() and toggle.isVisible() else None | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |

### Diyaloglar ve işlem yöntemleri

| Yöntem | Satır | Diyalog / gerçek işlem çağrıları |
|---|---|---|
| main | 4554 | QMessageBox.information |
| __init__ | 114 | self.auto_sign.setMinimumHeight, self.auto_sign.setObjectName, self.bridge_sign_button.clicked.connect, self.bridge_sign_button.setToolTip, self.candidate_sign_button.clicked.connect, self.local_extension_verify.clicked.connect, self.managed_sign_button.clicked.connect, self.publisher_save_button.clicked.connect, self.release_verify_button.clicked.connect, self.sign_button.clicked.connect, self.sign_copy_button.clicked.connect, self.sign_export_button.clicked.connect, self.sign_verify_button.clicked.connect, self.signing_fingerprint.setObjectName, self.signing_fingerprint.setPlaceholderText, self.signing_fingerprint.setReadOnly, signing_row.addLayout, signing_row.addWidget, signing_tools.addWidget |
| _set_usage_mode | 1267 | self._save_config |
| _automatic_import_package | 1336 | QFileDialog.getOpenFileName, self._launch |
| _build_settings_page | 1365 | save.clicked.connect, save.setObjectName, self._save_settings_publisher |
| _open_settings | 1514 | QMessageBox.information |
| _pick_teacher_env | 1530 | QFileDialog.getOpenFileName, QMessageBox.warning |
| _close_settings | 1568 | QMessageBox.question |
| _save_settings_publisher | 1595 | self._save_owner_publisher_profile, self._save_publisher_profile |
| _save_settings | 1604 | QMessageBox.information, self._save_config |
| _require_application | 1652 | QMessageBox.warning |
| _suggest_version | 1666 | self._launch |
| _select_release_job | 1675 | QFileDialog.getExistingDirectory, QMessageBox.warning |
| _release_public_key | 1711 | QFileDialog.getOpenFileName |
| _prepare_full_draft | 1727 | QMessageBox.question, QMessageBox.warning, self._launch |
| _prepare_local_draft | 1767 | QMessageBox.question, QMessageBox.warning, self._launch |
| _retry_local_draft | 1819 | QMessageBox.question, QMessageBox.warning, self._launch |
| _cleanup_local_candidate | 1848 | QMessageBox.question, QMessageBox.warning, self._launch |
| _prepare_managed_candidate | 1870 | QMessageBox.question, QMessageBox.warning, self._launch |
| _sign_managed_candidate | 1890 | QMessageBox.question, QMessageBox.warning, self._launch |
| _sign_mizansen_bridge | 1923 | QFileDialog.getOpenFileName, QMessageBox.question, QMessageBox.warning, self._launch |
| _sign_and_prepare_draft | 1971 | QMessageBox.question, QMessageBox.warning, self._launch |
| _inspect_release_job | 2007 | self._launch |
| _create_release_draft | 2013 | QInputDialog.getMultiLineText, QMessageBox.question, QMessageBox.warning, self._launch |
| _verify_release_draft | 2052 | self._launch |
| _publish_release_job | 2062 | QFileDialog.getOpenFileName, QInputDialog.getText, QMessageBox.information, QMessageBox.warning, self._launch |
| _choose_local_source | 2123 | QFileDialog.getOpenFileName, QMessageBox.warning |
| _local_source_argument | 2145 | QMessageBox.warning |
| _set_execution_mode | 2160 | QMessageBox.information |
| _reflow_action_buttons | 2598 | grid.removeWidget |
| _reflow_automatic_cards | 2613 | self.automatic_action_layout.removeWidget |
| _save_config | 2658 | write |
| _changed_app | 2686 | self._refresh_signing_status, self.bridge_sign_button.setEnabled, self.bridge_sign_button.setToolTip |
| _update_category_workflow | 2718 | self.auto_sign.setVisible, self.local_extension_verify.setVisible |
| _verify_local_extension | 2817 | QMessageBox.warning, self._launch |
| _refresh_signing_status | 2826 | self.sign_register_button.setText, self.signing_fingerprint.clear, self.signing_fingerprint.setText, self.signing_status.setText |
| _copy_signing_fingerprint | 2860 | QMessageBox.warning |
| _verify_registered_key | 2867 | QMessageBox.information, QMessageBox.warning, self._refresh_signing_status |
| _export_public_key | 2878 | QFileDialog.getSaveFileName, QMessageBox.information, QMessageBox.warning, stream.write |
| _register_key | 2902 | QFileDialog.getOpenFileName, QMessageBox.question, QMessageBox.warning, self._refresh_signing_status |
| _generate_key | 2933 | QFileDialog.getSaveFileName, QMessageBox.information, QMessageBox.question, QMessageBox.warning, self._refresh_signing_status |
| _sign_package | 2958 | QFileDialog.getOpenFileName, QMessageBox.information, QMessageBox.question, QMessageBox.warning, self._launch, self._refresh_signing_status |
| _sign_reviewed_candidate | 3000 | QFileDialog.getOpenFileName, QMessageBox.question, QMessageBox.warning, self._launch |
| _choose_output | 3032 | QFileDialog.getExistingDirectory, self._save_config |
| _open_output | 3040 | QMessageBox.information, QMessageBox.warning |
| _save_publisher_profile | 3065 | QMessageBox.information, QMessageBox.question, QMessageBox.warning, save_publisher |
| _save_owner_publisher_profile | 3087 | QMessageBox.information, QMessageBox.question, QMessageBox.warning, save_owner_publisher |
| _local_to_github_pr | 3123 | QMessageBox.information, QMessageBox.question, QMessageBox.warning, self._launch |
| _review_github_pr | 3148 | QInputDialog.getInt, self._launch |
| _merge_github_pr | 3161 | QInputDialog.getInt, QMessageBox.warning, self._launch |
| _merge_pr_and_prepare_candidate | 3191 | QInputDialog.getInt, QMessageBox.question, QMessageBox.warning, self._launch |
| _sync | 3230 | QMessageBox.question, self._launch |
| _automate | 3250 | QMessageBox.information, QMessageBox.question, QMessageBox.warning, self._launch, self.auto_sign.isChecked, signing_support |
| _runner_status | 3317 | self._launch |
| _runner_preflight | 3322 | self._launch |
| _runner_setup_plan | 3327 | self._launch |
| _runner_bundle_verify | 3332 | QFileDialog.getOpenFileName, QInputDialog.getText, QMessageBox.warning, self._launch |
| _runner_stage_check | 3354 | QFileDialog.getOpenFileName, QInputDialog.getText, QMessageBox.warning, self._launch |
| _runner_install_files | 3375 | QFileDialog.getExistingDirectory, QFileDialog.getOpenFileName, QInputDialog.getText, QMessageBox.question, QMessageBox.warning, self._launch |
| _runner_registration_readiness | 3409 | QFileDialog.getExistingDirectory, self._launch |
| _workflow_preflight | 3419 | self._launch |
| _workflow_policy_check | 3424 | QFileDialog.getOpenFileName, self._launch |
| _live_dispatch_preflight | 3434 | QMessageBox.warning, __import__('PySide6.QtWidgets', fromlist=['QInputDialog']).QInputDialog.getText, self._launch |
| _prepare_live_job_plan | 3449 | self._launch |
| _monitor_runs | 3455 | self._launch |
| _review_candidate | 3460 | self._launch |
| _bridge_local_candidate | 3465 | QFileDialog.getOpenFileName, QInputDialog.getText, QMessageBox.warning, self._launch |
| _review_build_evidence | 3485 | QInputDialog.getInt, QInputDialog.getText, QMessageBox.warning, self._launch |
| _verify_artifact_zip | 3503 | QFileDialog.getOpenFileName, QInputDialog.getInt, QInputDialog.getText, QMessageBox.warning, self._launch |
| _select_latest_artifact | 3527 | self._launch |
| _inspect_latest_artifact | 3533 | self._launch |
| _import_actions_candidate | 3538 | self._launch |
| _import_actions_local_zip | 3545 | QFileDialog.getExistingDirectory, QFileDialog.getOpenFileName, self._launch |
| _review_imported_actions_setup | 3559 | QFileDialog.getOpenFileName, QInputDialog.getText, self._launch |
| _link_review_evidence | 3578 | QFileDialog.getExistingDirectory, QMessageBox.question, QMessageBox.warning, self._launch |
| _inspect_review_evidence_status | 3606 | QMessageBox.warning, self._launch |
| _inspect_evidence_next | 3620 | QMessageBox.warning, self._launch |
| _dispatch_evidence_next | 3635 | QMessageBox.information, QMessageBox.question, QMessageBox.warning |
| _download_artifact_candidate | 3664 | QInputDialog.getInt, QInputDialog.getText, QMessageBox.warning, self._launch |
| _open_selected_history_artifact_in_windows_test | 3767 | QMessageBox.warning, history.verify_file |
| _open_operation_queue | 3793 | QMessageBox.warning |
| _check_tools | 3803 | self._launch |
| _install_tool | 3806 | QMessageBox.information, QMessageBox.question, QMessageBox.warning, self._launch |
| _start | 3831 | QMessageBox.warning, self._launch |
| _github_login | 3883 | QInputDialog.getText |
| _github_code_ready | 3915 | QMessageBox.information |
| _github_login_finished | 3926 | QMessageBox.warning |
| _launch | 3947 | {'github_actions_import.py': 'actions_zip_import', 'actions_setup_review.py': 'actions_setup_review', 'signing_cli.py': 'local_sign', 'release_job_cli.py': 'managed_release_check'}.get |
| _finished | 4219 | signing_evidence.get, verify |
| closeEvent | 4456 | QMessageBox.information |
## operation_history_dialog.py

| Satır | UI / sinyal veya menü öğesi | Bağlantı | Backend dosyaları | Test referansları |
|---|---|---|---|---|
| 26 | 'Yenile' | refresh | Buton oluşturma | Bağlantı aşağıda |
| 29 | 'Seçili işleme dosya SHA-256 kanıtı ekle' | record | Buton oluşturma | Bağlantı aşağıda |
| 32 | 'Ed25519 imzasını doğrula' | sign | Buton oluşturma | Bağlantı aşağıda |
| 35 | 'GitHub yayınını doğrula' | remote | Buton oluşturma | Bağlantı aşağıda |
| 23 | self.table.itemSelectionChanged | self.show_details | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 27 | refresh.clicked | self.refresh | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode_ui.py, test_compact_journal_layout_source.py, test_github_header_control.py, test_github_logo_cache.py, test_github_source_live_sync.py |
| 30 | record.clicked | self.add_evidence | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 33 | sign.clicked | self.verify_signature | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 36 | remote.clicked | self.verify_publication | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |

### Diyaloglar ve işlem yöntemleri

| Yöntem | Satır | Diyalog / gerçek işlem çağrıları |
|---|---|---|
| __init__ | 10 | sign.clicked.connect |
| show_details | 62 | self.history.verify_file |
| add_evidence | 90 | QFileDialog.getOpenFileName, QMessageBox.warning |
| verify_signature | 104 | QFileDialog.getOpenFileName, QMessageBox.warning, VerifiedEvidence(self.history.queue.path).record_signature |
| verify_publication | 124 | QFileDialog.getOpenFileName, QMessageBox.question, QMessageBox.warning |
## operation_queue_dialog.py

| Satır | UI / sinyal veya menü öğesi | Bağlantı | Backend dosyaları | Test referansları |
|---|---|---|---|---|
| 74 | 'Araç kontrolünü sıraya ekle' | self.add_button | Buton oluşturma | Bağlantı aşağıda |
| 77 | 'Kaynak kontrolünü sıraya ekle' | self.source_button | Buton oluşturma | Bağlantı aşağıda |
| 80 | 'Yerel TEST paketini sıraya ekle' | self.package_button | Buton oluşturma | Bağlantı aşağıda |
| 84 | 'Sıradaki güvenli işlemi çalıştır' | self.run_button | Buton oluşturma | Bağlantı aşağıda |
| 87 | 'Bekleyeni iptal et' | self.cancel_button | Buton oluşturma | Bağlantı aşağıda |
| 90 | 'Kanıt kontrolü sonrası yeniden dene' | self.retry_button | Buton oluşturma | Bağlantı aşağıda |
| 94 | 'İşlem Geçmişi ve Kanıt Merkezi' | self.history_button | Buton oluşturma | Bağlantı aşağıda |
| 97 | 'Sürüm Durumu ve Yayına Hazırlık' | self.release_status_button | Buton oluşturma | Bağlantı aşağıda |
| 75 | self.add_button.clicked | self.enqueue | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 78 | self.source_button.clicked | self.enqueue_source | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 82 | self.package_button.clicked | self.enqueue_package | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 85 | self.run_button.clicked | self.run_next | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 88 | self.cancel_button.clicked | self.cancel_selected | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 91 | self.retry_button.clicked | self.retry_selected | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 95 | self.history_button.clicked | self.open_history | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode.py, test_final_windows_collision_and_pages.py |
| 98 | self.release_status_button.clicked | self.open_release_status | Doğrudan Python / aşağıdaki yöntem | test_final_windows_collision_and_pages.py |
| 102 | self._refresh_timer.timeout | self.refresh | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode_ui.py, test_compact_journal_layout_source.py, test_github_header_control.py, test_github_logo_cache.py, test_github_source_live_sync.py |
| 157 | self._thread.started | self._worker.run | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 158 | self._worker.finished | self._finished | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode.py, test_github_source_live_sync.py, test_operation_result_summary.py, test_operation_ui_lock.py, test_ui_compact_source_and_theme.py |
| 159 | self._worker.finished | self._thread.quit | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 160 | self._thread.finished | self._worker.deleteLater | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 161 | self._thread.finished | self._thread.deleteLater | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 162 | self._thread.finished | self._cleanup | Doğrudan Python / aşağıdaki yöntem | test_audit_20261105.py, test_candidate_bridge_review.py, test_fresh_workflow.py, test_github_source_live_sync.py, test_local_delivery.py |

### Diyaloglar ve işlem yöntemleri

| Yöntem | Satır | Diyalog / gerçek işlem çağrıları |
|---|---|---|
| enqueue | 125 | QMessageBox.warning |
| enqueue_package | 136 | QMessageBox.question, QMessageBox.warning |
| cancel_selected | 176 | QMessageBox.warning |
| retry_selected | 185 | QMessageBox.question, QMessageBox.warning |
| closeEvent | 217 | QMessageBox.information |
## recovery_panel.py

| Satır | UI / sinyal veya menü öğesi | Bağlantı | Backend dosyaları | Test referansları |
|---|---|---|---|---|
| 58 | title | button | Buton oluşturma | Bağlantı aşağıda |
| 78 | title | button | Buton oluşturma | Bağlantı aşağıda |
| 119 | title | button | Buton oluşturma | Bağlantı aşağıda |
| 75 | self.job.textChanged | self.refresh_job_status | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode_ui.py |
| 210 | worker.completed | self._logo_ready | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 211 | worker.finished | lambda w=worker: self._logo_workers.remove(w) if w in self._logo_workers else None | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 60 | button.clicked | handler | Doğrudan Python / aşağıdaki yöntem | test_common_evidence_dispatch.py, test_ui_advanced_panels_625.py |
| 77 | Mevcut işi seç | self.choose | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode.py, test_github_auto_source_ui.py, test_github_logo_cache.py |
| 77 | Uygulama / sürüm işini bul | self.discover_job | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 80 | button.clicked | handler | Doğrudan Python / aşağıdaki yöntem | test_common_evidence_dispatch.py, test_ui_advanced_panels_625.py |
| 98 | 01 · Hazırlık ve test | [('GitHub kaynaklarını al', 'source'), ('Test / derleme tariflerini denetle', 'audit'), ('Hazır imzalı paketi doğrula', 'import-package'), ('Yerel testleri çalıştır', 'test'), ('Paketi derle ve doğrula', 'build')] | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 102 | 02 · İmza ve yayın hazırlığı | [('Paketi imzala', 'sign'), ('Yayın planını incele', 'plan'), ('Yayın öncesi eksikleri incele', 'readiness'), ('Yayın dosyalarını hazırla', 'stage')] | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 105 | 03 · Metadata ve GitHub | [('Güncelleme kayıtlarını incele', 'metadata'), ('Metadata şema geçişini incele', 'migration-review'), ('GitHub taslak yayınını hazırla', 'draft'), ('Taslak dosyalarını doğrula', 'verify-draft')] | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 108 | 04 · Yayın ve Windows doğrulama | [('Son yayını yap', 'publish'), ('Windows kurulum test planı', self.test_plan), ('Windows test sonuçlarını incele', self.test_results), ('Kurulum kaydını incele', self.observe), ('Güncelleyici güven anahtarlarını incele', self.trust_scan)] | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 175 | id | 'Kısa kimlik' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 175 | name | 'Proje adı' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 175 | repository | 'GitHub owner/repo' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 301 | test | 'build' | Doğrudan Python / aşağıdaki yöntem | test_automatic_signing.py, test_bridge_sign_cli.py, test_build_recipes.py, test_common_evidence_status.py, test_final_conversation_comparison.py |
| 56 | Yeni proje | self.add | Doğrudan Python / aşağıdaki yöntem | test_app_choice_icons_source.py, test_auto_release_readiness.py, test_build_advanced_ui.py, test_build_recipes.py, test_ci_test_discovery.py |
| 56 | Düzenle | self.edit | Doğrudan Python / aşağıdaki yöntem | test_recovery_pipeline_integration.py, test_release_notes.py |
| 57 | Kaldır | self.remove | Doğrudan Python / aşağıdaki yöntem | test_final_conversation_comparison.py, test_fresh_workflow.py, test_playlist_standard_build.py, test_playlist_user_data_guard.py, test_recovery_workflow.py |
| 57 | Etkinliği değiştir | self.toggle | Doğrudan Python / aşağıdaki yöntem | test_audit_20261105.py, test_automatic_mode_ui.py, test_build_advanced_ui.py, test_compact_journal_layout_source.py, test_compact_workflow_layout.py |
| 57 | Derleme tarifi | self.recipe | Doğrudan Python / aşağıdaki yöntem | test_artifact_guard.py, test_audit_20261105.py, test_build_recipes.py, test_final_conversation_comparison.py, test_local_source_menu.py |
| 99 | GitHub kaynaklarını al | 'source' | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode_ui.py, test_automatic_signing.py, test_auto_release_readiness.py, test_bridge_sign_cli.py, test_common_evidence_next.py |
| 99 | Test / derleme tariflerini denetle | 'audit' | Doğrudan Python / aşağıdaki yöntem | test_managed_candidate_pipeline_699.py |
| 100 | Hazır imzalı paketi doğrula | 'import-package' | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode.py, test_mode_specific_content.py, test_signed_package_import.py |
| 101 | Yerel testleri çalıştır | 'test' | Doğrudan Python / aşağıdaki yöntem | test_bridge_sign_cli.py, test_build_recipes.py, test_ci_test_discovery.py, test_common_evidence_dispatch.py, test_common_evidence_next.py |
| 101 | Paketi derle ve doğrula | 'build' | Doğrudan Python / aşağıdaki yöntem | test_automatic_signing.py, test_bridge_sign_cli.py, test_build_recipes.py, test_common_evidence_status.py, test_final_conversation_comparison.py |
| 103 | Paketi imzala | 'sign' | Doğrudan Python / aşağıdaki yöntem | test_common_evidence_dispatch.py, test_common_evidence_next.py, test_managed_draft_pipeline.py, test_managed_job_recovery.py, test_recovery_workflow.py |
| 103 | Yayın planını incele | 'plan' | Doğrudan Python / aşağıdaki yöntem | test_managed_job_recovery.py, test_recovery_pipeline_integration.py |
| 104 | Yayın öncesi eksikleri incele | 'readiness' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 104 | Yayın dosyalarını hazırla | 'stage' | Doğrudan Python / aşağıdaki yöntem | test_common_evidence_dispatch.py, test_common_evidence_next.py, test_workflow.py |
| 106 | Güncelleme kayıtlarını incele | 'metadata' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 106 | Metadata şema geçişini incele | 'migration-review' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 107 | GitHub taslak yayınını hazırla | 'draft' | Doğrudan Python / aşağıdaki yöntem | test_auto_release_readiness.py, test_common_release_draft.py, test_draft_cli_adapter.py, test_local_delivery.py, test_managed_draft_pipeline.py |
| 107 | Taslak dosyalarını doğrula | 'verify-draft' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 109 | Son yayını yap | 'publish' | Doğrudan Python / aşağıdaki yöntem | test_automatic_signing.py, test_common_evidence_dispatch.py, test_generic_build_plan.py, test_managed_job_recovery.py, test_recovery_pipeline_integration.py |
| 109 | Windows kurulum test planı | self.test_plan | Doğrudan Python / aşağıdaki yöntem | test_paranoya_build.py, test_runner_job_plan.py, test_runner_setup_plan.py |
| 110 | Windows test sonuçlarını incele | self.test_results | Doğrudan Python / aşağıdaki yöntem | test_ui_compact_source_and_theme.py |
| 110 | Kurulum kaydını incele | self.observe | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode_ui.py, test_build_recipes.py, test_candidate_bridge.py, test_candidate_bridge_review.py, test_operation_result_summary.py |
| 111 | Güncelleyici güven anahtarlarını incele | self.trust_scan | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 124 | button.clicked | lambda checked=False, a=action: self.run(a) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 127 | button.clicked | action | Doğrudan Python / aşağıdaki yöntem | test_actions_setup_review.py, test_automatic_mode_ui.py, test_candidate_signing_cli.py, test_common_evidence_dispatch.py, test_common_evidence_next.py |
| 336 | --test-evidence | 'Bağımsız Windows test kanıtı JSON' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 337 | --test-signature | 'Test kanıtı imzası' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 338 | --trusted-test-key | 'Bağımsız test doğrulayıcısının güvenilir açık anahtarı' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |

### Diyaloglar ve işlem yöntemleri

| Yöntem | Satır | Diyalog / gerçek işlem çağrıları |
|---|---|---|
| run | 282 | QFileDialog.getExistingDirectory, QFileDialog.getOpenFileName, QInputDialog.getText, QMessageBox.question, QMessageBox.warning, self.host._launch |
| fields | 172 | QInputDialog.getItem, QInputDialog.getText |
| add | 189 | QMessageBox.warning, save_project |
| edit | 197 | QMessageBox.warning, save_project |
| _fetch_logo | 205 | self._logo_workers.remove |
| _logo_ready | 214 | save_project |
| remove | 225 | QMessageBox.warning, remove_project |
| toggle | 231 | QMessageBox.warning, save_project |
| recipe | 239 | QInputDialog.getItem, QInputDialog.getText, QMessageBox.warning, save_project |
| choose | 251 | QFileDialog.getExistingDirectory |
| discover_job | 256 | QMessageBox.warning |
| test_plan | 349 | QMessageBox.warning, write |
| observe | 365 | QMessageBox.warning |
| test_results | 385 | QFileDialog.getOpenFileName, QMessageBox.warning |
| trust_scan | 401 | QFileDialog.getExistingDirectory, QMessageBox.warning |
## release_status_panel_dialog.py

| Satır | UI / sinyal veya menü öğesi | Bağlantı | Backend dosyaları | Test referansları |
|---|---|---|---|---|
| 22 | 'Kanıt durumunu yenile' | button | Buton oluşturma | Bağlantı aşağıda |
| 20 | self.table.itemSelectionChanged | self.details_for_selection | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 23 | button.clicked | self.refresh | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode_ui.py, test_compact_journal_layout_source.py, test_github_header_control.py, test_github_logo_cache.py, test_github_source_live_sync.py |

### Diyaloglar ve işlem yöntemleri

| Yöntem | Satır | Diyalog / gerçek işlem çağrıları |
|---|---|---|
## visual_identity.py

| Satır | UI / sinyal veya menü öğesi | Bağlantı | Backend dosyaları | Test referansları |
|---|---|---|---|---|
| 93 | temizle | 'delete' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 93 | kaldır | 'delete' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 93 | sil | 'delete' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 93 | kaydet | 'save' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 94 | düzenle | 'sign' | Doğrudan Python / aşağıdaki yöntem | test_common_evidence_dispatch.py, test_common_evidence_next.py, test_managed_draft_pipeline.py, test_managed_job_recovery.py, test_recovery_workflow.py |
| 94 | ekle | 'add' | Doğrudan Python / aşağıdaki yöntem | test_auto_release_readiness.py, test_eokul.py |
| 94 | yeni proje | 'add' | Doğrudan Python / aşağıdaki yöntem | test_auto_release_readiness.py, test_eokul.py |
| 94 | vazgeç | 'cancel' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 95 | ayar | 'settings' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 95 | gelişmiş | 'settings' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 95 | etkinlik | 'settings' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 96 | kopyala | 'copy' | Doğrudan Python / aşağıdaki yöntem | test_local_source_menu.py |
| 96 | iptal | 'cancel' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 96 | durdur | 'cancel' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 97 | günlük | 'history' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 97 | günlüğ | 'history' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 97 | geçmiş | 'history' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 97 | önceki | 'history' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 97 | kuyru | 'queue' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 98 | anahtar | 'key' | Doğrudan Python / aşağıdaki yöntem | test_auto_release_readiness.py, test_managed_candidate_sign_cli.py, test_managed_draft_pipeline.py, test_managed_full_draft_pipeline.py |
| 98 | parmak | 'key' | Doğrudan Python / aşağıdaki yöntem | test_auto_release_readiness.py, test_managed_candidate_sign_cli.py, test_managed_draft_pipeline.py, test_managed_full_draft_pipeline.py |
| 98 | imza | 'sign' | Doğrudan Python / aşağıdaki yöntem | test_common_evidence_dispatch.py, test_common_evidence_next.py, test_managed_draft_pipeline.py, test_managed_job_recovery.py, test_recovery_workflow.py |
| 98 | doğrula | 'verify' | Doğrudan Python / aşağıdaki yöntem | test_common_release_draft.py, test_managed_draft_pipeline.py, test_release_version_guard.py, test_workflow.py |
| 99 | kontrol | 'verify' | Doğrudan Python / aşağıdaki yöntem | test_common_release_draft.py, test_managed_draft_pipeline.py, test_release_version_guard.py, test_workflow.py |
| 99 | kanıt | 'verify' | Doğrudan Python / aşağıdaki yöntem | test_common_release_draft.py, test_managed_draft_pipeline.py, test_release_version_guard.py, test_workflow.py |
| 99 | taslak | 'upload' | Doğrudan Python / aşağıdaki yöntem | test_common_release_draft.py, test_local_delivery.py |
| 99 | yayın | 'upload' | Doğrudan Python / aşağıdaki yöntem | test_common_release_draft.py, test_local_delivery.py |
| 100 | yükle | 'upload' | Doğrudan Python / aşağıdaki yöntem | test_common_release_draft.py, test_local_delivery.py |
| 100 | indir | 'download' | Doğrudan Python / aşağıdaki yöntem | test_auto_release_readiness.py, test_common_release_draft.py, test_local_delivery.py, test_recovery_pipeline_integration.py, test_runner_artifact_auto.py |
| 100 | github | 'github' | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode_ui.py, test_unselected_application_guard.py |
| 100 | runner | 'runner' | Doğrudan Python / aşağıdaki yöntem | test_runner_install.py, test_runner_workflow_check.py, test_runner_workflow_policy.py |
| 101 | actions | 'runner' | Doğrudan Python / aşağıdaki yöntem | test_runner_install.py, test_runner_workflow_check.py, test_runner_workflow_policy.py |
| 101 | bilgisayar | 'computer' | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode_ui.py, test_local_github_pr_automation.py, test_pilotage_identity.py |
| 101 | klasör | 'folder' | Doğrudan Python / aşağıdaki yöntem | test_playlist_windows_smoke.py, test_quarantine_attestation_review.py, test_transfer_inbox.py, test_transfer_quarantine.py |
| 101 | konum | 'folder' | Doğrudan Python / aşağıdaki yöntem | test_playlist_windows_smoke.py, test_quarantine_attestation_review.py, test_transfer_inbox.py, test_transfer_quarantine.py |
| 102 | dosya | 'folder' | Doğrudan Python / aşağıdaki yöntem | test_playlist_windows_smoke.py, test_quarantine_attestation_review.py, test_transfer_inbox.py, test_transfer_quarantine.py |
| 102 | proje | 'folder' | Doğrudan Python / aşağıdaki yöntem | test_playlist_windows_smoke.py, test_quarantine_attestation_review.py, test_transfer_inbox.py, test_transfer_quarantine.py |
| 102 | test | 'test' | Doğrudan Python / aşağıdaki yöntem | test_bridge_sign_cli.py, test_build_recipes.py, test_ci_test_discovery.py, test_common_evidence_dispatch.py, test_common_evidence_next.py |
| 102 | derle | 'build' | Doğrudan Python / aşağıdaki yöntem | test_automatic_signing.py, test_bridge_sign_cli.py, test_build_recipes.py, test_common_evidence_status.py, test_final_conversation_comparison.py |
| 103 | oluştur | 'package' | Doğrudan Python / aşağıdaki yöntem | test_attestation_issuer.py, test_candidate_bridge_review.py, test_generic_package_review.py, test_main_history_integration_903.py |
| 103 | paket | 'package' | Doğrudan Python / aşağıdaki yöntem | test_attestation_issuer.py, test_candidate_bridge_review.py, test_generic_package_review.py, test_main_history_integration_903.py |
| 103 | kayna | 'source' | Doğrudan Python / aşağıdaki yöntem | test_automatic_mode_ui.py, test_automatic_signing.py, test_auto_release_readiness.py, test_bridge_sign_cli.py, test_common_evidence_next.py |
| 103 | yenile | 'refresh' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 104 | güncelle | 'refresh' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 104 | dön | 'back' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 104 | geri | 'back' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 104 | diğer | 'more' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 105 | seç | 'folder' | Doğrudan Python / aşağıdaki yöntem | test_playlist_windows_smoke.py, test_quarantine_attestation_review.py, test_transfer_inbox.py, test_transfer_quarantine.py |
| 105 | gözat | 'folder' | Doğrudan Python / aşağıdaki yöntem | test_playlist_windows_smoke.py, test_quarantine_attestation_review.py, test_transfer_inbox.py, test_transfer_quarantine.py |
| 105 | bağlan | 'link' | Doğrudan Python / aşağıdaki yöntem | test_playlist_windows_smoke.py, test_transfer_quarantine.py |
| 105 | bul | 'search' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 106 | başlat | 'play' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 106 | plan | 'plan' | Doğrudan Python / aşağıdaki yöntem | test_managed_job_recovery.py, test_recovery_pipeline_integration.py |
| 106 | sürüm | 'tag' | Doğrudan Python / aşağıdaki yöntem | test_automatic_signing.py, test_common_release_draft.py, test_local_delivery.py, test_managed_draft_pipeline.py, test_managed_job_recovery.py |
| 106 | incele | 'search' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 123 | ⚙  | '☷ ' | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |

### Diyaloglar ve işlem yöntemleri

| Yöntem | Satır | Diyalog / gerçek işlem çağrıları |
|---|---|---|
| apply | 110 | {'Kurulum dosyası oluştur': 'package', 'Yeni sürüm hazırla': 'upload', 'Hazır paketi kontrol et': 'verify', 'Önceki işlemler': 'history'}.items |
## windows_test_center_dialog.py

| Satır | UI / sinyal veya menü öğesi | Bağlantı | Backend dosyaları | Test referansları |
|---|---|---|---|---|
| 78 | 'Onayla ve yerel test komutlarını çalıştır' | self.run_button | Buton oluşturma | Bağlantı aşağıda |
| 53 | label + ' seç' | button | Buton oluşturma | Bağlantı aşağıda |
| 75 | title | button | Buton oluşturma | Bağlantı aşağıda |
| 79 | self.run_button.clicked | self.run_commands | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 54 | button.clicked | lambda _, k=key, f=filter_text: self.pick(k, f) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 72 | Test oturumu oluştur | self.prepare | Doğrudan Python / aşağıdaki yöntem | test_approved_pr_candidate.py, test_automatic_mode.py, test_automatic_mode_ui.py, test_automatic_signing.py, test_candidate_signing.py |
| 73 | Kayıtlı oturumu aç | self.open_session | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 74 | İmzalı kanıtı doğrula | self.check_evidence | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 76 | button.clicked | method | Doğrudan Python / aşağıdaki yöntem | test_audit_20261105.py, test_automatic_mode.py, test_automatic_mode_ui.py, test_common_evidence_dispatch.py, test_github_auto_source_ui.py |
| 165 | self.worker.completed | self.commands_completed | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 166 | self.worker.failed | self.commands_failed | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |
| 167 | self.worker.finished | lambda: self.run_button.setEnabled(True) | Doğrudan Python / aşağıdaki yöntem | Ayrı davranış testi eşlenmedi |

### Diyaloglar ve işlem yöntemleri

| Yöntem | Satır | Diyalog / gerçek işlem çağrıları |
|---|---|---|
| pick | 88 | QFileDialog.getOpenFileName |
| prepare | 102 | QFileDialog.getSaveFileName, QMessageBox.warning |
| open_session | 114 | QFileDialog.getOpenFileName, QMessageBox.warning |
| check_evidence | 129 | QMessageBox.warning, verify_session |
| run_commands | 144 | QFileDialog.getSaveFileName, QMessageBox.question, QMessageBox.warning |
| closeEvent | 186 | QMessageBox.warning |
