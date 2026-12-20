"""Interactive PySide6 Engineering Center panel wired to packpilot_core services.

Provides live UI controls for Smart Build Cache, 29-tool SDK Health Center,
Typed Project Dependency Graph, Secret Scan + CycloneDX/SPDX SBOM, and
10-category Test Center discovery & export.
"""
from __future__ import annotations

import json
from PySide6.QtCore import QObject, Slot
from pathlib import Path
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)
from packpilot_core.ui.background_workers import CallableTaskWorker


class EngineeringTaskController(QObject):
    """Keep engineering jobs and their UI completion on the Qt worker path."""
    def __init__(self, host, card, output, controls):
        super().__init__(card)
        self.host = host
        self.card = card
        self.output = output
        self.controls = controls
        self.pending = None

    def submit(self, task, render):
        if self.pending is not None:
            return
        for button in self.controls:
            button.setEnabled(False)
        self.output.setPlainText('İnceleniyor… Sonuç bekleniyor.')
        worker = CallableTaskWorker(task, parent=self.card)
        self.pending = (worker, render)
        worker.completed.connect(self._completed)
        worker.finished.connect(self._finished)
        self.host._engineering_task_worker = worker
        worker.start()

    @Slot(object, object, object)
    def _completed(self, _context, result, error):
        if self.pending is None:
            return
        _worker, render = self.pending
        try:
            if error is not None:
                raise error
            render(result)
        except Exception as exc:
            self.output.setPlainText(f'Mühendislik işlemi başarısız: {exc}')

    @Slot()
    def _finished(self):
        worker = self.sender()
        if self.pending is not None and self.pending[0] is worker:
            self.pending = None
            if getattr(self.host, '_engineering_task_worker', None) is worker:
                self.host._engineering_task_worker = None
            for button in self.controls:
                button.setEnabled(True)
        if worker is not None:
            worker.deleteLater()


def install_engineering_center(host, parent_layout, *, root_dir: Path, cache_dir: Path) -> QWidget:
    """Attach the interactive Engineering Center widget into Settings -> Tools."""
    card = QFrame()
    card.setObjectName('engineeringCenterPanel')
    layout = QVBoxLayout(card)
    layout.setContentsMargins(0, 10, 0, 0)
    layout.setSpacing(8)

    heading = QLabel('Mühendislik Merkezi · Önbellek, SDK Sağlığı/Seçimi, Bağımlılık Haritası, SBOM ve Testler')
    heading.setObjectName('releaseChooserHeading')
    heading.setWordWrap(True)
    layout.addWidget(heading)

    output = QPlainTextEdit()
    output.setObjectName('engineeringCenterOutput')
    output.setReadOnly(True)
    output.setMinimumHeight(140)
    output.setPlaceholderText('Seçilen aracın çıktısı, önbellek istatistikleri, bağımlılık haritası veya SBOM özeti burada görünür.')

    row1 = QHBoxLayout()
    btn_toolchain = QPushButton('SDK Sağlık Taraması')
    btn_toolchain.setObjectName('engineeringToolchainProbeBtn')
    btn_sdk_select = QPushButton('Proje SDK Seçimi…')
    btn_sdk_select.setObjectName('engineeringSdkSelectionBtn')
    btn_cache_stats = QPushButton('Önbellek Durumu')
    btn_cache_stats.setObjectName('engineeringCacheStatsBtn')
    cache_eco_combo = QComboBox()
    cache_eco_combo.setObjectName('engineeringCacheEcosystemCombo')
    cache_eco_combo.addItem('Tüm ekosistemler', None)
    from packpilot_core.services.build_cache import SUPPORTED_ECOSYSTEMS
    for eco in sorted(SUPPORTED_ECOSYSTEMS):
        cache_eco_combo.addItem(eco, eco)
    btn_cache_clear = QPushButton('Önbelleği Temizle')
    btn_cache_clear.setObjectName('engineeringCacheClearBtn')
    row1.addWidget(btn_toolchain)
    row1.addWidget(btn_sdk_select)
    row1.addWidget(btn_cache_stats)
    row1.addWidget(cache_eco_combo)
    row1.addWidget(btn_cache_clear)
    layout.addLayout(row1)
    target_row = QHBoxLayout()
    target_tool = QComboBox()
    target_tool.setObjectName('engineeringTargetToolCombo')
    for label, value in [('MSVC + Windows SDK', 'msvc'), ('Rust', 'rustc'), ('Go', 'go'), ('Python', 'python'),
                        ('Node.js', 'node'), ('.NET SDK', 'dotnet'), ('Java / JDK', 'javac'),
                        ('Maven', 'maven'), ('Gradle', 'gradle'), ('CMake', 'cmake'), ('Meson', 'meson'),
                        ('Flutter', 'flutter'), ('Dart', 'dart'), ('Inno Setup', 'iscc'),
                        ('NSIS', 'makensis'), ('WiX Toolset', 'wix')]:
        target_tool.addItem(label, value)
    target_arch = QComboBox()
    target_arch.setObjectName('engineeringTargetArchCombo')
    target_arch.addItems(['x64', 'x86', 'arm64'])
    btn_target_probe = QPushButton('Hedef Mimariyi Doğrula')
    btn_target_probe.setObjectName('engineeringTargetProbeBtn')
    target_row.addWidget(target_tool)
    target_row.addWidget(target_arch)
    target_row.addWidget(btn_target_probe)
    layout.addLayout(target_row)

    row2 = QHBoxLayout()
    btn_graph = QPushButton('Bağımlılık Haritası')
    btn_graph.setObjectName('engineeringDependencyGraphBtn')
    btn_security = QPushButton('Güvenlik & SBOM Tara')
    btn_security.setObjectName('engineeringSecuritySbomBtn')
    btn_tests = QPushButton('10 Kategori Test Keşfi')
    btn_tests.setObjectName('engineeringTestCategoriesBtn')
    row2.addWidget(btn_graph)
    row2.addWidget(btn_security)
    row2.addWidget(btn_tests)
    btn_cve = QPushButton('Çevrim İçi CVE Denetimi')
    btn_cve.setObjectName('engineeringCveAuditBtn')
    btn_sbom_export = QPushButton('SBOM Dışa Aktar')
    btn_sbom_export.setObjectName('engineeringSbomExportBtn')
    security_row = QHBoxLayout()
    security_row.addWidget(btn_cve)
    security_row.addWidget(btn_sbom_export)
    btn_job_sbom = QPushButton('İmzalı İş SBOM Kanıtı…')
    btn_job_sbom.setObjectName('engineeringJobSbomBtn')
    btn_authenticode = QPushButton('Authenticode Adayı Hazırla…')
    btn_authenticode.setObjectName('engineeringAuthenticodeCandidateBtn')
    security_row.addWidget(btn_authenticode)
    btn_rotation = QPushButton('Anahtar Rotasyonunu Onayla…')
    btn_rotation.setObjectName('engineeringKeyRotationBtn')
    security_row.addWidget(btn_rotation)
    layout.addLayout(row2)
    layout.addLayout(security_row)
    layout.addWidget(btn_job_sbom)
    dep_tree = QTreeWidget()
    dep_tree.setObjectName('engineeringDependencyTree')
    dep_tree.setHeaderLabels(['Bileşen', 'Rol', 'Teknoloji', 'Yol'])
    dep_tree.setMaximumHeight(160)
    dep_tree.hide()
    layout.addWidget(dep_tree)
    layout.addWidget(output)

    def _active_source() -> Path:
        ctx_fn = getattr(host, '_expert_profile_context', None)
        ctx = ctx_fn() if callable(ctx_fn) else ()
        if len(ctx) >= 3 and ctx[1] == 'computer' and ctx[2]:
            candidate = Path(str(ctx[2])).expanduser()
            if candidate.is_dir():
                return candidate
        return root_dir

    def toolchain_text():
        from packpilot_core.services.toolchain_center import probe_all_toolchains
        from packpilot_core.ui.presenters import format_toolchain_summary
        probes = probe_all_toolchains(run_health_check=True)
        lines = [format_toolchain_summary(probes), '']
        for p in probes:
            status = 'SAĞLIKLI' if (p.installed and p.healthy) else ('SORUNLU' if p.installed else 'EKSİK')
            ver = f' v{p.version}' if p.version else ''
            lines.append(f'[{status}] {p.tool}{ver} — {p.detail}')
        from packpilot_core.services.sdk_requirements import evaluate_requirements, load_selections
        needs = evaluate_requirements(_active_source(), selected_paths=load_selections())
        lines += ['', 'Proje SDK gereksinimleri:' if needs else 'Proje dosyalarında SDK gereksinimi bulunamadı (uyumluluk doğrulanmadı).']
        for n in needs:
            selected = (f' · seçilen {n.get("selected_version")} — {n.get("selected_path")}'
                        if n.get('selected_path') else '')
            requirement = f'≥ {n["required"]}'
            if n.get('exact_version'):
                requirement = f'== {n["exact_version"]}'
            elif n.get('maximum_exclusive'):
                requirement += f' ve < {n["maximum_exclusive"]}'
            lines.append(f'[{n["status"].upper()}] {n["tool"]} gerekli {requirement} ({n["source"]})'
                         f' · aday: {n.get("candidate_count", 0)}{selected} — {n["detail"]}')
        return '\n'.join(lines)

    def run_toolchain_probe():
        submit(toolchain_text, output.setPlainText)

    def load_sdk_selection_candidates():
        from packpilot_core.services.sdk_requirements import detect_requirements, installed_candidates, load_selections
        src = _active_source()
        requirements = detect_requirements(src)
        return {'source': str(src), 'requirements': requirements,
                'candidates': {tool: installed_candidates(tool) for tool in requirements},
                'selected': load_selections()}

    def render_sdk_selection_candidates(data):
        from packpilot_core.services.sdk_requirements import save_selections, compatible_candidates
        requirements = data.get('requirements') or {}
        if not requirements:
            output.setPlainText('Seçili projede sürüm gereksinimi bildiren SDK dosyası bulunamadı.')
            return
        selected = dict(data.get('selected') or {})
        summary = []
        for tool, requirement in sorted(requirements.items()):
            all_candidates = data.get('candidates', {}).get(tool, [])
            candidates = compatible_candidates(requirement['minimum'], all_candidates,
                maximum_exclusive=requirement.get('maximum_exclusive'), exact_version=requirement.get('exact_version'))
            if not candidates:
                summary.append(f'{tool}: beyan edilen sürüm aralığını karşılayan sağlıklı SDK adayı bulunamadı; derleme ön kontrolü engelleyecek.')
                selected.pop(tool, None)
                continue
            options = ['Otomatik — gereksinimi karşılayan en düşük sürüm']
            options.extend(f'{row["version"]} — {row["path"]}' for row in candidates)
            current_path = selected.get(tool)
            current = next((i + 1 for i, row in enumerate(candidates) if row['path'] == current_path), 0)
            choice, ok = QInputDialog.getItem(card, f'{tool} SDK seçimi',
                (f'{tool} için tam {requirement["exact_version"]}' if requirement.get('exact_version') else
                 f'{tool} için en az {requirement["minimum"]}'
                 + (f' ve {requirement["maximum_exclusive"]} sürümünden düşük' if requirement.get('maximum_exclusive') else ''))
                + ' gerekli. Birden fazla kurulum varsa seçebilirsin:',
                options, current, False)
            if not ok:
                output.setPlainText('SDK seçimi kullanıcı tarafından iptal edildi; kayıtlı seçimler değiştirilmedi.')
                return
            index = options.index(choice)
            if index == 0:
                selected.pop(tool, None)
                summary.append(f'{tool}: otomatik seçim')
            else:
                chosen = candidates[index - 1]
                selected[tool] = chosen['path']
                summary.append(f'{tool}: {chosen["version"]} — {chosen["path"]}')
        try:
            path = save_selections(selected)
        except (OSError, ValueError) as exc:
            output.setPlainText(f'SDK seçimi güvenli biçimde kaydedilemedi: {exc}')
            return
        output.setPlainText('Proje SDK seçimleri kaydedildi. Her derlemede seçilen yol yeniden bulunur ve sürümü tekrar doğrulanır.\n'
                            + str(path) + '\n' + '\n'.join(summary))

    def choose_project_sdks():
        submit(load_sdk_selection_candidates, render_sdk_selection_candidates)

    def run_target_probe():
        selected_tool, selected_arch = target_tool.currentData(), target_arch.currentText()
        def verify():
            from packpilot_core.services.toolchain_center import check_architecture_compatibility
            result = check_architecture_compatibility(selected_tool, selected_arch)
            return json.dumps(result, ensure_ascii=False, indent=2)
        submit(verify, output.setPlainText)

    def cache_stats_text():
        from packpilot_core.services.build_cache import SmartBuildCache
        cache = SmartBuildCache(cache_dir)
        st = cache.stats()
        used_mb = st['total_bytes'] / (1024 * 1024)
        quota_mb = st['max_bytes'] / (1024 * 1024)
        ecos = ', '.join(st['ecosystems']) or 'Yok'
        return (f'Akıllı Derleme Önbelleği: {cache.root}\n'
            f'Kayıt sayısı: {st["entry_count"]}\n'
            f'Kullanılan alan: {used_mb:.2f} MB / Kota: {quota_mb:.0f} MB\n'
            f'Ekosistemler: {ecos}')

    def show_cache_stats():
        submit(cache_stats_text, output.setPlainText)

    def clear_cache():
        selected_eco = cache_eco_combo.currentData()
        scope_label = f' ({selected_eco})' if selected_eco else ' (tüm ekosistemler)'
        if QMessageBox.question(card, 'Önbellek temizliği', f'Önbellek kayıtları silinsin mi{scope_label}?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        def clear_text():
            from packpilot_core.services.build_cache import SmartBuildCache
            removed = SmartBuildCache(cache_dir).clear(ecosystem=selected_eco)
            return f'Akıllı derleme önbelleği temizlendi{scope_label}: {removed} kayıt kaldırıldı.'
        submit(clear_text, output.setPlainText)

    def graph_data(src):
        from packpilot_core.services.dependency_graph import analyze_project_graph
        return analyze_project_graph(src)

    def render_graph(graph):
        from packpilot_core.ui.presenters import format_dependency_graph_preview
        dep_tree.clear()
        items_by_id = {}
        for node in graph.nodes:
            item = QTreeWidgetItem([node.name, node.role, node.technology, node.relative_path])
            items_by_id[node.node_id] = item
        attached = set()
        for edge in graph.edges:
            if edge.source_id in items_by_id and edge.target_id in items_by_id and edge.target_id not in attached:
                items_by_id[edge.source_id].addChild(items_by_id[edge.target_id])
                attached.add(edge.target_id)
        for nid, item in items_by_id.items():
            if nid not in attached:
                dep_tree.addTopLevelItem(item)
        dep_tree.expandAll()
        dep_tree.show()
        output.setPlainText(format_dependency_graph_preview(graph))

    def security_text(src):
        from packpilot_core.services.security_service import (
            generate_cyclonedx_sbom,
            generate_spdx_sbom,
            scan_secrets,
        )
        from packpilot_core.ui.presenters import format_security_summary
        report = scan_secrets(src, offline_mode=True)
        cdx = generate_cyclonedx_sbom(src, app_name=src.name, version='0.0.0')
        spdx = generate_spdx_sbom(src, app_name=src.name, version='0.0.0')
        lines = [
            f'Taranan kaynak: {src}',
            format_security_summary(report),
            f'CycloneDX 1.5 bileşen sayısı: {len(cdx["components"])}',
            f'SPDX 2.3 paket sayısı: {len(spdx["packages"])}',
        ]
        for finding in report.findings[:10]:
            lines.append(f'• [{finding.severity}] {finding.path}: {finding.message}')
        return '\n'.join(lines)

    def run_security_and_sbom():
        src = _active_source()
        submit(lambda: security_text(src), output.setPlainText)

    def show_dependency_graph():
        src = _active_source()
        submit(lambda: graph_data(src), render_graph)

    def cve_audit():
        src = _active_source()
        if QMessageBox.question(card, 'Çevrim içi CVE denetimi',
                f'{src}\nDesteklenen bağımlılık adları/sürümleri denetim servislerine gönderilebilir. Devam edilsin mi?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        job_path = None
        scan_source = src
        if QMessageBox.question(card, 'CVE kanıtını yönetilen işe kaydet',
                'Tarama sonucunu aynı bağımlılık girdilerine sahip yönetilen işe kaydetmek ister misin? '
                'Bu kayıt yayın izni vermez.', QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            selected_job = QFileDialog.getExistingDirectory(card, 'CVE kanıtının bağlanacağı yönetilen iş')
            if not selected_job:
                return
            try:
                from packpilot_core.services.security_policy import validate_cve_job_binding
                job_path, scan_source = validate_cve_job_binding(src, selected_job)
            except (OSError, ValueError, TypeError) as exc:
                QMessageBox.warning(card, 'CVE kanıtı kaydedilemedi', str(exc))
                return
        def scan():
            from packpilot_core.services.security_policy import (
                format_verdict, scan_and_record, scan_and_record_for_job)
            verdict = (scan_and_record_for_job(src, job_path, allow_network=True)
                       if job_path else scan_and_record(scan_source, allow_network=True))
            saved = '\nKanıt yönetilen işe kaydedildi; yayın kapısı ayrıca doğrular.' if job_path else ''
            return format_verdict(verdict) + saved
        submit(scan, output.setPlainText)

    def export_sbom():
        src = _active_source()
        filename, kind = QFileDialog.getSaveFileName(card, 'Statik SBOM kaydet',
            str(Path.home() / 'packpilot-sbom.cdx.json'), 'CycloneDX JSON (*.json);;SPDX JSON (*.json)')
        if not filename:
            return
        def save():
            from packpilot_core.services.security_service import generate_cyclonedx_sbom, generate_spdx_sbom
            from packpilot_core.storage import atomic_write_json
            generator = generate_spdx_sbom if kind.startswith('SPDX') else generate_cyclonedx_sbom
            data = generator(src, app_name=src.name, version='NOASSERTION')
            atomic_write_json(filename, data, max_bytes=32 * 1024 * 1024)
            return f'Statik bağımlılık envanteri kaydedildi: {filename}\nKurulu runtime envanteri veya CVE kabul kanıtı değildir.'
        submit(save, output.setPlainText)

    def export_job_sbom():
        job = QFileDialog.getExistingDirectory(card, 'Doğrulanmış yönetilen iş klasörü')
        if not job:
            return
        key, _ = QFileDialog.getOpenFileName(card, 'Bağımsız güvenilir yayın açık anahtarı', '', 'Açık anahtar (*.pub *.pem)')
        if not key:
            return
        filename, kind = QFileDialog.getSaveFileName(card, 'İmzalı Setup SBOM kanıtını kaydet',
            str(Path.home() / 'packpilot-job-sbom.json'), 'CycloneDX kanıtı (*.json);;SPDX kanıtı (*.json)')
        if not filename:
            return
        def save():
            from common_release_job import export_verified_job_sbom
            result = export_verified_job_sbom(job, key, filename, kind='spdx' if kind.startswith('SPDX') else 'cyclonedx')
            return f"SBOM kanıtı: {result['path']}\nSetup SHA-256: {result['artifact_sha256']}\nKurulu uygulama runtime kabulü veya yayın onayı değildir."
        submit(save, output.setPlainText)

    def prepare_authenticode():
        import os
        if os.name != 'nt':
            QMessageBox.warning(card, 'Authenticode', 'Bu işlem Windows ve Windows SDK SignTool gerektirir.')
            return
        from packpilot_core.services.authenticode_candidate import enumerate_code_signing_certificates
        try:
            certificates = enumerate_code_signing_certificates()
        except Exception as exc:
            QMessageBox.warning(card, 'Authenticode', f'Sertifika deposu denetlenemedi: {exc}')
            return
        if not certificates:
            QMessageBox.information(card, 'Authenticode isteğe bağlı',
                'Geçerli, özel anahtarlı bir Code Signing sertifikası bulunamadı. '
                'Authenticode isteğe bağlıdır; normal Ed25519/SHA-256 akışı etkilenmez.')
            return
        source, _ = QFileDialog.getOpenFileName(card, 'İmzalanacak özgün EXE/DLL', '', 'Windows dosyaları (*.exe *.dll)')
        if not source:
            return
        from packpilot_core.services.authenticode_candidate import discover_signtool_candidates
        discovered = discover_signtool_candidates()
        tool, _ = QFileDialog.getOpenFileName(
            card, 'Güvenilir Windows SDK SignTool seçin',
            str(discovered[0]) if discovered else '', 'SignTool (signtool.exe)')
        if not tool:
            return
        choices = [f"{item['store']} · {item['subject']} · {item['thumbprint']} · {item['not_after']}" for item in certificates]
        choice, ok = QInputDialog.getItem(card, 'Sertifika seçimi',
            'Özel anahtarlı, geçerli Code Signing sertifikası:', choices, 0, False)
        if not ok:
            return
        certificate = certificates[choices.index(choice)]
        thumbprint = certificate['thumbprint']
        certificate_store = certificate['store']
        src = Path(source)
        dest, _ = QFileDialog.getSaveFileName(card, 'Yeni imzalı aday (özgün dosya korunur)',
            str(src.with_name(src.stem + '-authenticode' + src.suffix)), 'Windows dosyaları (*' + src.suffix + ')')
        if not dest:
            return
        if QMessageBox.question(card, 'Authenticode onayı',
                'Seçilen sertifika kullanılacak ve çevrim içi zaman damgası istenecektir. '
                'Özgün paket değiştirilmez. Yeni aday Ed25519/yayın yetkisi kazanmaz; yeniden doğrulanmalıdır. Devam edilsin mi?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        def sign():
            from packpilot_core.services.authenticode_candidate import prepare_authenticode_candidate
            result = prepare_authenticode_candidate(source=source, destination=dest, signtool=tool,
                certificate_thumbprint=thumbprint.strip(), certificate_store=certificate_store, confirmed=True)
            return 'Authenticode adayı hazırlandı (yayına hazır değildir).\n' + json.dumps(result, ensure_ascii=False, indent=2)
        submit(sign, output.setPlainText)

    def approve_rotation():
        policy_file, _ = QFileDialog.getOpenFileName(card, 'Kurulu güncelleme güven politikası', str(root_dir), 'update-policy.json (*.json)')
        if not policy_file:
            return
        document_file, _ = QFileDialog.getOpenFileName(card, 'İmzalı anahtar rotasyon belgesi', '', 'JSON (*.json)')
        if not document_file:
            return
        version, ok = QInputDialog.getText(card, 'Kurulu sürüm', 'Kurulu PackPilot sürümü (köprü sürümüyle aynı olmalı):')
        if not ok:
            return
        from packpilot_core.services import key_rotation_service as rotation
        try:
            document = rotation.load_document(document_file)
            info = rotation.preview(policy_file, document, installed_version=version.strip())
        except Exception as exc:
            output.setPlainText(f'Anahtar rotasyonu reddedildi: {exc}')
            return
        if QMessageBox.question(card, 'Anahtar rotasyonu onayı',
                rotation.format_preview(info) + '\n\nEski güvenilir anahtar yeni anahtarı imzaladı. Bu güven geçişi geri alınamaz. Onaylıyor musunuz?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        def apply_it():
            rotation.apply(policy_file, document, installed_version=version.strip(), approved=True)
            return 'Anahtar rotasyonu uygulandı.\n' + rotation.format_preview(info)
        submit(apply_it, output.setPlainText)

    def test_categories_text():
        from packpilot_core.services.test_center_service import TEST_CATEGORIES, discover_categorized_tests
        grouped = discover_categorized_tests(root_dir)
        lines = ['Test Merkezi · 10 Kategori Envanteri:']
        total = 0
        for code, title in TEST_CATEGORIES:
            cnt = len(grouped.get(code, ()))
            total += cnt
            lines.append(f'• {title} ({code}): {cnt} dosya')
        lines.append(f'\nToplam keşfedilen test modülü: {total}')
        return '\n'.join(lines)

    def show_test_categories():
        submit(test_categories_text, output.setPlainText)

    controls = (btn_toolchain, btn_sdk_select, btn_cache_stats, btn_cache_clear, btn_graph, btn_security, btn_tests, btn_cve, btn_sbom_export, btn_job_sbom, btn_authenticode, btn_rotation, btn_target_probe)
    task_controller = EngineeringTaskController(host, card, output, controls)

    def submit(fn, render):
        task_controller.submit(fn, render)
    btn_toolchain.clicked.connect(run_toolchain_probe)
    btn_sdk_select.clicked.connect(choose_project_sdks)
    btn_cache_stats.clicked.connect(show_cache_stats)
    btn_cache_clear.clicked.connect(clear_cache)
    btn_graph.clicked.connect(show_dependency_graph)
    btn_security.clicked.connect(run_security_and_sbom)
    btn_tests.clicked.connect(show_test_categories)
    btn_cve.clicked.connect(cve_audit)
    btn_sbom_export.clicked.connect(export_sbom)
    btn_job_sbom.clicked.connect(export_job_sbom)
    btn_authenticode.clicked.connect(prepare_authenticode)
    btn_rotation.clicked.connect(approve_rotation)
    btn_target_probe.clicked.connect(run_target_probe)

    host.engineering_center_panel = card
    host.engineering_center_output = output
    host.engineering_dependency_tree = dep_tree
    host.engineering_cache_ecosystem_combo = cache_eco_combo
    host.engineering_center_show_cache = show_cache_stats
    host.engineering_center_show_graph = show_dependency_graph
    host.engineering_center_run_security = run_security_and_sbom
    host.engineering_center_show_tests = show_test_categories
    parent_layout.addWidget(card)
    return card
