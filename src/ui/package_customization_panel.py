"""Application scoped package customization surface.

Never assert that a backend has honored a selection without an adapter.
Preferences contain no secrets and never change original source files.
"""
from pathlib import Path
import hashlib
import os
import re
import struct
import sys
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QTabWidget,
 QLabel, QLineEdit, QPushButton, QCheckBox, QComboBox, QFileDialog, QMessageBox, QSizePolicy)

from editor_form_standard import EDITOR_HEIGHT, EXPERT_ROW_SPACING, normalize_editor_form
from package_customization_rules import DEFAULTS, DEFAULT_SETUP_NAME_PATTERN, validate_settings, merged_preferences


def _app_id(host):
    """Return a stable customization key for catalogued AND standalone sources.

    Never treat a display name as an application ID. A source path is hashed
    before persistence so local private paths do not become config keys.
    """
    context_method = getattr(host, '_expert_profile_context', None)
    context = context_method() if callable(context_method) else ()
    selected = getattr(host, 'selected_source_component', None)
    component = selected() if callable(selected) else None
    if component is not None and len(context) >= 3 and context[2]:
        digest = hashlib.sha256(('\0'.join(map(str, context)) + '\0' + component).encode('utf-8')).hexdigest()
        return 'component-' + digest
    if len(context) >= 3 and context[2]:
        if context[0]:
            return str(context[0])
        mode, source = str(context[1]), str(context[2]).strip()
        if mode in ('computer', 'github') and source:
            if mode == 'computer':
                source = str(Path(source).expanduser().resolve(strict=False))
                if not Path(source).is_file() and not Path(source).is_dir():
                    return ''
            digest = hashlib.sha256((mode + '\0' + source.casefold()).encode('utf-8')).hexdigest()
            return 'source-' + digest
    return host.selected_application_id() or ''


def load(host, *, keep_invalid_output=False):
    app = _app_id(host)
    raw = host.config.get('package_profiles', {})
    app_prefs = dict(raw.get(app,{})) if app and isinstance(raw,dict) and isinstance(raw.get(app,{}),dict) else {}
    values = merged_preferences(host.config.get('package_defaults', {}), app_prefs)
    from output_paths import startup_output_root
    destination = startup_output_root()
    if destination is not None:
        values['output'] = str(destination)
    elif values.get('output') and not keep_invalid_output:
        # Previously saved output directories are disposable. A deleted path
        # is not a startup prerequisite and must not block the editor.
        saved = Path(str(values['output'])).expanduser()
        if not saved.is_dir():
            values['output'] = ''
    return values


def save(host, values):
    app = _app_id(host)
    if not app:
        raise ValueError('Önce Kaynak Yönetimi aşamasında kaynak seçin.')
    if not isinstance(values,dict):
        raise ValueError('Geçersiz paket ayarları')
    inherited = merged_preferences(host.config.get('package_defaults', {}), {})
    overrides = {key: value for key, value in values.items()
                 if key not in DEFAULTS or value != inherited[key]}
    host.config.setdefault('package_profiles', {})[app] = overrides
    host._save_config()


def install_panel(host, layout, primary, *, actions_widget=None):
    tabs = QTabWidget()
    tabs.setObjectName('packageCustomizationTabs')
    tabs.setDocumentMode(True)
    tabs.setUsesScrollButtons(True)
    fields={}

    def text_row(panel, caption, key, hint, indicator=None):
        field=QLineEdit()
        field.setObjectName('packageCustomize_'+key)
        field.setPlaceholderText(hint)
        field.setMinimumWidth(0)
        field.setMaximumWidth(520)
        field.setFixedHeight(EDITOR_HEIGHT)
        field.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        if indicator is None:
            panel.addRow(caption,field)
        else:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(0)
            # Give the editor the remaining row width instead of letting an
            # artificial spacer shrink only the target-version input.
            row.addWidget(field, 1)
            row.addWidget(indicator, 0)
            panel.addRow(caption, row)
        fields[key]=field
        return field

    def tab(name):
        page=QWidget()
        form=QFormLayout(page)
        form.setContentsMargins(12, 12, 12, 12)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(EXPERT_ROW_SPACING)
        # Use the same 520×44 target dimensions as other Expert stages,
        # but wrap rows when a 240px caption + 520px field cannot fit.
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        normalize_editor_form(form, expert=True)
        tabs.addTab(page,name)
        return form

    identity=tab('Kimlik ve sürüm')
    version_warning = QLabel('⚠')
    version_warning.setObjectName('packageCustomizeVersionWarning')
    version_warning.hide()
    version=text_row(identity,'Hedef sürüm','version','Örn. 3.6',version_warning)
    name=text_row(identity,'Görünen uygulama adı','name','Proje Yapılandırması ile aynı')
    publisher=text_row(identity,'Yayıncı','publisher','Proje Yapılandırması ile aynı')

    from delivery_mode_policy import LABELS, mode_description, saved_mode, store_mode
    delivery_choice = QComboBox()
    delivery_choice.setObjectName('packageCustomizeDeliveryMode')
    delivery_choice.setFixedHeight(EDITOR_HEIGHT)
    delivery_choice.setMaximumWidth(520)
    for caption, mode_code in LABELS:
        delivery_choice.addItem(caption, mode_code)
    identity.addRow('Üretim yöntemi', delivery_choice)
    delivery_hint = QLabel(mode_description(delivery_choice.currentData()))
    delivery_hint.setObjectName('packageCustomizeDeliveryModeHint')
    delivery_hint.setWordWrap(True)
    identity.addRow('', delivery_hint)

    portable_preview = QLabel()
    portable_preview.setObjectName('packageCustomizePortablePreview')
    portable_preview.setWordWrap(True)
    portable_preview.setTextFormat(Qt.PlainText)
    portable_preview.hide()
    identity.addRow('Beklenen çıktı', portable_preview)

    files=tab('Dosyalar ve çıktı')
    output=text_row(files,'Çıktı klasörü','output','Varsayılan uygulama çıktı klasörü')
    browse=QPushButton('Klasör seç…'); browse.setObjectName('packageCustomizeBrowseOutput')
    browse.setFixedSize(144, EDITOR_HEIGHT)
    browse.setProperty('skipButtonStandardization', True)
    from output_paths import startup_output_root
    if startup_output_root() is not None:
        output.setReadOnly(True)
        browse.setEnabled(False)
        browse.setToolTip('Ortak hedefi Ayarlar → Geliştirici Profili bölümünden değiştirin')
    browse.clicked.connect(lambda: output.setText(QFileDialog.getExistingDirectory(host,'Çıktı klasörünü seç',output.text() or str(Path.home())) or output.text()))
    files.addRow('',browse)
    setup_name = text_row(files,'Kurulum EXE adı','setup_name','Örn. Kapcatch-1.0.0-64bit.exe')
    setup_name.setToolTip('Kurucunun dosya adını değiştirmek için bu alanı düzenleyin.')
    automatic_name = False

    appearance=tab('Görünüm')
    text_row(appearance,'Kurulum simgesi','icon','Uygulamanın özgün simgesi (otomatik)')
    icon_browse=QPushButton('Simge seç…')
    icon_browse.setObjectName('packageCustomizeBrowseIcon')
    icon_browse.setFixedSize(144, EDITOR_HEIGHT)
    icon_browse.setProperty('skipButtonStandardization', True)
    icon_browse.clicked.connect(lambda: fields['icon'].setText(QFileDialog.getOpenFileName(host,'Kurulum simgesini seç',str(Path.home()),'Icon (*.ico)')[0] or fields['icon'].text()))
    appearance.addRow('',icon_browse)
    lang=QComboBox(); lang.addItem('Tarifin kendi dil ayarı','recipe'); lang.addItem('Türkçe','tr');lang.addItem('İngilizce','en')
    fields['setup_language']=lang;appearance.addRow('Kurulum dili',lang)

    install=tab('Kurulum')
    install_choice=QComboBox()
    for label,key in (('Tarifin kendi ayarı','default'),('Program Files','program-files'),('AppData','appdata')):
        install_choice.addItem(label,key)
    fields['installation']=install_choice
    install.addRow('Kurulum dizini',install_choice)
    for key,label in [('desktop_shortcut','Masaüstü kısayolu'),('start_shortcut','Başlat menüsü kısayolu'),('launch_after_install','Kurulum sonunda çalıştır')]:
        combo=QComboBox()
        for text,value in [('Kaynak tarifindeki gibi','recipe'),('Evet','yes'),('Hayır','no')]:combo.addItem(text,value)
        fields[key]=combo;install.addRow(label,combo)

    # Keep uninstall/data-retention requests separate from build options.
    # Destructive uninstall operations are not implemented by the current
    # adapters, so never offer them as available actions.
    removal=tab('Kaldırma')
    uninstall=QComboBox()
    for text,value in [('Tarifin kendi davranışı','recipe'),('Kullanıcı verilerini koru','keep'),('Kullanıcı verilerini de kaldır','remove')]:
        uninstall.addItem(text,value)
    fields['uninstall_data']=uninstall
    removal.addRow('Kaldırma politikası',uninstall)
    uninstall_note=QLabel('PackPilot’un ürettiği kurucuda kaldırma tercihi, projenin açıkça bildirdiği veri dosyalarına uygulanır.')
    uninstall_note.setWordWrap(True)
    removal.addRow(uninstall_note)

    advanced=tab('Gelişmiş')
    compression=QComboBox()
    for text,value in [('Kaynak tarifindeki gibi','recipe'),('LZMA2','lzma2'),('ZIP','zip')]:
        compression.addItem(text,value)
    fields['compression']=compression
    advanced.addRow('Sıkıştırma',compression)

    # All tab selectors mirror Expert stage editor controls, including
    # vertical alignment and predictable 44px touch targets.
    for key, control in fields.items():
        if isinstance(control, QComboBox):
            control.setObjectName('packageCustomize_' + key)
            control.setMinimumWidth(0)
            control.setMaximumWidth(520)
            control.setFixedHeight(EDITOR_HEIGHT)
            control.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    status=QLabel()
    status.setWordWrap(True);status.setObjectName('packageCustomizationSupportStatus')
    layout.addWidget(tabs)
    if actions_widget is not None:
        layout.addWidget(actions_widget, 0, Qt.AlignLeft)
    layout.addWidget(status)
    status.hide()

    def show_status(message):
        status.setText(message)
        status.setVisible(bool(message))

    def update_setup_name():
        if not automatic_name:
            return
        from generic_windows_setup import valid_version
        from inno_package_customization import safe_setup_basename

        detected = getattr(host, '_expert_source_detected_profile', {})
        app_name = name.text().strip()
        target = version.text().strip()
        architecture = None
        app_id = detected.get('app_id')
        technology = str(detected.get('technology', '')).casefold()
        configured = os.environ.get('PILOTAGE_BUILD_PYTHON', '')
        same_python = not getattr(sys, 'frozen', False) and (
            not configured or Path(configured).resolve() == Path(sys.executable).resolve())
        if app_id == 'gh-mburakharput-packpilot' or technology.startswith('python'):
            if same_python:
                architecture = 'x64' if struct.calcsize('P') == 8 else 'x86'
            elif configured:
                from packaging_contract import pe_architecture
                try:
                    architecture = pe_architecture(Path(configured))
                except (OSError, ValueError):
                    pass
        preview = ''
        if app_name and valid_version(target):
            try:
                preview = safe_setup_basename(DEFAULT_SETUP_NAME_PATTERN, app_name, target, architecture) + '.exe'
            except ValueError:
                pass
        with QSignalBlocker(setup_name):
            setup_name.setText(preview)
        setup_name.setToolTip('Dosya adını değiştirmek için düzenleyin.' if architecture else
                              'Mimari derlemede belirlenir. Dosya adını değiştirmek için düzenleyin.')

    def use_manual_setup_name(_value):
        nonlocal automatic_name
        automatic_name = False

    def read_values():
        values={}
        for key,control in fields.items():
            values[key]=control.currentData() if isinstance(control,QComboBox) else control.text().strip()
        if automatic_name:
            values['setup_name'] = DEFAULT_SETUP_NAME_PATTERN
        return values

    def refresh_version():
        context = host._expert_profile_context()
        fresh_source = getattr(host, '_package_target_form_context', None) != context
        host._package_target_form_context = context
        detected = getattr(host, '_expert_source_detected_profile', {})
        locked = detected.get('_version_editable') is False
        pending = getattr(host, '_expert_source_pending', False)
        source_version = str(detected.get('version') or '').strip()
        version.setReadOnly(locked or pending)
        version_warning.setVisible(locked)
        explanation = ('Bu proje sürüm değişikliğine uygun değil. '
                       'Özgün derleme betiği -Version parametresini kabul etmiyor.')
        if locked and not source_version:
            explanation += ' Kaynak sürümü belirlenemedi.'
        version_warning.setToolTip(explanation if locked else '')
        version_warning.setAccessibleName(explanation if locked else '')
        version.setPlaceholderText('Kaynak sürümü belirlenemedi' if locked else 'Örn. 3.6')
        if locked:
            version.setText(source_version)
        elif fresh_source:
            version.setText(source_version)
        elif not version.text().strip() and source_version:
            version.setText(source_version)
    def refresh():
        nonlocal automatic_name
        from source_package_adapter import supported_customization_adapter
        prefs=load(host)
        profile=getattr(host,'expert_profile_inputs',{})
        saved = host.config.get('package_profiles', {}).get(_app_id(host), {})
        saved = saved if isinstance(saved, dict) else {}
        refresh_version()
        delivery_choice.blockSignals(True)
        delivery_choice.setCurrentIndex(max(0, delivery_choice.findData(saved_mode(host.config, _app_id(host)))))
        delivery_choice.blockSignals(False)
        selected_mode = delivery_choice.currentData() or 'auto'
        is_portable_mode = selected_mode == 'portable_exe'
        delivery_hint.setText(mode_description(selected_mode))
        adapter = supported_customization_adapter(getattr(host, '_expert_source_detected_profile', {}))
        for key in DEFAULTS:
            if is_portable_mode and key != 'icon':
                fields[key].setEnabled(False)
            else:
                fields[key].setEnabled(not validate_settings({key: 'selected'}, adapter=adapter))
        icon_browse.setEnabled(fields['icon'].isEnabled())
        for key,widget in fields.items():
            if key == 'version':
                continue
            default=(profile.get(key).text() if key in profile else '') if key in ('name','publisher') else ''
            if key=='output':
                default=str(host._output_destination(_app_id(host))) if _app_id(host) else ''
            from output_paths import startup_output_root
            global_output = startup_output_root() if key == 'output' else None
            value=(str(global_output) if global_output is not None else saved.get(key, default)) if key in ('name','publisher','output') else prefs.get(key,DEFAULTS.get(key,default))
            if key in DEFAULTS and not widget.isEnabled():
                value = DEFAULTS[key]
            if not value and key in ('name','publisher','output'):value=default
            if key == 'setup_name':
                automatic_name = adapter in ('inno', 'inno-payload') and value in ('', DEFAULT_SETUP_NAME_PATTERN)
                with QSignalBlocker(setup_name):
                    setup_name.setText('' if automatic_name else str(value or ''))
                continue
            if isinstance(widget,QComboBox):
                found=widget.findData(value);widget.setCurrentIndex(max(0,found))
            else:widget.setText(str(value or ''))
        update_setup_name()
        update_delivery_mode_ui()
        show_status('')

    def update_delivery_mode_ui():
        selected_mode = delivery_choice.currentData() or 'auto'
        delivery_hint.setText(mode_description(selected_mode))
        is_portable_mode = selected_mode == 'portable_exe'
        detected = getattr(host, '_expert_source_detected_profile', {}) or {}
        if is_portable_mode:
            from portable_exe_support import describe_portable_preview
            context = host._expert_profile_context() if callable(getattr(host, '_expert_profile_context', None)) else ('', '', '')
            info = describe_portable_preview(
                technology=detected.get('technology', 'Belirlenmedi'),
                recipe=detected.get('recipe') or detected.get('_discovered_build_plan') or '',
                app_name=name.text().strip() or detected.get('name', ''),
                version=version.text().strip() or detected.get('version', ''),
                output_dir=fields['output'].text().strip(),
                source_path=context[2] if len(context) >= 3 and context[1] == 'computer' else '',
                test_plan=detected.get('_discovered_test_plan') or '',
            )
            portable_preview.setText(
                f"Algılanan teknoloji: {info['technology']}\n"
                f"Derleme hedefi: {info['build_target']}\n"
                f"EXE adı: {info['exe_name']}\n"
                f"Çıktı türü: {info['output_type']}\n"
                f"Gerekli bağımlılıklar: {info['dependencies']}\n"
                f"Hedef klasör: {info['output_dir']}\n"
                f"Uygulanacak testler: {info['tests']}"
            )
            portable_preview.show()
            for key in DEFAULTS:
                if key != 'icon':
                    fields[key].setEnabled(False)
        else:
            portable_preview.hide()
            from source_package_adapter import supported_customization_adapter
            adapter = supported_customization_adapter(detected)
            for key in DEFAULTS:
                fields[key].setEnabled(not validate_settings({key: 'selected'}, adapter=adapter))
            icon_browse.setEnabled(fields['icon'].isEnabled())

    def _on_delivery_mode_changed(_idx):
        setattr(host, '_expert_package_customization_verified', None)
        update_delivery_mode_ui()

    delivery_choice.currentIndexChanged.connect(_on_delivery_mode_changed)

    def commit(*, interactive=True, temporary_identity=()):
        # A previous successful confirmation cannot survive an unsuccessful
        # revalidation of changed settings.
        host._expert_package_customization_verified = None
        host._expert_package_approval_commit = None
        host._expert_approved_setup = None
        values=read_values()

        def reject(title, message):
            if interactive:
                QMessageBox.warning(host, title, message)
            return message

        if not _app_id(host):
            return reject('Kaynak gerekli', 'Önce bir klasör, ZIP veya GitHub deposu seçin.')
        from generic_windows_setup import valid_version
        missing = [label for key, label in (('name', 'Uygulama adı'), ('publisher', 'Yayıncı'))
                   if not values[key]]
        if missing:
            return reject('Paket kimliği', 'Eksik paket kimliği alanları: ' + ', '.join(missing))
        if not valid_version(values['version']):
            return reject('Hedef sürüm', 'Hedef sürüm 2–4 sayısal parçadan oluşmalı (ör. 3.6).')
        if values['setup_name'] and not re.fullmatch(r'[A-Za-z0-9_.{}-]{1,110}',values['setup_name']):
            return reject('Dosya adı', 'Kurulum dosya adı yalnızca güvenli karakterler içermeli.')
        output_will_be_created = False
        if values['output']:
            from local_source_prepare import _path_has_link_component
            out = Path(values['output']).expanduser()
            if not out.is_absolute():
                return reject('Çıktı klasörü',
                              'Çıktı klasörü mutlak bir yol olmalı.')
            if _path_has_link_component(out):
                return reject('Çıktı klasörü',
                              'Çıktı klasörü yolu bağlantı içeremez.')
            if out.exists() and not out.is_dir():
                return reject('Çıktı klasörü',
                              'Kaydedilmiş çıktı hedefi bir klasör değil.')
            if not out.exists():
                output_will_be_created = True
                if interactive:
                    QMessageBox.information(
                        host,
                        'Çıktı klasörü',
                        f'Çıktı klasörü henüz mevcut değil:\n{out}\n\n'
                        'Derleme aşamasında otomatik olarak oluşturulacaktır.',
                    )
        from source_package_adapter import supported_customization_adapter
        selected_delivery_mode = delivery_choice.currentData() or 'auto'
        is_portable_mode = selected_delivery_mode == 'portable_exe'
        adapter = supported_customization_adapter(getattr(host, '_expert_source_detected_profile', {}))
        problems = [] if is_portable_mode else validate_settings(values, adapter=adapter)
        # Save intent for later editing but never silently use unsupported requests.
        saved_values = dict(values)
        for key in temporary_identity:
            del saved_values[key]
        save(host, saved_values)
        store_mode(host.config, selected_delivery_mode, _app_id(host))
        host._save_config()
        # Update the intended release version only; the Project Configuration
        # version is the immutable inspected source value.
        host.version.setText(values['version'])
        from expert_profile_confirmation import synchronize_package_identity
        synchronize_package_identity(host, saved_values)
        if values['output']:
            from output_paths import configured_output_root
            active = configured_output_root()
            if active is not None:
                values['output'] = str(active)
            host.config.setdefault('output_dirs',{})[_app_id(host)]=values['output']
            if hasattr(host,'expert_package_output_folder'):
                host.expert_package_output_folder.setText(values['output'])
            host._save_config()
        if problems:
            show_status('Kaydedildi ancak derlemede kullanılamaz: '+ '; '.join(problems))
            from expert_stage_layout import refresh_context
            refresh_context(host)
            return reject('Desteklenmeyen paket seçenekleri', '\n'.join(problems))
        else:
            if not is_portable_mode and adapter in ('inno', 'inno-payload'):
                from approved_setup import render
                from tempfile import TemporaryDirectory
                try:
                    content = render(values)
                    folder = TemporaryDirectory(prefix='packpilot-approved-')
                    path = Path(folder.name) / 'Paket-Yapilandirmasi.iss'
                    path.write_bytes(content)
                except (OSError, ValueError) as exc:
                    show_status('Paket betiği hazırlanamadı.')
                    return reject('Paket betiği', str(exc))
                host._expert_approved_setup = (folder, path, hashlib.sha256(content).hexdigest())
            # Bind the visible green stage state to the exact source context
            # and the validated set of package options. Changes to either
            # require the user to validate again.
            host._expert_package_customization_verified = (
                host._expert_profile_context(), dict(read_values()))
            host._expert_package_approval_commit = getattr(host, '_expert_source_commit', '')
            suffix = ' · Çıktı klasörü derleme aşamasında oluşturulacak.' if output_will_be_created else ''
            if is_portable_mode:
                show_status('Kaydedildi ve doğrulandı · Yalnızca Çalıştırılabilir EXE (Portable) seçildi; kurulum paketi ve yama uygulanmayacak.' + suffix)
            else:
                show_status('Kaydedildi ve doğrulandı · ' +
                               ('Paket betiği oluşturuldu.' if adapter in ('inno', 'inno-payload') else 'Paket ayarları doğrulandı.') + suffix)
        from expert_stage_layout import refresh_context
        refresh_context(host)

    save_button=QPushButton('Kaydet ve doğrula')
    save_button.setObjectName('packageCustomizeSave')
    save_button.setProperty('skipButtonStandardization', True)
    save_button.setMinimumWidth(0)
    save_button.setMaximumWidth(320)
    save_button.setFixedHeight(44)
    save_button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    save_button.clicked.connect(lambda: commit())

    def prepare_automatic(target_version, output):
        refresh()
        scope = getattr(host, '_automatic_package_correction_scope', None)
        temporary_identity = []
        if scope is not None and scope == host._automatic_package_identity_scope():
            for key, field in host.automatic_package_identity_inputs.items():
                if not fields[key].text().strip() and field.text().strip():
                    fields[key].setText(field.text().strip())
                    temporary_identity.append(key)
        fields['output'].setText(output)
        if not version.isReadOnly():
            version.setText(target_version)
        return commit(interactive=False, temporary_identity=temporary_identity)

    primary.insertWidget(0, save_button, 1)
    reset_button=QPushButton('Varsayılanlara dön')
    reset_button.setObjectName('packageCustomizeReset')
    reset_button.setProperty('skipButtonStandardization', True)
    reset_button.setMinimumWidth(0)
    reset_button.setMaximumWidth(320)
    reset_button.setFixedHeight(44)
    reset_button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    def reset_defaults():
        nonlocal automatic_name
        delivery_choice.setCurrentIndex(max(0, delivery_choice.findData(saved_mode(host.config))))
        for key, control in fields.items():
            if key not in DEFAULTS:
                continue
            if isinstance(control, QComboBox):
                control.setCurrentIndex(max(0, control.findData(DEFAULTS[key])))
            else:
                control.setText(DEFAULTS[key])
        automatic_name = setup_name.isEnabled()
        update_setup_name()
        from expert_stage_layout import refresh_context
        refresh_context(host)

    reset_button.clicked.connect(reset_defaults)
    primary.insertWidget(1, reset_button, 1)
    host.package_customization_refresh=refresh
    host.package_customization_version_refresh=refresh_version
    host.package_customization_read=read_values
    host.package_customization_commit=commit
    host.package_customization_prepare_automatic=prepare_automatic
    host.package_customization_focus_version = version.setFocus
    refresh()
    name.textChanged.connect(update_setup_name)
    version.textChanged.connect(update_setup_name)
    setup_name.textChanged.connect(use_manual_setup_name)
    # Re-evaluate the completion circle whenever an option is edited. A
    # previously validated state is not valid for different settings.
    from expert_stage_layout import refresh_context
    for widget in fields.values():
        if isinstance(widget, QComboBox):
            widget.currentIndexChanged.connect(lambda _index: refresh_context(host))
        else:
            widget.textChanged.connect(lambda _value: refresh_context(host))
