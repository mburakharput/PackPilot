"""One place to review a Setup, configure the required inputs and approve the next step."""
from project_registry import registry_path
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QEventLoop
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QProgressDialog)


def ask_publication_approval(host, update_approval):
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    from common_release_final import first_release_approval

    from workflow_substep_journal import publication_choice
    publication_choice(host, 'İşlem bekleniyor', 'İlk yayın veya güncelleme seçimi bekleniyor')
    choice = QMessageBox(host)
    choice.setWindowTitle('Yayın türü')
    choice.setText('Bu uygulamayı ilk kez mi yayımlıyorsun?')
    first = choice.addButton('İlk yayın', QMessageBox.ActionRole)
    update = choice.addButton('Mevcut sürümün güncellemesi', QMessageBox.ActionRole)
    cancel = choice.addButton('Vazgeç', QMessageBox.RejectRole)
    choice.setDefaultButton(cancel)
    choice.setEscapeButton(cancel)
    choice.exec()
    selected = choice.clickedButton()
    if selected not in (first, update):
        publication_choice(host, 'Durduruldu', 'Yayın türü seçilmedi')
        return None, False
    first_release = selected is first
    publication_choice(host, 'Tamamlandı', 'İlk yayın' if first_release else 'Güncelleme')
    expected = first_release_approval(update_approval) if first_release else update_approval
    description = ('GitHub geçmişinde bu uygulamanın yayımlanmış sürümü olmamalı.' if first_release
                   else 'Önceki kararlı sürümün imzası kontrol edilecek.')
    publication_choice(host, 'İşlem bekleniyor', 'Son yayın onayı bekleniyor', key='approval')
    typed, ok = QInputDialog.getText(host, 'Son yayın onayı',
        description + '\n\nYayımlamak için bu onayı aynen gir:\n' + expected)
    if not ok or typed != expected:
        publication_choice(host, 'İşlem bekleniyor', 'Son yayın onayı verilmedi', key='approval')
        return None, False
    publication_choice(host, 'Tamamlandı', 'Son yayın onayı açıkça verildi', key='approval')
    return typed, first_release


class ReleasePreparationDialog(QDialog):
    def __init__(self, host, package, context, *, key_registered, draft_verified):
        super().__init__(host)
        self.setWindowTitle('Yayın hazırlığı')
        self.resize(680, 340)
        self.action = None
        self.fields = {}
        layout = QVBoxLayout(self)
        summary = QFormLayout()
        summary.addRow('Paket', self.label(package['artifact'].name))
        summary.addRow('Dosya bütünlüğü', self.label('SHA-256 paket kaydıyla eşleşiyor'))
        summary.addRow('Proje testleri', self.label('Paket kaydında başarılı' if package['tested'] else 'Başarı kaydı bulunamadı'))
        target = package['destination']
        if target:
            summary.addRow('GitHub hedefi', self.label(f'{target.release_repository} · {target.tag}'))
        layout.addLayout(summary)
        controls = QDialogButtonBox(QDialogButtonBox.Close)
        controls.button(QDialogButtonBox.Close).setText('Kapat')
        controls.rejected.connect(self.reject)
        if context.get('published'):
            layout.addWidget(self.label('Bu işin GitHub yayını tamamlandı ve dosyaları doğrulandı.'))
        elif package.get('universal_available') and (package.get('managed_job') or package['problem'] or context.get('profile')):
            fields = QFormLayout()
            if not package.get('managed_job'):
                layout.addWidget(self.label('Eksik kanıt: Bu EXE’ye bağlı kaynak, yürütülmüş test ve derleme işi bulunamadı.'))
            else:
                trust_ready = bool(context.get('profile') and context.get('key'))
                fields.addRow('Yayın güveni', self.label(
                    'Kayıtlı profil ve açık anahtar kullanılacak' if trust_ready
                    else 'Bu uygulamanın yayın güven kaydı PackPilot’a eklenmeli.'))
                if trust_ready and context.get('universal_approval'):
                    fields.addRow('Windows testi', self.label(
                        'İmzalı kanıt seçili' if has_windows_test(context)
                        else 'Kanıt gerekli. Son adımda açık onayla atlanabilir.'))
                    self.add_action(controls, 'Bağımsız Windows testini çalıştır', 'windows-test')
                    if context.get('automatic_publication'):
                        fields.addRow(self.label('Yayımlama seçimi GitHub taslağını herkese açar.'))
                        self.add_action(controls, 'İlk sürümü yayımla', 'automatic-first-release')
                        self.add_action(controls, 'Güncellemeyi yayımla', 'automatic-update')
                        controls.button(QDialogButtonBox.Close).setDefault(True)
                    else:
                        fields.addRow(self.label('Son onayda ilk yayın veya güncelleme seçilir.'))
                        self.add_action(controls, 'Son yayın onayına geç', 'universal-publish')
                elif trust_ready and key_registered:
                    self.add_action(controls, 'İmzala ve taslağı doğrula', 'universal-draft')
                    self.add_action(controls, 'Başka imza anahtarı seç', 'provision-release')
                elif trust_ready:
                    self.add_action(controls, 'Mevcut imza anahtarını seç', 'provision-release')
                elif not context.get('profile') and not context.get('key'):
                    self.add_action(controls,
                                    'Yayın güvenini doğrula' if key_registered else 'İmza anahtarı seç',
                                    'provision-release')
            layout.addLayout(fields)
        elif package['problem']:
            layout.addWidget(self.label(package['problem']))
            layout.addWidget(self.label('Bu paket kurulabilir bir yerel çıktı olarak kullanılabilir.'))
        else:
            fields = QFormLayout()
            if not draft_verified:
                layout.addWidget(self.label(
                    'Aynı Setup’a ait doğrulanmış iş varsa yeniden kullanılır. İş kaydı bulunamazsa '
                    'seçilen kaynak paketle karşılaştırılır ve yayın için yeni bir Setup derlenir.'))
                self.add_picker(fields, 'source', 'Kaynak (yeniden derleme gerekirse)', context.get('source', ''),
                                'Kaynak arşivi (*.zip *.7z *.rar);;Tüm dosyalar (*)', allow_folder=True)
            if not context.get('key'):
                layout.addWidget(self.label('Bu uygulama için kayıtlı yayın açık anahtarı bulunamadı.'))
                if package.get('managed_job') and not context.get('profile'):
                    self.add_action(controls,
                                    'İlk yayın güvenini kur' if key_registered else 'Anahtar oluştur',
                                    'provision-release')
            elif draft_verified:
                layout.addWidget(self.label('GitHub taslağındaki dosyalar doğrulandı. Windows test kanıtı aşağıdaki yayın Setup’ına ait olmalı.'))
                setup = self.label(context['draft_artifact'])
                setup.setTextInteractionFlags(Qt.TextSelectableByMouse)
                fields.addRow('Yayın Setup’ı', setup)
                folder = QPushButton('Yayın Setup’ının klasörünü aç')
                folder.clicked.connect(lambda: host._open_output(Path(context['draft_artifact']).parent))
                fields.addRow('', folder)
                fields.addRow(self.label('Son onayda ilk yayın veya güncelleme seçilir.'))
                self.add_action(controls, 'Bağımsız Windows testini çalıştır', 'windows-test')
                self.add_action(controls, 'Son yayın onayına geç', 'publish')
            elif key_registered:
                self.add_action(controls, 'İmzala ve taslağı doğrula', 'draft')
            else:
                layout.addWidget(self.label('Bu uygulama için Ed25519 imza anahtarı kayıtlı değil.'))
                self.add_action(controls, 'Mevcut imza anahtarını tanıt', 'register')
            layout.addLayout(fields)
        layout.addWidget(controls)

    @staticmethod
    def label(text):
        label = QLabel(str(text))
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        return label

    def add_action(self, controls, label, action):
        button = controls.addButton(label, QDialogButtonBox.ActionRole)
        button.clicked.connect(lambda: self.choose(action))

    def choose(self, action):
        self.action = action
        self.accept()

    def add_picker(self, layout, key, label, value, filter_text, *, allow_folder=False):
        field = QLineEdit(value)
        field.setAccessibleName(label)
        self.fields[key] = field
        row = QHBoxLayout()
        row.addWidget(field, 1)

        def pick(folder=False):
            home = str(Path(field.text()).parent) if field.text() else str(Path.home())
            value = (QFileDialog.getExistingDirectory(self, label, home) if folder else
                     QFileDialog.getOpenFileName(self, label, home, filter_text)[0])
            if value:
                field.setText(value)

        browse = QPushButton('Dosya seç')
        browse.clicked.connect(lambda: pick())
        row.addWidget(browse)
        if allow_folder:
            folder = QPushButton('Klasör seç')
            folder.clicked.connect(lambda: pick(True))
            row.addWidget(folder)
        layout.addRow(label, row)

    def values(self):
        return {key: field.text().strip() for key, field in self.fields.items()}
class SetupReviewWorker(QThread):
    def __init__(self, task, parent):
        super().__init__(parent)
        self.task = task
        self.result = None
        self.error = None

    def run(self):
        try:
            self.result = self.task()
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.error = exc


def inspect_in_background(host, task, message='Setup ve paket kaydı doğrulanıyor…'):
    progress = QProgressDialog(message, '', 0, 0, host)
    progress.setWindowModality(Qt.WindowModal)
    progress.setCancelButton(None)
    progress.setMinimumDuration(0)
    worker = SetupReviewWorker(task, progress)
    begin = getattr(host, '_begin_release_read', None)
    tracked = begin is not None and begin(worker, message)
    loop = QEventLoop()
    worker.finished.connect(loop.quit)
    progress.show()
    worker.start()
    loop.exec()
    progress.close()
    if tracked:
        host._end_release_read(worker, str(worker.error) if worker.error else '')
    if worker.error:
        raise worker.error
    return worker.result


def resolve_release_trust(root, config, app, *, settings=None):
    import re

    if not app or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,79}', app):
        return {'profile': '', 'key': ''}
    # Application trust is user-owned; never privilege keys bundled with PackPilot.
    saved = config.get('release_trust_files', {}).get(app, {})
    if isinstance(saved, dict):
        profile, key = saved.get('profile'), saved.get('key')
        if (isinstance(profile, str) and isinstance(key, str) and profile and key
                and Path(profile).is_file() and Path(key).is_file()):
            return {'profile': profile, 'key': key}
    if settings is not None:
        local = Path(settings).parent / '.package-pilotage' / 'release-trust' / app
        profile, key = local / 'release-profile.json', local / 'publisher-public.pem'
        if profile.is_file() and key.is_file():
            return {'profile': str(profile), 'key': str(key)}
    return {'profile': '', 'key': ''}


class ReleaseKeySelectionError(ValueError):
    """A different private key file can resolve this failure."""


def inspect_release_key(path):
    from signing_manager import SigningError, inspect_key

    try:
        return inspect_key(path)
    except SigningError as exc:
        raise ReleaseKeySelectionError(str(exc)) from exc


def provision_release_trust(root, settings, package, *, key_directory=None, private_key=None, api=None):
    from automatic_signing import PINNED_UPDATE_PUBLIC_KEYS
    from common_release_layout import layout
    from local_source_prepare import _path_has_link_component
    from recovery_storage import write
    from release_version_guard import require_first_release
    from signing_manager import enroll_key, inspect_key, key_status
    from signing_onboarding import provision_missing_key
    from universal_release import load_profile, package_evidence, trusted_public

    checked, receipt, _, job = package_evidence(package['artifact'])
    if any(checked[field] != package[field] for field in ('app', 'version', 'sha256', 'destination')):
        raise ValueError('Onaylanan paket veya yayın hedefi değişti.')
    app, version, target = checked['app'], checked['version'], checked['destination']
    from project_registry import load as load_projects
    registered = next((item for item in load_projects(registry_path())
                       if item['id'] == app and item['enabled']), None)
    product = registered['name'] if registered else app
    embedded_pin = ''
    if checked.get('updater_contract') == 'packpilot':
        from secure_update import load_policy
        policy, _ = load_policy(job / 'source' / 'update-policy.json')
        from release_policy_compatibility import require_compatible
        from release_center_profiles import configured_mapping
        mapping = configured_mapping(Path.home() / '.package-pilotage' / 'release-center.json')
        require_compatible(policy, target.release_repository,
                           target_repository_id=mapping.get('default_repository_id'))
        product, embedded_pin = policy['app'], policy['key_sha256']
    import re
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,79}', app):
        raise ValueError('Geçersiz yayın uygulaması kimliği.')
    existing = resolve_release_trust(root, {}, app, settings=settings)
    if app in PINNED_UPDATE_PUBLIC_KEYS or any(existing.values()):
        raise ValueError('Bu uygulama için mevcut yayın anahtarı kullanılmalı.')
    folder = Path(settings).parent / '.package-pilotage' / 'release-trust' / app
    profile = folder / 'release-profile.json'
    public = folder / 'publisher-public.pem'
    if _path_has_link_component(profile) or _path_has_link_component(public):
        raise ValueError('Yayın güven kaydı yolu bağlantı içeriyor.')
    if profile.exists() or public.exists():
        raise ValueError('Bu uygulamanın yerel yayın güven kaydı zaten var.')

    app_id = receipt['delivery'].get('app_id')
    if not app_id:
        raise ValueError('Kalıcı Setup uygulama kimliği gerekli.')
    if not embedded_pin:
        require_first_release(app, repository=target.release_repository, manifest_app=product,
                              **({'api': api} if api is not None else {}))
    record = key_status(settings, app)
    if private_key:
        key = inspect_release_key(private_key)
        if embedded_pin and key['fingerprint'] != embedded_pin:
            raise ReleaseKeySelectionError('Seçilen özel anahtar PackPilot güncelleyicisinin açık anahtarıyla eşleşmiyor.')
        if record and record['fingerprint'] != key['fingerprint']:
            raise ReleaseKeySelectionError('Seçilen özel anahtar kayıtlı uygulama anahtarıyla eşleşmiyor.')
        record = enroll_key(settings, app, private_key, key['fingerprint'])
    if embedded_pin:
        from universal_existing_package_review import verified_signing_key
        verified_signing_key(settings, app, embedded_pin)
    else:
        record, _ = provision_missing_key(settings, app, key_directory=key_directory)
    manifest_stem = product if re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', product) else app
    entry = {'app_id': app_id, 'repository': target.release_repository,
             'release_tag': layout(app, '0.0.0').tag[:-5] + '{version}',
             'manifest_app': product, 'manifest_name_pattern': manifest_stem + '-{version}-manifest.json',
             'trusted_fingerprint': record['fingerprint']}
    folder.mkdir(parents=True, exist_ok=True)
    with public.open('xb') as stream:
        stream.write(inspect_key(record['path'])['public_pem'])
    try:
        write(profile, {'schema': 1, 'applications': {app: entry}}, exclusive=True)
    except OSError:
        public.unlink(missing_ok=True)
        raise
    trusted_public(public, entry['trusted_fingerprint'])
    load_profile(profile, app, version, destination=target,
                 delivery=receipt['delivery'], setup_name=checked['artifact'].name)
    return {'profile': str(profile), 'key': str(public)}


def provision_and_start_draft(host, root, settings, package, context, *, after_build=False):
    from PySide6.QtWidgets import QMessageBox
    from automatic_signing import PINNED_UPDATE_PUBLIC_KEYS
    from signing_key_directory import key_directory
    from signing_manager import key_status, SigningError

    record = key_status(settings, package['app'])
    target = package['destination']
    ready = bool(context.get('profile') and context.get('key'))
    title = 'Derleme başarılı · Yayın imzası gerekli' if after_build else 'Yayın imzası gerekli'
    message = (f'{package["artifact"].name}\n{target.release_repository} · {target.tag}\n\n'
               'Anahtar doğrulandıktan sonra aynı Setup ve imzalı manifest GitHub taslağına yüklenecek.')
    existing_policy = package['app'] == 'packpilot' or package['app'] in PINNED_UPDATE_PUBLIC_KEYS
    if existing_policy:
        message += '\n\nUygulamanın güncelleyicisine ait mevcut özel anahtarı seçin.'
    allow_create = not record and not ready and not context.get('key') and not existing_policy
    default = key_directory(settings)
    start = str(default if default.is_dir() else default.parent)
    # An independently pinned key can be recovered from Developer Profile's
    # central key directory before prompting the user to browse for it.
    if ready:
        try:
            from recovery_storage import read
            from universal_release import load_profile
            from signing_key_directory import find_matching_key
            from signing_manager import enroll_key
            profile = load_profile(context['profile'], package['app'], package['version'],
                destination=target, delivery=read(package['receipt'])['delivery'],
                setup_name=package['artifact'].name)
            pin = profile['trusted_fingerprint']
            from universal_existing_package_review import verified_signing_key
            try:
                verified_signing_key(settings, package['app'], pin)
            except SigningError:
                private = find_matching_key(settings, package['app'], pin)
                if private:
                    enroll_key(settings, package['app'], private, pin)
                    record = key_status(settings, package['app'])
            else:
                record = key_status(settings, package['app'])
            if record:
                return start_universal(host, root, settings, package, context,
                    'universal-draft', after_build=after_build)
        except (SigningError, ValueError, OSError, KeyError) as exc:
            host._append_detailed_log('Ed25519 otomatik anahtar kontrolü: ' + str(exc))
    action = choose_signing_action(host, title, message +
        '\n\nKayıtlı klasörde uygun anahtar bulunamadıysa mevcut anahtarınızı seçin.',
        bool(record), allow_create)
    if not action:
        return False
    folder = private = None
    if action == 'create':
        folder = QFileDialog.getExistingDirectory(
            host, 'Özel ve açık imza anahtarlarının kaydedileceği klasörü seç', start)
        if not folder:
            return False
    elif action == 'select':
        private, _ = QFileDialog.getOpenFileName(host, 'Ed25519 özel imza anahtarını seç', start,
                                                'İmza anahtarları (*.key *.pem *.hex);;Tüm dosyalar (*)')
        if not private:
            return False
    return start_universal(host, root, settings, package, context, 'universal-draft',
                           draft_approved=True, signing_choice=(folder, private))


def prepare_signing_choice(root, settings, package, context, folder, private):
    from signing_manager import SigningError

    ready = bool(context.get('profile') and context.get('key'))
    if ready:
        from recovery_storage import read
        from signing_manager import enroll_key
        from universal_existing_package_review import verified_signing_key
        from universal_release import load_profile, trusted_public
        profile = load_profile(context['profile'], package['app'], package['version'], destination=package['destination'],
                               delivery=read(package['receipt'])['delivery'], setup_name=package['artifact'].name)
        pin = profile['trusted_fingerprint']
        trusted_public(context['key'], pin)
        if private:
            if inspect_release_key(private)['fingerprint'] != pin:
                raise ReleaseKeySelectionError('Seçilen özel anahtar yayın açık anahtarıyla eşleşmiyor.')
            enroll_key(settings, package['app'], private, pin)
        else:
            try:
                verified_signing_key(settings, package['app'], pin)
            except SigningError as exc:
                raise ReleaseKeySelectionError(str(exc)) from exc
    else:
        context.update(provision_release_trust(
            root, settings, package, key_directory=folder, private_key=private))


def choose_signing_action(host, title, message, registered, allow_create):
    from PySide6.QtWidgets import QMessageBox
    dialog = QMessageBox(host)
    dialog.setWindowTitle(title)
    dialog.setText(message)
    select = dialog.addButton('Mevcut anahtarı seç…', QMessageBox.ActionRole)
    use = dialog.addButton('Kayıtlı anahtarı kullan', QMessageBox.ActionRole) if registered else None
    create = dialog.addButton('Yeni anahtar oluştur…', QMessageBox.ActionRole) if allow_create else None
    cancel = dialog.addButton('Vazgeç', QMessageBox.RejectRole)
    dialog.setDefaultButton(cancel)
    dialog.setEscapeButton(cancel)
    dialog.exec()
    clicked = dialog.clickedButton()
    return next((action for button, action in ((select, 'select'), (use, 'use'), (create, 'create'))
                 if button is not None and button is clicked), None)


def open_preparation(host, root, settings, categories, *, automatic=False, automatic_app=None, resume=None):
    from release_from_result import inspect_setup, recent_setup
    from signing_manager import key_status
    from PySide6.QtWidgets import QMessageBox
    from zipfile import BadZipFile
    import subprocess

    if host.thread is not None:
        return
    context = host._release_preparation_context
    try:
        artifact = resume['artifact'] if resume else context.get('artifact')
        output = host.expert_package_output_folder.text().strip()
        selected_app = host.selected_application_id()
        package = inspect_in_background(
            host, lambda: inspect_setup(artifact) if artifact else recent_setup(output, selected_app)
        ) if artifact or output else None
        if package is None:
            artifact, _ = QFileDialog.getOpenFileName(
                host, 'Package Pilotage Setup dosyasını seç', str(Path.home()), 'Windows Setup (*.exe)')
            if not artifact:
                return
            package = inspect_in_background(host, lambda: inspect_setup(artifact))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        QMessageBox.warning(host, 'Paket doğrulanamadı', str(exc))
        return
    inspected = context.get('inspected_artifact_sha256')
    if inspected is not None and inspected != package['sha256']:
        QMessageBox.warning(host, 'Paket değişti', 'Dosya özeti değişti. Dosyayı yeniden inceleyin.')
        return
    if resume and (package['sha256'] != resume.get('sha256') or package['app'] != resume.get('app')):
        QMessageBox.warning(host, 'Yayına devam edilemedi', 'Kayıtlı Setup kimliği veya dosya özeti değişmiş.')
        return
    if context.get('artifact') != str(package['artifact']):
        context = {'artifact': str(package['artifact'])}
        host._release_preparation_context = context
    target = package['destination']
    target_key = (target.release_repository, target.tag) if target else None
    if (context.get('artifact_sha256') is not None
            and (context['artifact_sha256'], context.get('target')) != (package['sha256'], target_key)):
        for key in ('universal_approval', 'draft_verified', 'draft_artifact', 'published',
                    'evidence', 'signature', 'test_key'):
            context.pop(key, None)
    context.update(artifact_sha256=package['sha256'], target=target_key)
    if target:
        from pending_release import draft_key
        drafts = host.config.get('release_draft_links', {})
        saved_draft = drafts.get(draft_key(package['app'], package['sha256']),
                                 drafts.get(package['app'], {}))
        if ((saved_draft.get('sha256'), saved_draft.get('repository'), saved_draft.get('tag'))
                == (package['sha256'], *context['target'])
                and isinstance(saved_draft.get('approval_text'), str)):
            context.setdefault('universal_approval', saved_draft['approval_text'])
    context.update(resolve_release_trust(root, host.config, package['app'], settings=settings))
    if not context.get('source'):
        recent = [item['source'] for item in host.config.get('recent_package_sources', ())
                  if item.get('name') == package['name'] and Path(item.get('source', '')).is_absolute()
                  and Path(item['source']).exists()]
        if len(recent) == 1:
            context['source'] = recent[0]
    if not context.get('key') and host._release_session.get('app') == package['app']:
        session_key = host._release_session.get('trusted_key')
        if session_key and Path(session_key).is_file():
            context['key'] = session_key
    if automatic_app and automatic_app != package['app']:
        QMessageBox.warning(host, 'Yayın hedefi doğrulanamadı',
                            'Oluşturulan paket seçili GitHub projesiyle eşleşmiyor.')
        return
    if target and package.get('managed_job') and not context.get('published'):
        from pending_release import remember
        if resume and isinstance(resume.get('windows_test'), dict):
            for key, _ in _WINDOWS_TEST_FIELDS:
                path = resume['windows_test'].get(key)
                if isinstance(path, str) and Path(path).is_file():
                    context[key] = path
        context['automatic_publication'] = bool(
            automatic or (resume or {}).get('automatic') or context.get('automatic_publication'))
        pending = {'artifact': str(package['artifact']), 'app': package['app'],
                   'sha256': package['sha256'], 'automatic': context['automatic_publication']}
        if has_windows_test(context):
            pending['windows_test'] = {key: str(context[key]) for key, _ in _WINDOWS_TEST_FIELDS}
        if remember(host.config, pending):
            host._save_config()
            host._refresh_pending_release_button()
    if automatic and target and package.get('managed_job') and package.get('universal_available'):
        try:
            ready = bool(context.get('profile') and context.get('key'))
            registered = key_status(settings, package['app'])
            if ready and registered and not context.get('universal_approval'):
                context['automatic_publication'] = True
                start_universal(host, root, settings, package, context, 'universal-draft',
                                after_build=True)
                return
            if (ready and not registered) or (not context.get('profile') and not context.get('key')):
                context['automatic_publication'] = True
                provision_and_start_draft(host, root, settings, package, context, after_build=True)
                return
        except (OSError, ValueError, KeyError, BadZipFile, subprocess.SubprocessError) as exc:
            QMessageBox.warning(host, 'Yayın hazırlığı durduruldu', str(exc))
            return
    if automatic:
        if QMessageBox.question(
                host, 'Derleme başarılı',
                f'{package["artifact"].name} doğrulandı. Yayın hazırlığına geçilsin mi?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        context['automatic_publication'] = True
    while True:
        try:
            registered = bool((not package['problem'] or package.get('universal_available'))
                              and key_status(settings, package['app']))
        except (OSError, ValueError) as exc:
            package['problem'] = str(exc)
            registered = False
        dialog = ReleasePreparationDialog(host, package, context, key_registered=registered,
                                          draft_verified=bool(context.get('draft_verified')))
        if dialog.exec() != QDialog.Accepted:
            return
        fields = dialog.values()
        if fields.get('source', context.get('source')) != context.get('source'):
            context.pop('entry', None)
        context.update(fields)
        if dialog.action == 'windows-test':
            host._open_result_windows_test()
            host._windows_test_dialog.start_independent(return_to_release=True)
            return
        try:
            if dialog.action in ('register', 'draft', 'publish'):
                select_application(host, categories, package['app'], package['version'])
            if dialog.action == 'provision-release':
                if provision_and_start_draft(host, root, settings, package, context):
                    return
            elif dialog.action == 'register':
                host._register_key()
            elif dialog.action == 'draft':
                if start_draft(host, root, settings, package, context):
                    return
            elif dialog.action == 'publish':
                if start_publish(host, root, package, context):
                    return
            elif dialog.action in ('universal-draft', 'universal-publish'):
                if start_universal(host, root, settings, package, context, dialog.action):
                    return
            elif dialog.action in ('automatic-first-release', 'automatic-update'):
                if start_universal(host, root, settings, package, context, 'universal-publish',
                                   automatic_first_release=dialog.action == 'automatic-first-release'):
                    return
        except (OSError, ValueError, KeyError, BadZipFile, subprocess.SubprocessError) as exc:
            QMessageBox.warning(host, 'Yayın hazırlığı durduruldu', str(exc))


def select_application(host, categories, app, version):
    for category, items in categories.items():
        name = next((name for name, identifier in items.items() if identifier == app), None)
        if name:
            host.category_choice.setCurrentText(category)
            host.app_choice.setCurrentText(name)
            host.version.setText(version)
            return
    raise ValueError('Bu uygulamanın kayıtlı profili etkin değil.')


def draft_command(root, settings, package, context):
    from common_job_workspace import validate
    from managed_job_evidence import require_candidate
    from ready_package_pipeline import candidate_for_package

    key = context.get('key')
    if not key:
        raise ValueError('Güncelleyicinin güvendiği açık anahtarı seçin.')
    app, version = package['app'], package['version']
    common = ['--app', app, '--config', str(settings), '--trusted-key', key,
              '--jobs', str(root / 'Jobs'), '--approve-draft']
    job = context.get('job')
    if job:
        try:
            validate(job, app, version)
            require_candidate(job, app=app, trusted_key=key)
        except (OSError, ValueError, KeyError):
            context.pop('job', None)
        else:
            return (['automatic_draft_pipeline.py', *common, '--version', version, '--job', job],
                    'Mevcut yönetilen paketin kanıtları yeniden doğrulanacak.')
    try:
        exact = candidate_for_package(package['artifact'], root / 'Jobs', app=app,
                                      expected_version=version, trusted_key=key)
    except ValueError as exc:
        if 'Birden fazla' in str(exc):
            raise
    else:
        return (['ready_package_pipeline.py', *common, '--artifact', str(package['artifact']),
                 '--expected-version', version, '--job', exact['job']],
                'Aynı Setup’a ait yönetilen iş kullanılacak.')

    raise ValueError('Bu Setup için doğrulanmış kaynak, yürütülmüş test ve derleme işi bulunamadı. '
                     'Hazır EXE akışı kaynağı yeniden derlemez.')


def start_draft(host, root, settings, package, context):
    from PySide6.QtWidgets import QMessageBox
    command, action = draft_command(root, settings, package, context)
    target = package['destination']
    if QMessageBox.question(
            host, 'GitHub taslağına onay',
            f'{package["name"]} {package["version"]}\n{target.release_repository} · {target.tag}\n\n'
            f'{action} Paket imzalanıp GitHub taslağına yüklenecek ve dosyalar doğrulanacak.',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
        return False
    return launch(host, root, package, 'draft', command, 'Paket → imza → GitHub taslak doğrulaması')


def start_publish(host, root, package, context):
    from common_job_workspace import validate, state
    from common_release_final import approval_text

    if not context.get('key'):
        raise ValueError('Yayın açık anahtarını seçin.')
    job, _ = validate(context.get('job', ''), package['app'], package['version'])
    draft = state(job)['steps'].get('draft')
    if not draft:
        raise ValueError('Bu işe ait GitHub taslak kaydı bulunamadı.')
    typed, first_release = ask_publication_approval(host, approval_text(draft['plan']))
    if not typed:
        return False
    test_args = publication_windows_test_args(host, context, typed)
    if test_args is None:
        return False
    return launch(host, root, package, 'publish',
                  ['release_job_cli.py', 'publish', '--job', str(job),
                   '--app', package['app'], '--trusted-key', context['key'], '--approval', typed,
                   *(['--first-release'] if first_release else []), *test_args],
                  'Onaylı GitHub yayını')


_WINDOWS_TEST_FIELDS = (('evidence', '--test-evidence'), ('signature', '--test-signature'),
                        ('test_key', '--trusted-test-key'))


def has_windows_test(context):
    return all(context.get(key) for key, _ in _WINDOWS_TEST_FIELDS)


def publication_windows_test_args(host, context, approval):
    from PySide6.QtWidgets import QMessageBox
    from common_release_final import windows_test_override_text

    if has_windows_test(context):
        return [part for key, option in _WINDOWS_TEST_FIELDS for part in (option, str(context[key]))]
    if QMessageBox.warning(
            host, 'Bağımsız Windows testi eksik',
            'Bu paket için imzalı Windows test kanıtı seçilmedi. Kurulum, yükseltme ve kaldırma '
            'doğrulanmadan bu paketin yayımlanmasına onay veriyor musunuz?',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
        return None
    return ['--windows-test-override', windows_test_override_text(approval)]


def check_update_available(host, package, context):
    """Preflight a recoverable update choice before starting the publish worker.

    A missing prior stable release is NOT a failed signature or upload. Leave
    the verified draft and existing approvals untouched; allow a new choice.
    """
    from PySide6.QtWidgets import QMessageBox
    from universal_release import load_profile, gh
    from recovery_storage import read
    from release_signing_continuity import verify_previous
    profile = load_profile(context['profile'], package['app'], package['version'],
        destination=package['destination'], delivery=read(package['receipt'])['delivery'],
        setup_name=package['artifact'].name)
    data = {'app': package['app'], 'version': package['version'],
            'repository': package['destination'].release_repository}
    try:
        inspect_in_background(host, lambda: verify_previous(
            data, context['key'], manifest_app=profile['manifest_app'],
            manifest_pattern=profile['manifest_name_pattern'], api=gh),
            message='Önceki kararlı yayın ve imzası doğrulanıyor…')
    except (ValueError, OSError, RuntimeError, __import__('subprocess').SubprocessError) as exc:
        reason = str(exc)
        # Only the verified *absence* of a prior stable release is recoverable
        # as a change of release type. Network/auth errors must not masquerade
        # as an empty release history.
        missing = 'önceki kararlı GitHub yayını bulunamadı' in reason
        prefix = '[YAYIN][UYARI]' if missing else '[YAYIN][HATA]'
        line = (f'{prefix} Güncelleme ön denetimi: uygulama={package["app"]}, '
                f'sürüm={package["version"]}, depo={data["repository"]}, '
                f'etiket={package["destination"].tag}; neden={reason}')
        host.operation_log_lines.append(line)
        host._append_detailed_log(line)
        QMessageBox.warning(host, 'Güncelleme için uygun eski yayın bulunamadı' if missing
                            else 'Yayın geçmişi doğrulanamadı',
            reason + ('\n\nMevcut imzalı taslak korunuyor. Yeni yayın seçerek '
                      'devam edebilir veya yeniden deneyebilirsiniz.' if missing else
                      '\n\nGitHub erişimini kontrol edin; taslak korunuyor.'))
        return False
    return True


def start_universal(host, root, settings, package, context, step, *,
                    after_build=False, automatic_first_release=None, draft_approved=False,
                    signing_choice=None):
    from PySide6.QtWidgets import QMessageBox

    if signing_choice is None and not all(context.get(k) for k in ('profile', 'key')):
        raise ValueError('Doğrulanmış güven profili ve bağımsız yayın açık anahtarını seçin.')
    target = package['destination']
    args = ['--artifact', str(package['artifact']), '--staging',
            str(Path(settings).parent / '.package-pilotage' / 'Release-Staging'),
            '--config', str(settings)]
    for name in ('profile', 'key'):
        if context.get(name):
            args.extend(['--' + name, context[name]])
    if step == 'universal-draft':
        title = 'Derleme başarılı' if after_build else 'GitHub taslağına onay'
        question = 'Yayın hazırlığına geçilsin mi?' if after_build else 'Devam edilsin mi?'
        if not draft_approved and QMessageBox.question(host, title,
                f'{package["artifact"].name}\n{target.release_repository} · {target.tag}\n\n'
                'Setup ve imzalı manifest GitHub taslağına yüklenip doğrulanacak. ' + question,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return False
        command = ['universal_release.py', 'draft', *args, '--approve-draft',
                   '--expected-sha256', package['sha256'], '--expected-app', package['app'],
                   '--expected-version', package['version'], '--expected-repository', target.release_repository,
                   '--expected-tag', target.tag]
        if signing_choice is not None:
            folder, private = signing_choice
            command.append('--prepare-signing-key')
            if folder:
                command.extend(['--key-directory', folder])
            if private:
                command.extend(['--selected-key', private])
    else:
        if automatic_first_release is None:
            typed, first_release = ask_publication_approval(host, context['universal_approval'])
        else:
            from common_release_final import first_release_approval
            first_release = automatic_first_release
            approval = context['universal_approval']
            typed = first_release_approval(approval) if first_release else approval
        if not typed:
            return False
        if not first_release and not check_update_available(host, package, context):
            return False
        test_args = publication_windows_test_args(host, context, typed)
        if test_args is None:
            return False
        command = ['universal_release.py', 'publish', *args, '--approval', typed,
                   *(['--first-release'] if first_release else []), *test_args]
    description = ('İmza ve GitHub taslağı' if step == 'universal-draft' else 'Onaylı GitHub yayını')
    launched = launch(host, root, package, step, command, description)
    if launched:
        if step == 'universal-draft' and context.get('automatic_publication'):
            host._automatic_draft_running = True
        if context.get('profile') and context.get('key'):
            host.config.setdefault('release_trust_files', {})[package['app']] = {
                field: str(Path(context[field]).absolute()) for field in ('profile', 'key')}
            host._save_config()
    return launched


def launch(host, root, package, step, command, description):
    import sys
    from universal_release import DRAFT_STAGES, PUBLISH_STAGES
    stages = {'universal-draft': DRAFT_STAGES, 'universal-publish': PUBLISH_STAGES}.get(step)
    host._release_preparation_running = (package['app'], package['version'], step)
    continuing = bool(context := getattr(host, '_release_preparation_context', None)) and bool(
        context.get('automatic_publication')) and bool(
        getattr(host, '_automatic_release_journal_prefix', ()))
    if continuing:
        # Approval was actually obtained by start_draft/start_universal; a
        # rejected dialog never reaches this launcher. This is a display-only
        # confirmation and cannot satisfy any backend publication gate.
        host._automatic_release_journal_prefix = getattr(
            host, '_automatic_release_journal_next_prefix',
            host._automatic_release_journal_prefix)
        host.__dict__.pop('_automatic_release_journal_next_prefix', None)
        if (getattr(host, '_automatic_release_journal_waiting', None)
                and host._automatic_release_journal_waiting[1] == 'Bekliyor'):
            # The user passed the explicit confirmation gate. This step is
            # informational only; the backend still verifies every approval.
            approved_label = ('GitHub taslak hazırlığı onaylandı'
                              if step in ('draft', 'universal-draft')
                              else 'Son yayın onayı alındı')
            host._automatic_release_journal_prefix = (
                *host._automatic_release_journal_prefix, approved_label)
        host._automatic_release_journal_waiting = None
        host._automatic_release_journal_pending_launch = True
    host._launch([sys.executable, str(root / command[0]), *command[1:]], description,
                 release_app=package['app'], workflow_stages=stages)
    if host.thread is None:
        host._release_preparation_running = None
        return False
    return True
