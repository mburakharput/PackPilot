"""Present the existing packaging fields without changing the build contract."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap, QImageReader, QImage
from PySide6.QtCore import QByteArray, QBuffer, QIODevice
from zipfile import ZipFile, is_zipfile
from pathlib import PurePosixPath
from package_form_display import technology_description
from PySide6.QtWidgets import QFrame,QVBoxLayout,QHBoxLayout,QLabel,QFormLayout,QPushButton,QSizePolicy,QLineEdit,QComboBox,QAbstractSpinBox


FORM_CONTROL_HEIGHT = 40
FORM_ROW_SPACING = 8
FORM_LABEL_WIDTH = 174

def standardize_form_controls(layout):
    """Align editable widgets and sibling action buttons without clipping help text.

    All QLabel descriptions retain their content-driven height. No user data or
    widget signal connection is changed by this presentation-only pass.
    """
    layout.setVerticalSpacing(FORM_ROW_SPACING)
    layout.setLabelAlignment(Qt.AlignVCenter | Qt.AlignLeft)
    for row in range(layout.rowCount()):
        label_item = layout.itemAt(row, QFormLayout.LabelRole)
        label = label_item.widget() if label_item else None
        if isinstance(label, QLabel):
            label.setMinimumWidth(FORM_LABEL_WIDTH)
    def apply(item):
        if item is None:
            return
        widget = item.widget()
        nested = item.layout()
        if widget is not None:
            if isinstance(widget, (QLineEdit, QComboBox, QAbstractSpinBox, QPushButton)):
                widget.setMinimumHeight(FORM_CONTROL_HEIGHT)
            elif isinstance(widget, QLabel) and widget.objectName() in (
                    'packageBuildInfo', 'packageSelectionInfo', 'packageReadinessSummary'):
                widget.setMinimumHeight(FORM_CONTROL_HEIGHT)
                widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            return
        if nested is not None:
            for index in range(nested.count()):
                apply(nested.itemAt(index))
    for index in range(layout.rowCount()):
        apply(layout.itemAt(index, QFormLayout.FieldRole))

def simplify(panel,form,*,source,project_type,name,version,publisher,icon_path,advanced_fields):
    # Fill the available page width instead of leaving an oversized empty strip.
    panel.setMaximumWidth(16777215)
    form.setContentsMargins(14,12,14,12)
    form.setHorizontalSpacing(18)
    form.setVerticalSpacing(FORM_ROW_SPACING)
    form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    card=QFrame()
    card.setObjectName('workSurface')
    row=QHBoxLayout(card)
    row.setContentsMargins(14,12,14,12)
    preview=QLabel()
    preview.setFixedSize(64,64)
    preview.setObjectName('packageIconPreview')
    preview.setAlignment(Qt.AlignCenter)
    preview.setToolTip('Kaynak projede bulunan uygulama simgesi')
    row.addWidget(preview)
    texts=QVBoxLayout()
    texts.setSpacing(4)
    title=QLabel('Yeni paket')
    title.setObjectName('heading')
    title.setStyleSheet('font-size: 17px; font-weight: 600;')
    title.setTextFormat(Qt.PlainText)
    title.setWordWrap(True)
    texts.addWidget(title)
    # Move the existing detected-technology label; worker updates still reach it.
    old=form.takeRow(project_type)
    if old.labelItem and old.labelItem.widget():old.labelItem.widget().deleteLater()
    texts.addWidget(project_type)
    technology_hint=QLabel()
    technology_hint.setObjectName('packageTechnologyHelp')
    technology_hint.setWordWrap(True)
    technology_hint.setToolTip('Teknolojinin ne işe yaradığını açıklar; paketleme başarısını garanti etmez.')
    texts.addWidget(technology_hint)
    detail=QLabel()
    detail.setObjectName('subtitle')
    detail.setWordWrap(True)
    texts.addWidget(detail)
    row.addLayout(texts,1)
    form.insertRow(1,card)
    advanced=QFrame()
    advanced.setObjectName('packageAdvancedSettings')
    fields=QFormLayout(advanced)
    fields.setContentsMargins(12,8,12,10)
    fields.setHorizontalSpacing(18)
    fields.setVerticalSpacing(FORM_ROW_SPACING)
    fields.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    icon_selection_preview=QLabel()
    icon_selection_preview.setObjectName('packageSelectedIconPreview')
    icon_selection_preview.setFixedSize(48,48)
    icon_selection_preview.setAlignment(Qt.AlignCenter)
    icon_selection_preview.setToolTip('Seçili uygulama simgesi önizlemesi')
    descriptions={
        'Python başlangıç dosyası (isteğe bağlı)':('Python giriş dosyası','Otomatik seçilir. Gerekiyorsa proje içindeki .py yolunu yazın.'),
        'Derleme tarifi / .NET projesi':('Derlenecek proje / tarif','Otomatik seçim önerilir. Birden fazla proje varsa hedefi seçin.'),
        'Tarif durumu':('Seçim bilgisi','Gerekli seçimler ve otomatik bulunan giriş bilgisi.'),
        'Derleme yöntemi ve beklenen çıktı':('Paketleme bilgisi','Tanıma sonucu ön bilgidir; tarif ve bağımlılıklar derlemede doğrulanır.'),
        'Yayıncı adı':('Yayıncı','GitHub depo sahibi veya yerel yayıncı. Gerekiyorsa değiştirin; dijital imza kimliği ayrıdır.'),
        'Proje web adresi (HTTPS)':('Web adresi','Proje sitesi veya GitHub deposu. HTTPS adresi yazabilirsiniz.'),
        'Kalıcı uygulama kimliği':('Güncelleme kimliği','Önceki sürümün AppId değerini koruyun. Yeni projede otomatik belirlenir.'),
        'Kurulum lisansı':('Lisans · isteğe bağlı','Kurulumda gösterilecek TXT/RTF metni. Boş bırakılabilir.'),
        'Uygulama simgesi':('Simge · otomatik veya özel','ICO, PNG veya SVG seçebilirsiniz. Boşsa proje simgesi, bulunamazsa varsayılan kullanılır.')}
    for field in advanced_fields:
        moved=form.takeRow(field)
        label=moved.labelItem.widget() if moved.labelItem else None
        value=moved.fieldItem.widget() or moved.fieldItem.layout()
        if label:
            heading,hint=descriptions.get(label.text(),(label.text(),''))
            label.setText(heading)
            label.setToolTip(hint)
            if hint:
                label.setText(heading+' ⓘ')
                if moved.fieldItem.widget():moved.fieldItem.widget().setToolTip(hint)
            if heading.startswith('Simge ·') and isinstance(value, QHBoxLayout):
                value.insertWidget(1, icon_selection_preview)
            fields.addRow(label,value)
        else:fields.addRow(value)
    # The original QLabel is kept live for worker updates, but gets the same
    # input-like surface treatment as the other advanced form fields.
    for index in range(fields.rowCount()):
        label_item = fields.itemAt(index, QFormLayout.LabelRole)
        field_item = fields.itemAt(index, QFormLayout.FieldRole)
        if (label_item and field_item and label_item.widget() and
                label_item.widget().text().startswith('Paketleme bilgisi')):
            info = field_item.widget()
            if isinstance(info, QLabel):
                info.setObjectName('packageBuildInfo')
                info.setMinimumHeight(FORM_CONTROL_HEIGHT)
                info.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
                info.setMinimumWidth(0)
                info.setContentsMargins(10,7,10,7)
                info.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
                info.setWordWrap(True)
            break
    # Explanatory rows use aligned surfaces rather than a mismatched short label.
    for index in range(fields.rowCount()):
        field_item = fields.itemAt(index, QFormLayout.FieldRole)
        widget = field_item.widget() if field_item else None
        if isinstance(widget, QLabel) and widget is not project_type:
            if widget.objectName() != 'packageBuildInfo':
                widget.setObjectName('packageSelectionInfo')
            widget.setWordWrap(True)
            widget.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
            widget.setContentsMargins(10, 7, 10, 7)
    standardize_form_controls(fields)
    toggle=QPushButton('Gelişmiş paket ayarları')
    toggle.setObjectName('packageAdvancedToggle')
    toggle.setProperty('navigationOnly',True)
    toggle.setCheckable(True)
    toggle.setToolTip('Yayıncı, simge, lisans, güncelleme kimliği ve derleme ayrıntıları.')
    toggle.toggled.connect(advanced.setVisible)
    form.addRow(toggle)
    form.addRow(advanced)
    advanced.hide()
    standardize_form_controls(form)
    source.setToolTip('Yerel klasör, ZIP veya GitHub depo adresi. Dosya/klasör sürükleyip bırakabilirsiniz.')
    name.setToolTip('EXE ve kurulumda görünecek uygulama adı. Değiştirebilirsiniz.')
    version.setToolTip('Proje sürümünden bulunur. Sürümü değiştirebilirsiniz (örn. 1.2.3-beta.1); yayın sırasında uyumluluk ayrıca doğrulanır.')
    def decode_icon_bytes(image_bytes, suffix):
        """Render a larger ICO layer rather than scaling its first tiny frame."""
        if suffix == '.svg':
            from PySide6.QtSvg import QSvgRenderer
            from PySide6.QtGui import QPainter
            renderer=QSvgRenderer(QByteArray(image_bytes))
            if not renderer.isValid():return QPixmap()
            pix=QPixmap(128,128)
            pix.fill(Qt.transparent)
            painter=QPainter(pix)
            renderer.render(painter)
            painter.end()
            return pix
        if suffix == '.ico':
            from icon_preview_data import best_ico_png
            best=best_ico_png(image_bytes, 96)
            if best:
                pix=QPixmap()
                if pix.loadFromData(best):return pix
            # For BMP-only ICO files, scan all Qt decoder frames and use
            # the largest available instead of relying on frame zero.
            buffer=QBuffer()
            buffer.setData(QByteArray(image_bytes))
            if buffer.open(QIODevice.ReadOnly):
                reader=QImageReader(buffer, b'ico')
                biggest=QImage()
                count=max(1,min(reader.imageCount(),256))
                for index in range(count):
                    if index and not reader.jumpToImage(index):continue
                    current=reader.read()
                    if not current.isNull() and current.width()*current.height()>biggest.width()*biggest.height():
                        biggest=current
                if not biggest.isNull():return QPixmap.fromImage(biggest)
        pix=QPixmap()
        pix.loadFromData(image_bytes)
        return pix

    def selected_icon():
        """Preview bounded icon bytes from a safe local file or source ZIP."""
        raw_icon=icon_path.text().strip()
        if not raw_icon:
            return QPixmap()
        source_path=Path(source.text().strip()).expanduser()
        candidate=Path(raw_icon).expanduser()
        if candidate.is_absolute():
            resolved=candidate
        elif source_path.is_dir():
            from project_roots import resolve_project_root
            from local_source_prepare import _path_has_link_component
            root=resolve_project_root(source_path)
            resolved=root/candidate
            if _path_has_link_component(resolved) or not resolved.resolve().is_relative_to(root.resolve()):
                return QPixmap()
        else:
            resolved=None
        if resolved is not None and resolved.is_file() and resolved.stat().st_size<=2*1024*1024:
            return decode_icon_bytes(resolved.read_bytes(), resolved.suffix.lower())
        if not (source_path.is_file() and is_zipfile(source_path)):
            return QPixmap()
        from project_roots import zip_project_entries
        member=PurePosixPath(raw_icon.replace('\\','/'))
        if member.is_absolute() or '..' in member.parts or member.suffix.lower() not in ('.ico','.png','.svg'):
            return QPixmap()
        with ZipFile(source_path) as archive:
            _, entries=zip_project_entries(archive)
            item=entries.get(member)
            if item is None or item.file_size>2*1024*1024 or item.flag_bits&1:
                return QPixmap()
            image_bytes=archive.read(item)
        return decode_icon_bytes(image_bytes, member.suffix.lower())

    def refresh(*_):
        title.setText((name.text().strip() or 'Yeni paket')+
                      (' · '+version.text().strip() if version.text().strip() else ''))
        technology=project_type.text().strip()
        technology_hint.setText(technology_description(technology) if technology else '')
        detail.setText(('Yayıncı: '+publisher.text().strip()+' · ' if publisher.text().strip() else '')+
                       ('Simge bulundu' if icon_path.text().strip() else 'Simge otomatik seçilecek'))
        from visual_identity import icon
        artwork=icon('package','#5897dc').pixmap(128,128)
        try:
            detected=selected_icon()
            if not detected.isNull():
                artwork=detected.scaled(60,60,Qt.KeepAspectRatio,Qt.SmoothTransformation)
        except (OSError,ValueError,RuntimeError,KeyError):
            pass  # An invalid preview never prevents a package operation.
        preview.setPixmap(artwork)
        icon_selection_preview.setPixmap(artwork.scaled(44,44,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        preview.setToolTip(icon_path.text() or 'Proje simgesi otomatik aranır; bulunamazsa varsayılan kullanılır.')
    for field in (name,version,publisher,icon_path):field.textChanged.connect(refresh)
    refresh()
    return refresh,toggle
