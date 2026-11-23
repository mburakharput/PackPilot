"""Construct expert-stage source, PR, signing, and release actions.

UI-only extraction. Authorization, evidence checks, and remote write operations
continue to be owned by MainWindow and its existing workflow modules.
"""
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy


def initialize_expert_stage_controls(self, source_form, build_form,
                                     runner_buttons, github_buttons,
                                     register, generate, signing_row):
        self._add_stage(self.sidebar_layout, '1  ·  Hazırlık ve gerekli araçlar',
                        [], expanded=True)
        source_form.addWidget(self._source_section_title('KAYNAK İŞLEMLERİ'))
        source_actions = QGridLayout()
        source_actions.setHorizontalSpacing(10)
        source_actions.setVerticalSpacing(8)
        for index, action in enumerate((self.sync_button, self.go)):
            action.setObjectName('actionButton' if index == 0 else 'secondaryButton')
            action.setMinimumWidth(0)
            action.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            source_actions.addWidget(action, 0, index)
        source_actions.setColumnStretch(0, 1)
        source_actions.setColumnStretch(1, 1)
        self._responsive_grids.append((source_actions, [self.sync_button, self.go]))
        source_form.addLayout(source_actions)
        source_form.addWidget(self._source_section_title('PULL REQUEST · İNCELEME VE BİRLEŞTİRME'))
        self.pr_review_button = QPushButton('GitHub değişikliklerini incele')
        self.pr_review_button.setObjectName('secondaryButton')
        self.pr_review_button.clicked.connect(self._review_github_pr)
        self.pr_merge_button = QPushButton('Değişiklikleri onayla ve birleştir')
        self.pr_merge_button.setObjectName('secondaryButton')
        self.pr_merge_button.setToolTip('Taslak, başarısız veya bekleyen CI durumunda birleştirme engellenir; yayın yapmaz.')
        self.pr_merge_button.clicked.connect(self._merge_github_pr)
        review_grid = QGridLayout()
        review_grid.setHorizontalSpacing(10)
        review_grid.setVerticalSpacing(8)
        review_grid.setColumnStretch(0, 1)
        review_grid.setColumnStretch(1, 1)
        for index, button in enumerate((self.pr_review_button, self.pr_merge_button)):
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            review_grid.addWidget(button, 0, index)
        self.pr_merge_candidate_button = QPushButton('Birleşen dosyalardan test paketi hazırla')
        self.pr_merge_candidate_button.setObjectName('secondaryButton')
        self.pr_merge_candidate_button.setToolTip('CI başarılı ve taslak olmayan PR; onaylı birleştirme sonrası güncel main kaynağından testli aday hazırlar. Yayın yapmaz.')
        self.pr_merge_candidate_button.clicked.connect(self._merge_pr_and_prepare_candidate)
        self.pr_merge_candidate_button.setMinimumWidth(0)
        review_grid.addWidget(self.pr_merge_candidate_button, 1, 0, 1, 2)
        source_form.addLayout(review_grid)
        self.local_pr_review_button = QPushButton('Gönderilecek değişiklikleri incele')
        self.local_pr_review_button.setObjectName('secondaryButton')
        self.local_pr_review_button.clicked.connect(lambda: self._local_to_github_pr(False))
        self.local_pr_upload_button = QPushButton('GitHub’da değişiklik taslağı aç…')
        self.local_pr_upload_button.setObjectName('secondaryButton')
        self.local_pr_upload_button.clicked.connect(lambda: self._local_to_github_pr(True))
        local_pr_row = QHBoxLayout()
        local_pr_row.setSpacing(10)
        for button in (self.local_pr_review_button, self.local_pr_upload_button):
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            local_pr_row.addWidget(button, 1)
        source_form.addLayout(local_pr_row)
        self.local_delivery_button = QPushButton('Paketi hazırla ve GitHub taslağına yükle…')
        self.local_delivery_button.clicked.connect(self._prepare_local_draft)
        source_form.addWidget(self.local_delivery_button)
        self.local_delivery_retry = QPushButton('Yüklemeyi tekrar dene…')
        self.local_delivery_retry.clicked.connect(self._retry_local_draft)
        source_form.addWidget(self.local_delivery_retry)
        self.local_cleanup_button = QPushButton('Geçici proje kopyasını temizle…')
        self.local_cleanup_button.clicked.connect(self._cleanup_local_candidate)
        source_form.addWidget(self.local_cleanup_button)
        self._add_stage(self.sidebar_layout, '2  ·  Kaynak kodu ve sürüm kontrolü',
                        [], extra=source_form)
        self._add_stage(self.sidebar_layout, '3  ·  GitHub Runner kurulumu', [])
        self._add_stage(self.sidebar_layout, '4  ·  Derleme ve test paketleme',
                        [self.automate, *runner_buttons, *github_buttons[:3]], extra=build_form)
        self.local_package_review = QPushButton('Paketi ve test sonuçlarını incele')
        self.local_package_review.clicked.connect(self._open_local_package_review)
        self.local_extension_verify = QPushButton('Son Yerel Eklenti ZIP’ini Doğrula')
        self.local_extension_verify.clicked.connect(self._verify_local_extension)
        self._add_stage(self.sidebar_layout, '5  ·  Artifact ve test kanıtlarını doğrulama',
                        [self.artifact_select_button, self.artifact_auto_button,
                         self.artifact_import_button, self.artifact_local_zip_button, self.actions_setup_review_button, self.review_link_button, self.evidence_status_button, self.evidence_next_button, self.evidence_go_button, self.artifact_download_button, self.artifact_check_button,
                         self.evidence_review_button, self.candidate_review_button,
                         self.candidate_bridge_button, self.local_extension_verify, self.local_package_review])
        self._add_stage(self.sidebar_layout, '6  ·  İmza anahtarları ve güvenli imzalama',
                        [register, generate, self.sign_button,
                         self.candidate_sign_button], extra=signing_row)
        self.local_binary_patch_exe_button = QPushButton('İmzalı Yama EXE Üret…')
        self.local_binary_patch_exe_button.setObjectName('secondaryButton')
        self.local_binary_patch_exe_button.setToolTip(
            'Yalnızca PackPilot için imzalı yerel doğrulama EXE üretir; kurulum veya yayın yapmaz.')
        self.local_binary_patch_exe_button.clicked.connect(self._build_local_binary_patch_exe)
        self.release_notice = QLabel('Yayın yalnızca doğrulanmış, yönetilen iş klasörü üzerinden yapılır. Test ve Ed25519 kanıtları zorunludur.')
        self.release_notice.setWordWrap(True)
        self.release_notice.setObjectName('subtitle')
        self.full_draft_button = QPushButton('Test et, imzala ve GitHub taslağı aç')
        self.full_draft_button.setToolTip('Yeni GitHub main kaynaklarından taslak ve uzak doğrulama; resmî yayın veya PR birleştirme YOK')
        self.full_draft_button.clicked.connect(self._prepare_full_draft)
        self.candidate_pipeline_button = QPushButton('GitHub dosyalarından test paketi hazırla')
        self.candidate_pipeline_button.clicked.connect(self._prepare_managed_candidate)
        self.candidate_pipeline_button.setToolTip('Onaylı yerel iş: kaynak, test ve kurulum adayı; imza veya GitHub yayını yapmaz')
        self.managed_sign_button = QPushButton('Test edilmiş paketi imzala')
        self.managed_sign_button.clicked.connect(self._sign_managed_candidate)
        self.bridge_sign_button = QPushButton('Geçiş Anahtarıyla İmzala…')
        self.bridge_sign_button.clicked.connect(self._sign_mizansen_bridge)
        self.bridge_sign_button.setToolTip('Kalıcı anahtarı değiştirmez. Şu an yalnızca köprü güven politikası doğrulanmış projeler desteklenir; yayın yapmaz.')
        self.draft_pipeline_button = QPushButton('İmzala ve GitHub taslağını doğrula')
        self.draft_pipeline_button.clicked.connect(self._sign_and_prepare_draft)
        self.draft_pipeline_button.setToolTip('Yalnızca onaylı GitHub taslağı oluşturur; resmî yayını başlatmaz')
        self.release_inspect_button = QPushButton('Yayın hazırlığını kontrol et')
        self.release_inspect_button.setToolTip('Bu işlem paket çıktı klasörünü değil, Jobs/job-... olarak oluşturulmuş yönetilen yayın işini denetler')
        self.release_inspect_button.clicked.connect(self._inspect_release_job)
        self.release_draft_button = QPushButton('GitHub yayın taslağı oluştur')
        self.release_draft_button.clicked.connect(self._create_release_draft)
        self.release_verify_button = QPushButton('GitHub’daki taslağı doğrula')
        self.release_verify_button.clicked.connect(self._verify_release_draft)
        self.release_publish_button = QPushButton('Yayını onayla')
        self.release_publish_button.clicked.connect(self._publish_release_job)
        self._add_stage(self.sidebar_layout, '7  ·  Yayın öncesi son kontrol',
                        [self.full_draft_button, self.candidate_pipeline_button, self.draft_pipeline_button, self.managed_sign_button, self.bridge_sign_button, self.release_inspect_button, self.release_draft_button,
                         self.release_verify_button, self.release_publish_button],
                        extra=self._notice_layout())
        self.sidebar_layout.addStretch(1)
