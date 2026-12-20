"""Global package defaults: opt-in, local-only, no source mutation."""
from pathlib import Path
from PySide6.QtWidgets import QWidget, QVBoxLayout, QFormLayout, QScrollArea, QFrame, QLabel, QComboBox, QLineEdit, QPushButton, QFileDialog, QMessageBox
from package_customization_rules import DEFAULTS, validate_settings, parse_preferences
import json


_CHOICE_FIELDS = {
    'installation': [('Kaynak tarifindeki gibi','default'), ('Program Files','program-files'), ('AppData','appdata')],
    'desktop_shortcut': [('Tarifin kendi ayarı','recipe'), ('Evet','yes'), ('Hayır','no')],
    'start_shortcut': [('Tarifin kendi ayarı','recipe'), ('Evet','yes'), ('Hayır','no')],
    'launch_after_install': [('Tarifin kendi ayarı','recipe'), ('Evet','yes'), ('Hayır','no')],
    'setup_language': [('Kaynak tarifindeki gibi','recipe'), ('Türkçe','tr'), ('İngilizce','en')],
    'compression': [('Kaynak tarifindeki gibi','recipe'), ('LZMA2','lzma2'), ('ZIP','zip')],
}


def install(host, tabs):
    scroll=QScrollArea(); scroll.setWidgetResizable(True);scroll.setFrameShape(QFrame.NoFrame)
    body=QWidget(); area=QVBoxLayout(body); area.setContentsMargins(12,14,12,12);area.setSpacing(10)
    title=QLabel('Genel paket varsayılanları');title.setObjectName('releaseChooserHeading');area.addWidget(title)
    hint=QLabel('Yeni uygulamalar bu varsayılanları devralır. Uygulamaya özel ve o işleme özel tercihler önceliklidir. Desteklenmeyen seçimler derleme başlamadan reddedilir.');hint.setWordWrap(True);area.addWidget(hint)
    form=QFormLayout();form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow);form.setRowWrapPolicy(QFormLayout.WrapAllRows)
    controls={}
    labels={'setup_name':'Kurulum EXE adı', 'icon':'Kurulum simgesi', 'installation':'Kurulum yeri',
            'desktop_shortcut':'Masaüstü kısayolu', 'start_shortcut':'Başlat menüsü',
            'launch_after_install':'Kurulumdan sonra çalıştır', 'setup_language':'Kurulum dili',
            'compression':'Sıkıştırma'}
    for key in ('setup_name','icon',*list(_CHOICE_FIELDS)):
        if key in _CHOICE_FIELDS:
            field=QComboBox()
            for caption, val in _CHOICE_FIELDS[key]: field.addItem(caption,val)
        else:
            field=QLineEdit();field.setPlaceholderText('Kaynak tarifindeki gibi' if key=='setup_name' else 'Varsayılan uygulama simgesi')
        field.setObjectName('packageGlobalDefault_'+key)
        controls[key]=field
        form.addRow(labels[key],field)
    browse=QPushButton('Simge dosyası seç…')
    browse.clicked.connect(lambda: controls['icon'].setText(QFileDialog.getOpenFileName(host,'Simge seç',str(Path.home()),'ICO (*.ico)')[0] or controls['icon'].text()))
    form.addRow('',browse)
    from delivery_mode_policy import LABELS, mode_description, saved_mode, store_mode
    delivery_choice = QComboBox()
    delivery_choice.setObjectName('packageDeliveryGlobalDefault')
    for caption, code in LABELS:
        delivery_choice.addItem(caption, code)
    form.addRow('Üretim yöntemi', delivery_choice)
    delivery_hint = QLabel(mode_description(delivery_choice.currentData()))
    delivery_hint.setObjectName('packageDeliveryGlobalDefaultHint')
    delivery_hint.setWordWrap(True)
    form.addRow('', delivery_hint)
    delivery_choice.currentIndexChanged.connect(
        lambda _idx: delivery_hint.setText(mode_description(delivery_choice.currentData() or 'auto')))
    area.addLayout(form)
    def collect():
        return {key: widget.currentData() if isinstance(widget,QComboBox) else widget.text().strip()
                for key,widget in controls.items()}
    def refresh():
        delivery_choice.setCurrentIndex(max(0, delivery_choice.findData(saved_mode(host.config))))
        stored=host.config.get('package_defaults',{})
        if not isinstance(stored,dict):stored={}
        for key,field in controls.items():
            val=stored.get(key,DEFAULTS[key])
            if isinstance(field,QComboBox):field.setCurrentIndex(max(0,field.findData(val)))
            else:field.setText(str(val or ''))
    def save():
        values=collect()
        try:
            parse_preferences(json.dumps(values))
            if values['icon']:
                icon=Path(values['icon']).expanduser()
                if icon.suffix.lower()!='.ico' or not icon.is_file():
                    raise ValueError('Simge dosyası geçerli bir ICO olmalı.')
            # Users can reset per application; global options must be implementable.
            issues=validate_settings(values,adapter='inno')
            if issues:raise ValueError('; '.join(issues))
        except (ValueError,OSError) as exc:
            QMessageBox.warning(host,'Paket varsayılanları',str(exc));return
        host.config['package_defaults']={key:value for key,value in values.items() if value!=DEFAULTS[key]}
        store_mode(host.config, delivery_choice.currentData())
        host._save_config()
        QMessageBox.information(host,'Paket varsayılanları','Genel paket tercihleri kaydedildi. Uygulama tercihleri bunları geçersiz kılabilir.')
    save_button=QPushButton('Paket varsayılanlarını kaydet');save_button.setObjectName('packageGlobalSave')
    save_button.setFixedSize(320,44);save_button.clicked.connect(save);area.addWidget(save_button)
    reset=QPushButton('Genel varsayılanlara dön');reset.clicked.connect(lambda: (delivery_choice.setCurrentIndex(0), [field.setCurrentIndex(max(0,field.findData(DEFAULTS[key]))) if isinstance(field,QComboBox) else field.setText(DEFAULTS[key]) for key,field in controls.items()]));area.addWidget(reset)
    area.addStretch(1);scroll.setWidget(body)
    tabs.addTab(scroll,'Paketleme')
    host.package_global_defaults_refresh=refresh
    refresh()
