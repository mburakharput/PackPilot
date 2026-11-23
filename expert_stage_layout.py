"""One stage surface; existing handlers and evidence gates remain authoritative."""
from PySide6.QtCore import Qt, QSize
from editor_form_standard import normalize_editor_form
from PySide6.QtGui import QPixmap, QIcon, QPainter, QPainterPath, QPen, QColor
from PySide6.QtWidgets import (QWidget, QLabel, QPushButton, QVBoxLayout,
                              QHBoxLayout, QGridLayout, QFormLayout, QScrollArea, QFrame, QSizePolicy, QComboBox, QLineEdit, QCheckBox, QFileDialog)

# Storage indices are retained for legacy handlers. Visible order is the catalog order.
STAGES = (
    (1, 'expert-source', 'Kaynak Yönetimi', 'Kaynağı alın ve dosyaları kontrol edin.'),
    (0, 'expert-config', 'Proje Yapılandırması', 'Uygulama kaydı ve derleme tarifini düzenleyin.'),
    (7, 'expert-customize', 'Paket Yapılandırması', 'Paket kimliği, görünüm, kurulum ve çıktı ayarlarını yönetin.'),
    (2, 'expert-test', 'Proje Testleri', 'Kaynak kod testlerini çalıştırın ve sonuçlarını doğrulayın.'),
    (3, 'expert-build', 'Derleme Merkezi', 'Test edilmiş kaynaktan ortak motorla derleyin.'),
    (4, 'expert-package', 'Paketleme Merkezi', 'Çıktıyı, dosya bütünlüğünü ve bağlı kanıtları inceleyin.'),
    (5, 'expert-sign', 'İmza ve Güvenlik', 'Mevcut anahtarı koruyun; yalnız doğrulanmış paketi imzalayın.'),
    (6, 'expert-release', 'GitHub Yayını', 'Önce hazırlık, ardından taslak ve uzak doğrulama; son yayın ayrı açık onay ister.'),
)


def disclosure_title(title, expanded=False):
    """One chevron vocabulary across the seven stage tool groups."""
    return title + ('  ▴' if expanded else '  ▾')


# The seven stages use one consistent instructional contract. The instructions
# describe the current stage only; they never count preparation as evidence.
STAGE_GUIDANCE = {
    'expert-source': (
        'Kaynağı seç',
        'Yerel klasör veya ZIP/RAR/7z arşivi seçin; isterseniz GitHub kaynağını kullanın.',
        'Kaynak bütünlüğünü kontrol edin. Test, derleme ve yayın burada başlamaz.',
        'Kaynak hazırsa Proje Yapılandırması sekmesine geçin.',
    ),
    'expert-config': (
        'Proje bilgilerini doğrula',
        'Önceki aşamada seçilen kaynağın teknolojisini, giriş dosyasını ve derleme tarifini inceleyin.',
        'Yayıncıyı ve uygulama kimliğini kontrol edin. Hedef sürümü Paket Yapılandırması’nda belirleyin.',
        'Proje hazırsa Paket Yapılandırması aşamasına geçin.',
    ),
    'expert-customize': (
        'Paket tercihlerini ayarla',
        'Seçilen hedef sürümü, kurulum tercihlerini ve çıktı klasörünü düzenleyin.',
        'Desteklenmeyen tercihler derlemeden önce açıklanır; kaynak aslına dokunulmaz.',
        'Kaydedip Proje Testleri aşamasına geçin.',
    ),
    'expert-test': (
        'Testleri çalıştır ve kanıtı incele',
        'Yapılandırılan projenin testlerini mevcut ortak test motoruyla çalıştırın.',
        'Sonuç, atlanan testler ve süreç çıkış kodunu kontrol edin; eksik kanıt başarı değildir.',
        'Test kanıtı doğrulandıysa Derleme Merkezi sekmesine geçin.',
    ),
    'expert-build': (
        'EXE derle',
        'Test edilen proje ve mevcut derleme tarifini kullanın; yeni kaynak seçmeniz gerekmez.',
        'EXE derlemesini başlatın ve çıktıyı gerçek derleme kanıtıyla doğrulayın.',
        'EXE hazırsa Paketleme Merkezi sekmesinde dağıtım biçimini seçin.',
    ),
    'expert-package': (
        'Paket biçimini seç',
        'Windows Setup, taşınabilir paket veya otomatik seçimi belirleyin.',
        'Önceki aşamalardaki kaynak ve proje bilgilerini kullanarak paketi hazırlayın; eksikler varsa ilgili aşamaya dönün.',
        'Paket ve hash kanıtları hazırsa İmza ve Güvenlik sekmesine geçin.',
    ),
    'expert-sign': (
        'Paketi doğrula ve imzala',
        'Mevcut güvenilir imza anahtarını ve seçili uygulamanın kimliğini doğrulayın.',
        'Yalnız doğrulanmış paketi imzalayın; imzayı ve dosya özetini bağımsız denetleyin.',
        'İmzalı paket hazırsa isteğe bağlı olarak GitHub Yayını sekmesine geçin.',
    ),
    'expert-release': (
        'Yayını hazırla',
        'İmzalı ve doğrulanmış paketin hedef deposunu, sürümünü ve dosya özetlerini inceleyin.',
        'Önce taslak ve uzak doğrulamayı tamamlayın; doğrudan yayın yapmayın.',
        'Gerçek yayın yalnız somut dosyalara bağlı ayrı açık nihai onayla başlar.',
    ),
}


def add_stage_guidance(container, route):
    """A compact purpose line and optional help, never a large instruction wall."""
    guide = QFrame()
    guide.setObjectName('expertStageGuidance')
    steps = QVBoxLayout(guide)
    steps.setContentsMargins(12, 8, 12, 8)
    steps.setSpacing(6)
    heading, first, second, next_step = STAGE_GUIDANCE[route]
    title = QLabel('BU AŞAMADA · ' + heading)
    title.setObjectName('expertStageGuidanceTitle')
    title.setWordWrap(True)
    steps.addWidget(title)
    disclosure = QPushButton('Ne yapacağım?  ▾')
    disclosure.setObjectName('expertGuidanceDisclosure')
    disclosure.setProperty('buttonRole', 'compact')
    details = QWidget()
    details_layout = QVBoxLayout(details)
    details_layout.setContentsMargins(0, 0, 0, 0)
    for number, instruction in enumerate((first, second), 1):
        label = QLabel(f'{number}. {instruction}')
        label.setObjectName(f'expertStageInstruction{number}')
        label.setWordWrap(True)
        label.setTextFormat(Qt.PlainText)
        details_layout.addWidget(label)
    next_label = QLabel('SONRAKİ ADIM · ' + next_step)
    next_label.setObjectName('expertStageNextStep')
    next_label.setWordWrap(True)
    details_layout.addWidget(next_label)
    details.hide()
    disclosure.clicked.connect(lambda checked=False: (
        details.setVisible(not details.isVisible()),
        disclosure.setText('Yönergeleri gizle  ▴' if details.isVisible() else 'Ne yapacağım?  ▾')))
    steps.addWidget(disclosure, 0, Qt.AlignLeft)
    steps.addWidget(details)
    container.addWidget(guide)
    return guide


def button_grid(host, parent, buttons):
    grid = QGridLayout()
    grid.setSpacing(8)
    grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
    for index, button in enumerate(buttons):
        button.setParent(parent)
        from action_layout import _standardize_action_button
        _standardize_action_button(button)
        button.setToolTip(button.toolTip() or button.text())
        grid.addWidget(button, index // 2, index % 2)
        button.show()
    host._responsive_grids.append((grid, list(buttons)))
    return grid


class CrispProgressDot(QPushButton):
    """Draw completed checkmarks as DPI-scalable vector paths, not font glyphs."""
    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.property('completedStageDot'):
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.setPen(QPen(QColor('#ffffff'), 3.0, Qt.SolidLine,
                            Qt.RoundCap, Qt.RoundJoin))
        path = QPainterPath()
        x, y = self.width() / 2, self.height() / 2
        path.moveTo(x - 8, y + 0.5)
        path.lineTo(x - 2.5, y + 6)
        path.lineTo(x + 8, y - 6)
        painter.drawPath(path)


class StagePage(QWidget):
    """Keep primary actions and navigation outside the scrolling tool area."""
    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.height() < 300
        for label in getattr(self, '_compact_labels', ()):
            label.setVisible(not compact)

    def widget(self):
        return self._scroll.widget()

    def viewport(self):
        return self._scroll.viewport()

    def verticalScrollBar(self):
        return self._scroll.verticalScrollBar()


def create_stage(host, navigation, title, controls, *, extra=None, note=None):
    """The same stage-only surface for all seven steps; no persistent tabs."""
    from action_layout import _standardize_action_button
    index = len(host.stage_panels)
    _, route, name, hint = next(entry for entry in STAGES if entry[0] == index)
    number = next(i for i, entry in enumerate(STAGES, 1) if entry[0] == index)
    header = QPushButton(name)
    header.setObjectName('stageHeader')
    header.setCheckable(True)
    header.setProperty('navigationOnly', True)
    header.clicked.connect(lambda checked=False, r=route: host._navigation_activate_route(r))
    navigation.addWidget(header)

    page = StagePage()
    page.setObjectName('stageContent')
    outer = QVBoxLayout(page)
    outer.setContentsMargins(18, 10, 18, 10)
    outer.setSpacing(8)
    # One stable icon-and-title header across the seven expert stages.
    # Icons belong to the stage heading, never to the numbered progress circles.
    from expert_chooser_card import ExpertStageMark
    header_row = QHBoxLayout()
    header_row.setSpacing(11)
    theme = getattr(host, 'theme', None)
    stage_icon = ExpertStageMark(route, 44, dark=theme is None or theme.currentIndex() == 0)
    stage_icon.setObjectName('expertStageHeadingIcon')
    header_row.addWidget(stage_icon)
    heading = QLabel(name)
    heading.setObjectName('pageTitle')
    description = QLabel(hint if route != 'expert-source' else 'Kaynağı seçin, dosyaları hazırlayın ve doğrulayın.')
    description.setObjectName('expertStageSubtitle')
    description.setWordWrap(False)
    # The title and its description share one compact text column.
    if True:
        # Title and subtitle share a text column. The description is immediately
        # under the title, not under the icon or a separate outer-layout row.
        heading_column = QVBoxLayout()
        heading_column.setContentsMargins(0, 0, 0, 0)
        heading_column.setSpacing(2)
        heading_column.addWidget(heading)
        heading_column.addWidget(description)
        header_row.addLayout(heading_column)
    header_row.addStretch(1)
    if True:
        return_to_stages = QPushButton('Aşama seçimine dön')
        return_to_stages.setObjectName('expertSourceReturn')
        return_to_stages.setProperty('navigationOnly', True)
        return_to_stages.setProperty('buttonRole', 'compact')
        # Match the footer navigation buttons' *height* via the shared
        # standard, while retaining the longer label's own width.
        from action_layout import ACTION_HEIGHT
        return_to_stages.setFixedSize(208, ACTION_HEIGHT)
        return_to_stages.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        return_to_stages.clicked.connect(lambda checked=False: host._open_expert_overview())
        header_row.addWidget(return_to_stages)
    outer.addLayout(header_row)
    if True:
        # Equal-size anchors for the eight steps. Every connector fills exactly
        # the space BETWEEN circles, so neither captions nor circles drift.
        dots = QHBoxLayout()
        dots.setSpacing(0)
        dots.setContentsMargins(0, 0, 0, 0)
        compact_names = ('Kaynak', 'Proje', 'Paket ayarı', 'Test', 'Derleme',
                         'Paketleme', 'İmza', 'Yayın')
        for position, (_stage, destination, _label, _hint) in enumerate(STAGES, 1):
            step = QWidget(page)
            step.setObjectName('expertStageProgressItem')
            step.setFixedWidth(82)
            step.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            step_layout = QVBoxLayout(step)
            step_layout.setContentsMargins(0, 0, 0, 0)
            step_layout.setSpacing(4)
            dot = CrispProgressDot(str(position))
            dot.setObjectName('expertStageProgressDot')
            dot.setProperty('currentStageDot', position == number)
            dot.setProperty('completedStageDot', False)
            dot.setFixedSize(42, 42)
            dot.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            dot.setIcon(QIcon())
            dot.setText(str(position))
            dot.setToolTip(_label)
            dot.clicked.connect(lambda checked=False, r=destination:
                host._navigation_activate_route(r))
            step_layout.addWidget(dot, 0, Qt.AlignHCenter)
            caption = QLabel(compact_names[position - 1])
            caption.setObjectName('expertStageProgressCaption')
            caption.setProperty('currentStageCaption', position == number)
            caption.setAlignment(Qt.AlignCenter)
            caption.setToolTip(_label)
            caption.setFixedWidth(82)
            caption.setMinimumHeight(18)
            caption.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            step_layout.addWidget(caption, 0, Qt.AlignHCenter)
            dots.addWidget(step, 0)
            if position < len(STAGES):
                # A full-width line occupies the gap from this circle edge
                # to the next. Its vertical center is the circle's 21px axis.
                line_slot = QWidget(page)
                line_slot.setObjectName('expertStageProgressLineSlot')
                line_slot.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                line_layout = QVBoxLayout(line_slot)
                line_layout.setContentsMargins(0, 20, 0, 0)
                line_layout.setSpacing(0)
                line = QFrame(line_slot)
                line.setObjectName('expertStageProgressConnector')
                line.setFixedHeight(2)
                line.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                line.setProperty('completedConnector', False)
                line_layout.addWidget(line)
                line_layout.addStretch(1)
                dots.addWidget(line_slot, 1)
                step._right_line = line
            if not hasattr(page, '_progress_steps'):
                page._progress_steps = []
            page._progress_steps.append((dot, caption, step))
        outer.addLayout(dots)
        progress_divider = QFrame()
        progress_divider.setObjectName('expertSourceProgressDivider')
        progress_divider.setFrameShape(QFrame.HLine)
        progress_divider.setFixedHeight(1)
        outer.addWidget(progress_divider)

    scroll = QScrollArea()
    scroll.setObjectName('stagePageScroll')
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    panel = QWidget()
    content = QVBoxLayout(panel)
    content.setContentsMargins(0, 0, 4, 0)
    content.setSpacing(12)

    # The approved status card is shared by all seven stages.
    status_frame = QFrame()
    status_frame.setObjectName('expertStageStatusCard')
    status_layout = QVBoxLayout(status_frame)
    status_layout.setContentsMargins(14, 8, 14, 8)
    status_layout.setSpacing(4)
    status_heading = QLabel('KAYNAK KİMLİĞİ VE DURUM')
    status_heading.setObjectName('sectionEyebrow')
    content.addWidget(status_heading)
    status = QLabel('Kaynak seçin.')
    status.setObjectName('expertSourceStatusDetail')
    status.setWordWrap(True)
    status.setTextFormat(Qt.PlainText)
    status.setToolTip('Hazırlık bilgisi test, derleme, imza veya yayın kanıtı sayılmaz.')
    if True:
        # The selected app identity has the same treatment on every stage.
        identity_row = QHBoxLayout()
        identity_row.setSpacing(12)
        icon = QLabel()
        icon.setObjectName('expertSourceOriginalIcon')
        icon.setFixedSize(44, 44)
        icon.setAlignment(Qt.AlignCenter)
        identity_row.addWidget(icon)
        # A narrow vertical divider visually separates the application badge
        # from the app identity, as on the approved reference sketch.
        identity_separator = QFrame()
        identity_separator.setObjectName('expertSourceIdentityDivider')
        identity_separator.setFrameShape(QFrame.VLine)
        identity_separator.setFixedWidth(2)
        identity_separator.setFixedHeight(44)
        identity_row.addWidget(identity_separator)
        identity_text = QVBoxLayout()
        identity_text.setSpacing(3)
        source_title = QLabel('Kaynak seçilmedi')
        source_title.setTextFormat(Qt.PlainText)
        source_title.setWordWrap(True)
        source_title.setObjectName('expertSourceStatusTitle')
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(8)
        title_row.addWidget(source_title, 0)
        status_badge = QLabel('Kaynak seçilmedi')
        status_badge.setObjectName('expertSourceReadyBadge')
        title_row.addWidget(status_badge)
        title_row.addStretch(1)
        identity_text.addLayout(title_row)
        page._source_ready_badge = status_badge
        identity_text.addWidget(status)
        identity_row.addLayout(identity_text, 3)
        technical = QLabel('Sürüm: Henüz belirlenmedi\nTeknoloji: Henüz belirlenmedi\nGüncelleme ID: Henüz belirlenmedi')
        technical.setObjectName('expertSourceTechnicalMetadata')
        technical.setTextFormat(Qt.PlainText)
        technical.setWordWrap(True)
        # Only complementary metadata lives in the right column; the main
        # identity, version, technology and publisher remain on the left.
        # A compact column restores the approved card height/width.
        technical.setMinimumWidth(225)
        technical.setMaximumWidth(320)
        technical.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        # Preserve the existing read-only metadata QLabel as the authoritative
        # display model/tooltip, but render three compact, icon-led fact rows.
        # These icons use PackPilot's vector set; no platform emoji/font fallback.
        technical.hide()
        facts_panel = QWidget()
        facts_panel.setObjectName('expertSourceFactPanel')
        # Metadata is part of the same card, not a second dark tile.
        facts_panel.setAutoFillBackground(False)
        # Qt may allocate ZERO width to Ignored widgets when the title/status
        # expands. Reserve a readable facts column, but let it compress in
        # small windows without pushing the card past its viewport.
        facts_panel.setMinimumWidth(270)
        facts_panel.setMaximumWidth(430)
        facts_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        facts_layout = QVBoxLayout(facts_panel)
        facts_layout.setContentsMargins(8, 0, 0, 0)
        facts_layout.setSpacing(3)
        from visual_identity import icon as identity_fact_icon
        fact_labels = []
        for glyph in ('tag', 'package', 'key'):
            fact_row = QHBoxLayout()
            fact_row.setContentsMargins(0, 0, 0, 0)
            fact_row.setSpacing(7)
            glyph_label = QLabel()
            glyph_label.setObjectName('expertSourceFactIcon')
            glyph_label.setFixedSize(15, 15)
            glyph_label.setPixmap(identity_fact_icon(glyph, '#94B8DF').pixmap(14, 14))
            fact_row.addWidget(glyph_label)
            value = QLabel('Henüz belirlenmedi')
            value.setObjectName('expertSourceFactValue')
            value.setTextFormat(Qt.PlainText)
            value.setWordWrap(True)
            value.setMinimumWidth(0)
            value.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            fact_row.addWidget(value, 1)
            facts_layout.addLayout(fact_row)
            fact_labels.append(value)
        identity_row.addWidget(facts_panel, 2)
        page._source_technical_metadata = technical
        page._source_fact_labels = tuple(fact_labels)
        page._source_title_label = source_title
        status_layout.addLayout(identity_row)
        page._source_icon_label = icon
    content.addWidget(status_frame)

    areas_heading = QLabel('BU AŞAMANIN ALANLARI')
    areas_heading.setObjectName('expertSourceFieldsHeading')
    content.addWidget(areas_heading)
    # Stage 1 owns actual source inputs. Other stages show compact, read-only
    # context rows; editable settings and the original handlers remain in
    # their existing managed action pages and advanced drawer.
    context_rows = []
    if route not in ('expert-source', 'expert-config', 'expert-customize'):
        context_labels = {
            'expert-test': ('Test yöntemi', 'Test kapsamı', 'Test sonucu', 'Kanıt'),
            'expert-build': ('Kaynak sürümü', 'Hedef paket sürümü', 'Teknoloji', 'Giriş dosyası', 'Derleme tarifi', 'Derleme durumu'),
            'expert-package': ('Paket sürümü', 'Teknoloji', 'Paket kanıtı'),
            'expert-sign': ('Paket sürümü', 'Yayıncı', 'İmza anahtarı'),
            'expert-release': ('Hedef sürüm', 'Kaynak deposu', 'Yayın durumu'),
        }[route]
        # r49: use the *actual* Stage 2 form contract, not a similar-looking
        # QFrame/QGridLayout. Stage 2 uses 240 px captions, 12 px horizontal and
        # vertical spacing, and 520 x 44 px fields with no surrounding card.
        # Read-only summaries remain labels, preserving refresh_context bindings.
        context_form_widget = QWidget()
        context_form_widget.setObjectName('expertStageContextForm')
        context_form = QFormLayout(context_form_widget)
        context_form.setContentsMargins(0, 0, 0, 0)
        context_form.setHorizontalSpacing(12)
        context_form.setVerticalSpacing(12)
        context_form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        context_form.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)
        context_form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        for label_text in context_labels:
            caption = QLabel(label_text)
            caption.setObjectName('expertSourceFieldLabel')
            caption.setFixedWidth(240)
            value = QLabel('Henüz doğrulanmadı')
            value.setObjectName('expertStageContextValue')
            value.setFixedSize(520, 44)
            value.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            value.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
            value.setTextFormat(Qt.PlainText)
            value.setToolTip('Kaynak ve çalışma kanıtlarından gelen mevcut bilgi')
            context_form.addRow(caption, value)
            context_rows.append((label_text, value))
        normalize_editor_form(context_form, expert=True)
        content.addWidget(context_form_widget, 0, Qt.AlignLeft)
    # A single field slot. Stage 2 inserts its existing editable controls here;
    # the old read-only context boxes are intentionally not created twice.
    field_area = QWidget()
    field_area.setObjectName('expertStageFieldArea')
    field_layout = QVBoxLayout(field_area)
    field_layout.setContentsMargins(0, 0, 0, 0)
    field_layout.setSpacing(12)
    if route in ('expert-config', 'expert-customize', 'expert-package'):
        content.addWidget(field_area)
    # r217: approved inline expandable full-width bar; the 12 groups are
    # shown directly below it, not in a second window.
    analysis_panel = None
    analysis_toggle = None
    if route == 'expert-source':
        from source_intelligence_detail import SourceAnalysisPanel
        analysis_panel = SourceAnalysisPanel(page)
        analysis_toggle = analysis_panel.toggle
    guidance = None
    primary_widget = QWidget(field_area) if route == 'expert-customize' else QWidget()
    primary_widget.setObjectName('expertPrimaryActions')
    primary = QHBoxLayout(primary_widget) if route == 'expert-customize' else QVBoxLayout(primary_widget)
    primary.setContentsMargins(0, 0, 0, 0)
    primary.setSpacing(6)

    details_widget = QWidget()
    details_widget.setObjectName('expertStageDetails')
    details = QVBoxLayout(details_widget)
    details.setContentsMargins(0, 0, 0, 0)
    details.setSpacing(7)
    if route != 'expert-customize':
        primary_heading = QLabel('TEMEL İŞLEM')
        primary_heading.setObjectName('sectionEyebrow')
        content.addWidget(details_widget)
        if route != 'expert-source':
            content.addWidget(primary_heading)
            content.addWidget(primary_widget)
    if route == 'expert-source':
        hint_label = QLabel('Yerel kaynak dosyası, arşiv veya klasörü kaynak alanına sürükleyebilirsiniz.\nKaynak güvenlik kontrolünden geçmeden derleme başlamaz.')
        hint_label.setObjectName('expertSourceDropHint')
        hint_label.setWordWrap(True)
        content.addWidget(hint_label)

    toggle = None
    if route != 'expert-customize':
        toggle = QPushButton('Gelişmiş araçlar  ▾')
        toggle.setObjectName('expertAdvancedToggle')
        toggle.setProperty('navigationOnly', True)
        toggle.setProperty('buttonRole', 'action')
        toggle.setProperty('preserveWidth', True)
        toggle.setCheckable(True)
        toggle.setFixedSize(320, 44)
        _standardize_action_button(toggle)
        toggle.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        content.addWidget(toggle)
    advanced_widget = QWidget()
    advanced_widget.setObjectName('expertAdvancedTools')
    advanced = QVBoxLayout(advanced_widget)
    advanced.setContentsMargins(0, 4, 0, 4)
    advanced.setSpacing(6)
    content.addWidget(advanced_widget)
    advanced_widget.hide()

    def disclose(checked):
        advanced_widget.setVisible(checked)
        toggle.setText(('Gelişmiş araçlar  ▴' if checked else 'Gelişmiş araçlar  ▾'))
    if toggle is not None:
        toggle.toggled.connect(disclose)
    if extra is not None:
        (details if index in (1, 5) else advanced).addLayout(extra)
    if controls:
        advanced.addLayout(button_grid(host, advanced_widget, controls))
    if note:
        message = QLabel(note)
        message.setWordWrap(True)
        details.addWidget(message)
    content.addStretch(1)
    scroll.setWidget(panel)
    page._scroll = scroll
    page._compact_labels = ()
    outer.addWidget(scroll, 1)
    if route == 'expert-source':
        # Keep the analysis and primary controls visible even at 800×600.
        outer.addWidget(analysis_panel.frame)
        outer.addWidget(primary_heading)
        outer.addWidget(primary_widget)
    # All seven stages retain the same scroll/content hierarchy. Stage 2's
    # primary operation follows its form; stages 3–7 now do exactly the same.
    # Do not pull the action below the scroll area, which caused the r48 mismatch.

    footer = QHBoxLayout()
    footer.setSpacing(6)
    back = QPushButton('Geri')
    back.setObjectName('expertBackToStages')
    back.setProperty('buttonRole', 'navigation')
    back.setProperty('navigationOnly', True)
    _standardize_action_button(back)
    back.clicked.connect(lambda checked=False: host._open_expert_overview())
    # Back is already in the page header: do not display it twice.
    back.hide()
    for label, destination in (
        ('Önceki aşama', STAGES[number-2][1] if number > 1 else None),
        ('Sonraki aşama', STAGES[number][1] if number < len(STAGES) else None),
    ):
        button = QPushButton(label)
        button.setProperty('buttonRole', 'navigation')
        button.setProperty('navigationOnly', True)
        button.setProperty('navigationAvailable', destination is not None)
        button.setEnabled(destination is not None)
        if label == 'Sonraki aşama':
            # Ordinary QPushButton painting: no legacy word-wrap event filter.
            button.setObjectName('expertSourceNext')
            button.setText('Sonraki aşama   →')
            button.setIcon(QIcon())
            button.setFixedSize(192, 44)
            button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            button.setToolTip('Önce bu aşamanın işlemini başarıyla tamamlayın')
            button.setEnabled(False)
        else:
            _standardize_action_button(button)
        if destination:
            button.clicked.connect(lambda checked=False, r=destination: host._navigation_activate_route(r))
        if label == 'Sonraki aşama':
            page._next_stage_button = button
            footer.addStretch(1)
        footer.addWidget(button)
    outer.addLayout(footer)
    host.stage_stack.addWidget(page)
    host.stage_panels.append((header, page))
    host.stage_titles.append(name)
    host.stage_hints.append(hint)
    host._expert_stage_sections[index] = dict(route=route, details=details, primary=primary,
        advanced=advanced, advanced_widget=advanced_widget, status=status, toggle=toggle,
        guidance=guidance, heading=heading, description=description,
        field_area=field_area, field_layout=field_layout, details_widget=details_widget,
        source_icon=getattr(page, '_source_icon_label', None),
        source_title=getattr(page, '_source_title_label', None),
        source_badge=getattr(page, '_source_ready_badge', None),
        technical_metadata=getattr(page, '_source_technical_metadata', None),
        technical_lines=getattr(page, '_source_fact_labels', None),
        progress_steps=getattr(page, '_progress_steps', []),
        next_stage_button=getattr(page, '_next_stage_button', None),
        context_rows=context_rows, analysis_toggle=analysis_toggle,
        analysis_panel=analysis_panel)


def finish_stages(host):
    """Merge managed controls into each stage, with one place per operation."""
    sections = host._expert_stage_sections
    for index, route, _, _ in STAGES:
        section = sections[index]
        page = host.expert_action_pages.get(route)
        if page is None:
            from package_customization_panel import install_panel
            install_panel(host, section['field_layout'], section['primary'],
                          actions_widget=section['primary'].parentWidget())
            continue
        section['advanced'].addWidget(page)
        page.show()
        primary_actions = {
            0: ('project-settings',), 2: ('test',),
            3: ('build',), 4: ('import-package',), 5: ('sign',), 6: ('plan',),
        }.get(index, ())
        buttons = [b for b in page.findChildren(QPushButton)
                   if b.property('expertAction') in primary_actions]
        if index == 0:
            # Stage 2 uses the existing editable profile directly. The old
            # 'Uygulama Kaydını Aç' action only navigated to another screen;
            # keep that action in Advanced tools, not as the basic operation.
            legacy_record_buttons = buttons[:]
            for legacy in legacy_record_buttons:
                for grid, members in host._responsive_grids:
                    if legacy in members:
                        grid.removeWidget(legacy)
                        members.remove(legacy)
                legacy.setObjectName('secondaryButton')
                legacy.setFixedSize(320, 44)
                section['advanced'].addWidget(legacy)
            validate_button = QPushButton('Yapılandırmayı doğrula')
            validate_button.setObjectName('expertConfigValidate')
            validate_button.setToolTip('Mevcut proje alanlarını kontrol et; derleme veya yayın başlatmaz.')
            validate_button.clicked.connect(host._validate_expert_configuration)
            buttons = [validate_button]
        if index == 2 and buttons:
            # The main control tests the selected local source or the managed job.
            # Windows test planning, results and observations remain in Advanced.
            buttons[0].setText('Testleri çalıştır')
            buttons[0].setToolTip('Seçili yerel kaynağın veya yönetilen işin testlerini çalıştır.')
        if index == 1:
            buttons = [host.go]
            host.go.setText('Kaynağı kontrol et')
            host.go.setFixedSize(320, 44)
        if index == 5:
            # The actual managed-job signing operation is primary. Key setup
            # is a prerequisite/maintenance action, never the blue main CTA.
            buttons[0].setText('Son derlemeyi imzala')
            buttons[0].setToolTip('Bu oturumdaki son doğrulanmış derlemeyi imzala; paket bulunmazsa kurtarma seçeneği sun.')
            previous_sign = QPushButton('Önceki derlemeyi seç')
            previous_sign.setObjectName('expertSignPreviousBuildButton')
            previous_sign.setToolTip('Mevcut EXE/ZIP dosyasını ve kalıcı derleme makbuzunu doğrulayarak imzala.')
            previous_sign.clicked.connect(lambda checked=False: host._sign_package('previous'))
            external_sign = QPushButton('Dış paketi imzala')
            external_sign.setObjectName('expertSignExternalPackageButton')
            external_sign.setToolTip('Kayıtlı olmayan bir EXE/ZIP dosyasını yalnızca yerel Ed25519 ile imzala.')
            external_sign.clicked.connect(lambda checked=False: host._sign_package('external'))
            section['signing_method_buttons'] = (previous_sign, external_sign)
            for grid, members in host._responsive_grids:
                if host.sign_register_button in members:
                    grid.removeWidget(host.sign_register_button)
                    members.remove(host.sign_register_button)
            host.sign_register_button.setObjectName('secondaryButton')
            host.sign_register_button.setFixedSize(320, 44)
            section['advanced'].addWidget(host.sign_register_button)
            reason = QLabel('İmzalamak için kayıtlı anahtar ve doğrulanmış paket gerekir.')
            reason.setObjectName('expertSigningRequirement')
            reason.setWordWrap(True)
            section['signing_requirement'] = reason
        if index == 4:
            # The old dialog is no longer a prerequisite for Expert Mode.
            # Source is selected in 1, metadata in 2, build preferences in 4;
            # only output selection and the actual package action live in 5.
            package_format = QComboBox()
            package_format.setObjectName('expertPackageOutputFormat')
            package_format.setAccessibleName('Paketleme çıktı biçimi')
            package_format.addItem('Otomatik seçim', 'auto')
            package_format.addItem('Windows kurulum dosyası (Setup.exe)', 'setup')
            package_format.addItem('Taşınabilir paket (Portable)', 'portable')
            package_format.setFixedSize(520, 44)
            # configured_output_root is strict for builds; startup_output_root
            # is the safe read-only UI fallback when a build folder was deleted.
            from output_paths import desktop_path, startup_output_root
            from pathlib import Path
            desktop = desktop_path()
            target = startup_output_root() or ((desktop if desktop.is_dir() else Path.home()) / 'Package-Pilotage-Ciktilar')
            folder = QLineEdit(str(target))
            folder.setObjectName('expertPackageOutputFolder')
            folder.setFixedSize(424, 44)
            folder.setProperty('automaticOutputFolder', str(target))
            browse = QPushButton('Seç…')
            browse.setObjectName('expertPackageChooseOutputFolder')
            browse.setAccessibleName('Klasör seç')
            browse.setToolTip('Paketin kaydedileceği klasörü seç')
            browse.setFixedSize(88, 44)
            browse.setMinimumWidth(88)
            browse.setMaximumWidth(88)
            browse.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            if startup_output_root() is not None:
                folder.setReadOnly(True)
                browse.setEnabled(False)
                browse.setToolTip('Ortak hedefi Ayarlar → Geliştirici Profili bölümünden değiştirin')
            browse.clicked.connect(lambda checked=False, field=folder:
                field.setText(QFileDialog.getExistingDirectory(host, 'Paket klasörünü seç', field.text()) or field.text()))
            output_row = QHBoxLayout()
            output_row.setContentsMargins(0, 0, 0, 0)
            output_row.setSpacing(8)
            output_row.addWidget(folder, 0, Qt.AlignLeft)
            output_row.addWidget(browse, 0, Qt.AlignLeft)
            output_widget = QWidget()
            output_widget.setObjectName('expertPackageOutputFolderRow')
            output_widget.setFixedSize(520, 44)
            output_widget.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            output_widget.setLayout(output_row)
            settings = QWidget()
            settings.setObjectName('expertPackageStageSettings')
            settings_form = QFormLayout(settings)
            settings_form.setContentsMargins(0, 0, 0, 0)
            settings_form.setHorizontalSpacing(12)
            settings_form.setVerticalSpacing(12)
            settings_form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            settings_form.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)
            settings_form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
            for label_text, field in (('Çıktı biçimi', package_format), ('Kaydedilecek klasör', output_widget)):
                label = QLabel(label_text)
                label.setObjectName('expertSourceFieldLabel')
                label.setFixedWidth(240)
                settings_form.addRow(label, field)
            normalize_editor_form(settings_form, expert=True)
            section['field_layout'].addWidget(settings)
            host.expert_package_output_folder = folder
            section['package_format_choice'] = package_format
            package_format.currentIndexChanged.connect(lambda _index: refresh_context(host))
            prepare = QPushButton('Paketi hazırla')
            prepare.setObjectName('expertPackagePrepareButton')
            prepare.setToolTip('İlk aşamada seçilen kaynak ve ikinci aşamadaki proje ayarlarıyla paketi hazırla; başlamadan açık onay iste.')
            prepare.clicked.connect(host._start_expert_stage_package)
            buttons = [prepare]
            # Existing receipt, hash and test-evidence inspection is retained
            # in this stage, but not confused with the create-package action.
            review = host.local_package_review
            for grid, members in host._responsive_grids:
                if review in members:
                    grid.removeWidget(review)
                    members.remove(review)
            review.setText('Paket ve kanıt durumunu incele')
            review.setObjectName('secondaryButton')
            review.setFixedSize(320, 44)
            section['advanced'].addWidget(review)
            review.show()
        if index == 6:
            prepare_release = QPushButton('Bu paketle yayına hazırlan')
            prepare_release.clicked.connect(host._open_release_preparation)
            buttons = [prepare_release, host.release_inspect_button]
        # Remove moved controls from their old responsive grid as well as layout.
        for button in buttons:
            for grid, members in host._responsive_grids:
                if button in members:
                    grid.removeWidget(button)
                    members.remove(button)
            button.setObjectName('expertSourcePrimaryAction' if button is buttons[0] else 'secondaryButton')
            button.setFixedSize(320, 44)
            button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        # Two identical primary controls, with any additional existing actions
        # in the following row. This avoids a QGridLayout cell collision when
        # a non-source stage has multiple primary handlers.
        toggle = section['toggle']
        old = toggle.parentWidget().layout()
        if old is not None:
            old.removeWidget(toggle)
        toggle.setObjectName('expertSourceAdvancedInline')
        if hasattr(toggle, '_caption_filter'):
            toggle.removeEventFilter(toggle._caption_filter)
        toggle.setFixedSize(320, 44)
        toggle.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        if buttons:
            first = buttons[0]
            first.setParent(host.stage_panels[index][1])
            action_row.addWidget(first)
            first.show()
        action_row.addWidget(toggle)
        action_row.addStretch(1)
        section['primary'].addLayout(action_row)
        toggle.show()
        if len(buttons) > 1:
            section['primary'].addLayout(button_grid(host, host.stage_panels[index][1], buttons[1:]))
        if index == 5:
            # Keep all three signing methods visible beside the main action,
            # without a blocking QInputDialog method selection.
            sign_method_row = QHBoxLayout()
            sign_method_row.setSpacing(8)
            for method_button in section['signing_method_buttons']:
                method_button.setObjectName(method_button.objectName())
                method_button.setFixedSize(320, 44)
                method_button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
                sign_method_row.addWidget(method_button)
            sign_method_row.addStretch(1)
            section['primary'].addLayout(sign_method_row)
            section['primary'].addWidget(section['signing_requirement'])
    # Old stage-specific explanatory/details panels were previously inserted
    # above the primary action and underneath the new context summary, causing
    # a second, unbounded form to appear. Keep them reachable in Advanced tools.
    # Stage 1 has its real source selection form in details; never move that.
    for stage_index, section in sections.items():
        if stage_index in (0, 1):
            continue
        old_details = section['details_widget']
        section['advanced'].insertWidget(0, old_details)
    # Signing and source preparation belong to their own stages, even when they
    # were historically reachable from the release page.
    for destination, buttons in (
        (3, [host.candidate_pipeline_button]),
        (5, [host.managed_sign_button, host.bridge_sign_button]),
        (6, [host.local_delivery_button, host.local_delivery_retry, host.local_binary_patch_exe_button]),
        (1, [host.local_cleanup_button]),
    ):
        for button in buttons:
            for grid, members in host._responsive_grids:
                if button in members:
                    grid.removeWidget(button)
                    members.remove(button)
        section = sections[destination]
        section['advanced'].addLayout(button_grid(host, section['advanced_widget'], buttons))
    # The source stage's advanced drawer is an index, not a second sprawling
    # source form. Preserve legacy callbacks but keep each family collapsed.
    source = sections[1]
    advanced = source['advanced']
    source_group_descriptions = {
        'GitHub bağlantısı ve kaynak ayrıntıları':
            'Depo eşleştirme, sürüm ve kaynak kimliği',
        'Kaynak alma ve doğrulama araçları':
            'Kaynak alma, iş klasörü ve doğrulama',
        'Değişiklik inceleme ve Pull Request':
            'Değişiklik karşılaştırma ve PR hazırlığı',
        'Bakım ve geçici dosyalar':
            'İş klasörleri ve güvenli bakım işlemleri',
    }

    def advanced_group(title, identifier):
        # A single calm, full-width accordion row. The existing tools and
        # callbacks stay inside the original disclosure body.
        frame = QFrame()
        frame.setObjectName('expertSourceToolGroup')
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = QWidget(frame)
        header.setObjectName('expertSourceToolHeader')
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(8, 0, 10, 0)
        header_layout.setSpacing(10)
        disclosure = QPushButton(disclosure_title(title))
        disclosure.setObjectName('expertSourceToolDisclosure')
        disclosure.setCheckable(True)
        disclosure.setProperty('navigationOnly', True)
        disclosure.setAccessibleName(title)
        disclosure.setToolTip(source_group_descriptions[title])
        disclosure.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        header_layout.addWidget(disclosure, 0)
        description = QLabel(source_group_descriptions[title])
        description.setObjectName('expertSourceToolDescription')
        description.setToolTip(source_group_descriptions[title])
        description.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        header_layout.addWidget(description, 1)
        layout.addWidget(header)
        body = QWidget()
        body.setObjectName(identifier)
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(14, 10, 14, 12)
        body_layout.setSpacing(10)
        body.hide()
        layout.addWidget(body)
        disclosure.toggled.connect(lambda checked, area=body, button=disclosure, name=title: (
            area.setVisible(checked),
            button.setText(disclosure_title(name, checked))))
        advanced.addWidget(frame)
        return body_layout

    # Take existing layouts and widgets without re-creating their connections.
    # We must move Qt layout items using the appropriate typed add method.
    def transfer(item, target):
        if item.widget() is not None:
            target.addWidget(item.widget())
        elif item.layout() is not None:
            nested = item.layout()
            nested.setParent(None)
            target.addLayout(nested)
        elif item.spacerItem() is not None:
            target.addItem(item.spacerItem())

    old_items = []
    while advanced.count():
        old_items.append(advanced.takeAt(0))
    connections = advanced_group('GitHub bağlantısı ve kaynak ayrıntıları', 'sourceConnectionTools')
    source_tools = advanced_group('Kaynak alma ve doğrulama araçları', 'sourceExtraTools')
    reviews = advanced_group('Değişiklik inceleme ve Pull Request', 'sourceReviewTools')
    maintenance = advanced_group('Bakım ve geçici dosyalar', 'sourceMaintenanceTools')
    # The managed action page is kept accessible but not initially expanded.
    for item in old_items:
        widget = item.widget()
        if widget is host.expert_action_pages['expert-source']:
            transfer(item, source_tools)
        else:
            transfer(item, maintenance)

    source_layout = source['details'].itemAt(0).layout()
    if source_layout is not None:
        current = connections
        while source_layout.count():
            item = source_layout.takeAt(0)
            widget = item.widget()
            if isinstance(widget, QLabel):
                heading = widget.text().strip()
                if heading == 'KAYNAK İŞLEMLERİ':
                    current = source_tools
                    widget.hide()
                    continue
                if heading.startswith('PULL REQUEST'):
                    current = reviews
                    widget.hide()
                    continue
            if widget in (host.local_cleanup_button,):
                transfer(item, maintenance)
            elif widget in (host.local_delivery_button, host.local_delivery_retry):
                # These two actions are already surfaced in GitHub Yayını.
                # Do not duplicate their buttons in the source drawer.
                continue
            else:
                transfer(item, current)
    # Source retrieval has one existing handler; the button moves, not copies.
    source_tools.addWidget(host.sync_button)
    # The old project packaging-settings button used to open a second,
    # competing editor. Stage 2 now owns these same detected fields and edits;
    # retain the legacy packaging engine, not the duplicate front door.
    for button in host.expert_action_pages['expert-config'].findChildren(QPushButton):
        if button.property('expertAction') == 'package-source':
            for grid, members in host._responsive_grids:
                if button in members:
                    grid.removeWidget(button)
                    members.remove(button)
            button.hide()
            button.setProperty('supersededAction', True)

    # Remove aliases of operations already visible through the existing stage controls.
    aliases = {'expert-source': {'cleanup'},
               'expert-sign': {'sign'},
               'expert-release': {'draft', 'verify-draft', 'publish'}}
    for route, actions in aliases.items():
        for button in host.expert_action_pages[route].findChildren(QPushButton):
            if button.property('expertAction') in actions:
                for grid, members in host._responsive_grids:
                    if button in members:
                        grid.removeWidget(button)
                        members.remove(button)
                button.hide()
                button.setProperty('supersededAction', True)
    # Publisher/profile editing belongs with configuration.
    sections[0]['advanced'].addWidget(host.source_advanced_toggle)
    sections[0]['advanced'].addWidget(host.source_advanced_panel)
    # Keep the four configuration utilities together as a balanced 2 × 2 grid.
    # The action buttons retain their existing signal connections; only their
    # Qt layout ownership is transferred. The publisher disclosure continues
    # to reveal the same publisher profile panel underneath this grid.
    config_section = sections[0]
    config_advanced = config_section['advanced']
    config_actions = host.expert_action_pages['expert-config']
    def config_action(label):
        # Stage-2's former primary action is reparented into its advanced
        # container earlier in finish_stages(). Searching only the original
        # action page then loses that existing button and crashes startup.
        for owner in (config_actions, config_section['advanced_widget']):
            for candidate in owner.findChildren(QPushButton):
                if candidate.text() == label:
                    return candidate
        raise RuntimeError(f'Missing configuration action: {label}')
    config_tools = (
        config_action('Test ve Derleme Tariflerini Denetle'),
        config_action('Derleme Tarifini Aç'),
        config_action('Uygulama Kaydını Aç'),
        host.source_advanced_toggle,
    )
    config_grid = QGridLayout()
    config_grid.setHorizontalSpacing(8)
    config_grid.setVerticalSpacing(8)
    config_grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
    for n, control in enumerate(config_tools):
        for previous_grid, members in host._responsive_grids:
            if control in members:
                previous_grid.removeWidget(control)
                members.remove(control)
        config_advanced.removeWidget(control)
        control.setParent(config_section['advanced_widget'])
        control.setFixedSize(320, 44)
        control.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        config_grid.addWidget(control, n // 2, n % 2)
        control.show()
    # Insert after the explanatory note, without introducing a redundant row.
    config_advanced.insertLayout(1, config_grid)
    # The project configuration tools remain two columns where space permits,
    # while the shared responsive-layout handler stacks them in narrow windows.
    host._responsive_grids.append((config_grid, list(config_tools)))
    # Former generic packaging form metadata is now owned by its stage.
    license_input = QLineEdit()
    license_input.setObjectName('expertPackageLicenseFile')
    license_input.setPlaceholderText('İsteğe bağlı; kaynak içindeki lisans dosyası')
    license_input.setFixedSize(520, 44)
    host.expert_package_license = license_input
    license_label = QLabel('Kurulum lisansı')
    license_label.setObjectName('expertSourceFieldLabel')
    license_label.setFixedWidth(240)
    license_form = QFormLayout()
    license_form.setContentsMargins(0, 0, 0, 0)
    license_form.setHorizontalSpacing(12)
    license_form.addRow(license_label, license_input)
    normalize_editor_form(license_form, expert=True)
    sections[0]['advanced'].addLayout(license_form)
    windowed = QCheckBox('Python uygulamasında konsol penceresini gizle')
    windowed.setObjectName('expertBuildWindowed')
    tools = QCheckBox('Gerekli derleme araçlarını yalnız geçici çalışma alanına indir')
    tools.setObjectName('expertBuildTemporaryTools')
    tools.setChecked(bool(host.config.get('allow_temporary_build_tools', False)))
    tools.setToolTip('Geçici derleme aracı izni; otomatik kurulum veya yayın başlatmaz.')
    host.expert_build_windowed = windowed
    host.expert_build_tools = tools
    sections[3]['advanced'].addWidget(windowed)
    sections[3]['advanced'].addWidget(tools)

    # The final operation is isolated, still wired to the original approval gate.
    publish = host.release_publish_button
    for grid, members in host._responsive_grids:
        if publish in members:
            grid.removeWidget(publish)
            members.remove(publish)
    final = QFrame()
    final.setObjectName('finalPublicationApproval')
    final_layout = QVBoxLayout(final)
    warning = QLabel('NİHAİ YAYIN · Hedef, sürüm ve dosya özetlerine bağlı ayrı açık onay gerekir.')
    warning.setWordWrap(True)
    final_layout.addWidget(warning)
    final_layout.addWidget(publish)
    sections[6]['advanced'].addWidget(final)
    # Use the existing managed publish gate from one visible final button.
    for button in host.expert_action_pages['expert-release'].findChildren(QPushButton):
        if button.property('expertAction') == 'publish':
            button.hide()
            button.setProperty('supersededAction', True)
    host.recovery_panel.job.textChanged.connect(lambda _: remember_job(host))
    host.app_choice.currentTextChanged.connect(lambda _: restore_job(host))
    host.version.textChanged.connect(lambda _: restore_job(host))
    host.signing_fingerprint.textChanged.connect(lambda _: refresh_context(host))
    refresh_context(host)


def refresh_build_context(host):
    from expert_build_summary import build_context
    section = getattr(host, '_expert_stage_sections', {}).get(3, {})
    fields = section.get('context_rows', {})
    if not fields or not hasattr(host, 'expert_profile_inputs'):
        return
    context = host._expert_profile_context()
    profile = dict(getattr(host, '_expert_detected_profile', {}))
    for key in ('recipe', 'entry', 'version'):
        field = host.expert_profile_inputs.get(key)
        if field is not None:
            profile[key] = field.text().strip()
    status = 'Derleme henüz başlatılmadı' if context[2] else 'Önce kaynak seçin'
    packager = ''
    if context == getattr(host, '_expert_build_operation_context', None):
        stages = {stage['number']: stage['status']
                  for stage in getattr(host, '_current_journal_stages', ())}
        build = stages.get(4)
        if build == 'Tamamlandı':
            status = ('Derleme ve paket bütünlüğü doğrulandı' if stages.get(5) == 'Tamamlandı'
                      else 'Derleme tamamlandı · paket doğrulaması ' + (
                          'devam ediyor' if stages.get(5) == 'Çalışıyor' else 'tamamlanmadı'))
        else:
            status = {'Çalışıyor': 'Derleme devam ediyor', 'Başarısız': 'Derleme başarısız',
                      'Durduruldu': 'Derleme durduruldu', 'Atlandı': 'Derleme atlandı'}.get(
                          build, 'Derleme bekliyor · önceki aşamalar sürüyor')
        packager = getattr(host, '_packaging_technology', '')
    # Source inspection is immutable. A release target is authoritative only
    # when the exact live package options were explicitly validated for this
    # source, not when a stale saved profile or a different ZIP is selected.
    source_profile = getattr(host, '_expert_source_detected_profile', {})
    source_version = str(source_profile.get('version') or '').strip()
    verified = getattr(host, '_expert_package_customization_verified', None)
    read_values = getattr(host, 'package_customization_read', None)
    package_values = read_values() if callable(read_values) else None
    target_version = ''
    if (isinstance(verified, tuple) and len(verified) == 2
            and verified[0] == context and package_values == verified[1]):
        target_version = str(package_values.get('version') or '').strip()
    preview = build_context(profile, job_status=status, packager=packager,
                            source_version=source_version, target_version=target_version)
    for name, value in fields:
        if name in preview:
            value.setText(preview[name])
            value.setToolTip(preview[name])


def refresh_context(host):
    if not hasattr(host, 'recovery_panel'):
        return
    # The only application selector lives in Stage 1 (Kaynak Yönetimi).
    # Other stages display the inherited identity, never a second selector
    # or the source combobox's placeholder as though it were an application.
    app = host.app_choice.currentText() if host.selected_application_id() else ''
    context = host._expert_profile_context()
    source = context[2]
    host.local_package_review.setText('Paket ve kanıt durumunu incele')
    key_ready = bool(host.signing_fingerprint.text().strip())
    discovered = getattr(host, '_expert_detected_profile', {})
    detected_version = discovered.get('version', '')
    from project_display_names import readable_name
    identity = readable_name(discovered.get('name')) or app
    pending = getattr(host, '_expert_source_pending', False)
    error = getattr(host, '_expert_source_error', False)
    last_test = getattr(host, '_expert_last_test', None)
    tested = (last_test[2] if last_test and last_test[:2] ==
              (context, getattr(host, '_expert_source_commit', '')) else None)
    for button in host.stage_panels[3][1].findChildren(QPushButton):
        if button.property('expertAction') == 'build':
            button.setText('Paketi Derle ve Doğrula' if app else 'Derle ve paketle')
    selected_app = bool(host.selected_application_id())
    # The primary button can offer first-time key onboarding, but must have
    # a verified build receipt for the exact active source/version.
    signing_available = bool(selected_app and host.thread is None
                             and getattr(host, '_expert_build_verified_context', None) == context
                             and getattr(host, '_expert_build_verified_version', None) == host.version.text().strip()
                             and isinstance(getattr(host, '_expert_build_verified_result', None), dict))
    for button in host.stage_panels[5][1].findChildren(QPushButton):
        if button.property('expertAction') == 'sign':
            # Keep the primary action clickable when no build is available so
            # _sign_package can explain exactly which validated receipt is
            # missing. Actual signing remains gated by verified_current_build.
            button.setEnabled(host.thread is None)
            button.setToolTip('Doğrulanmış derlemeyi kontrol et ve imzala' if signing_available
                              else 'Eksik derleme/kanıt nedenini görmek için tıklayın; doğrulanmamış dosya imzalanmaz')
        elif button in (host.sign_button, host.candidate_sign_button, host.managed_sign_button):
            button.setEnabled(signing_available)
    for method_button in host._expert_stage_sections.get(5, {}).get('signing_method_buttons', ()):
        method_button.setEnabled(host.thread is None)
    signing_note = host._expert_stage_sections.get(5, {}).get('signing_requirement')
    if signing_note is not None:
        if not selected_app:
            signing_note.setText('Önceki derlemeyi seç veya Dış paketi imzala ile EXE/ZIP dosyası kullanabilirsiniz. Dış paket için yalnızca yerel imza üretilir.')
        elif host.thread is not None:
            signing_note.setText('Devam eden işlem tamamlanınca imzalama kullanılabilir.')
        elif not signing_available:
            signing_note.setText('Son derleme bulunamadıysa Önceki derlemeyi seç veya Dış paketi imzala seçeneklerini kullanın.')
        elif not key_ready:
            signing_note.setText('İmza anahtarı kayıtlı değil. Seçtiğiniz yöntemde güvenli anahtar oluşturma onayı istenebilir.')
        else:
            signing_note.setText('İmzalanacak son doğrulanmış paket ve SHA-256 makbuzu yeniden kontrol edilir.')
    # The current source context is checked by current_source_intelligence().
    # Never display a snapshot from a previous repository or local folder.
    analysis_panel = host._expert_stage_sections.get(1, {}).get('analysis_panel')
    if analysis_panel is not None:
        analysis_panel.update(host.current_source_intelligence(),
                              pending=bool(pending), error=bool(error),
                              selected=bool(source))
    from expert_stage_gate import evidence as expert_evidence
    stage_evidence = expert_evidence(host)
    if hasattr(host, 'go'):
        host.go.setEnabled(bool(source and host.thread is None))
    for section in host._expert_stage_sections.values():
        next_button = section.get('next_stage_button')
        if next_button is not None:
            ready = bool(stage_evidence.get(section['route'], False)
                         and host.thread is None)
            next_button.setEnabled(ready)
            next_button.setToolTip('Sonraki aşamaya geç' if ready else
                                   'Önce bu aşamanın işlemini başarıyla tamamlayın')
        title = section.get('source_title')
        if title is not None:
            title.setText(identity or ('Kaynak seçildi' if source else 'Kaynak seçilmedi'))
        from source_identity_version import display_version
        source_discovered = getattr(host, '_expert_source_detected_profile', {})
        version = display_version(source_discovered, pending=pending, error=error)
        # Approved compact card: title and badge above a source/category caption
        # on the left; version, technology and update ID on the right. Never
        # display a separate packaging-job placeholder in source identity.
        from rich_project_identity import identity_card_source_summary
        category = host.category_choice.currentText()
        summary = identity_card_source_summary(source, context[1], category)
        if pending:
            summary = 'Kaynak inceleniyor…  |  Katalog: ' + category
        elif error:
            cached = bool(getattr(host, '_expert_source_detected_profile', {}).get('technology')
                          or getattr(host, '_expert_source_detected_profile', {}).get('version'))
            reason = getattr(host, '_expert_source_error_detail', '')
            summary = (('GitHub kaynağı doğrulanamadı · Kayıtlı bilgiler gösteriliyor. ' if cached else '')
                       + (reason or 'Kaynak incelemesi başarısız. Günlük ayrıntısını inceleyin.'))
        section['status'].setText(summary if source or app
                                  else 'Kaynak Yönetimi aşamasında kaynak seçin.')
        section['status'].setToolTip(source or 'Kaynak seçilmedi')
        badge = section.get('source_badge')
        if badge is not None:
            # Source selection is not a completed security audit.
            badge.setText('İnceleniyor' if pending else ('Kaynak seçili' if source and not error else 'Kaynak seçilmedi'))
            badge.setProperty('sourceSelected', bool(source and not error and not pending))
            badge.style().unpolish(badge)
            badge.style().polish(badge)
        metadata = section.get('technical_metadata')
        if metadata is not None:
            from rich_project_identity import technical_summary, identity_card_facts
            repository = source if context[1] == 'github' else ''
            # A source card reports source-declared facts only. The editable
            # package target is presented in Package Customization instead.
            visible_profile = dict(source_discovered)
            metadata.setText(identity_card_facts(
                visible_profile, application=identity, repository=repository))
            # Full seven-field profile is still available without consuming
            # permanent screen space. This is display-only metadata.
            metadata.setToolTip(technical_summary(
                visible_profile, application=identity, repository=repository))
        fact_labels = section.get('technical_lines')
        if fact_labels is not None and metadata is not None:
            for fact_label, fact_text in zip(fact_labels, metadata.text().splitlines()):
                # Qt's initial layout width can be zero; eliding here made
                # metadata permanently truncated even after the card resized.
                # Wrapping shows the complete values without horizontal spill.
                fact_label.setToolTip(fact_text)
                # Long repository IDs and version tokens need legal wrap points.
                # Display text remains complete; the tooltip keeps the exact value.
                readable = fact_text.replace('/', '/\u200b').replace('.', '.\u200b').replace('-', '-\u200b')
                fact_label.setText(readable)
        # Only actual evidence is allowed to mark a previous stage complete.
        # Merely visiting a page is not proof of testing, signing, or publishing.
        from expert_stage_status import progress_status
        verified_progress = progress_status(stage_evidence)
        for step_no, (dot, caption, step_widget) in enumerate(section.get('progress_steps', ()), 1):
            # All eight dots (not just the first four) are bound to the same
            # source/version/commit-aware verified evidence as Next buttons.
            evidence = verified_progress[step_no - 1]
            dot.setProperty('completedStageDot', bool(evidence))
            dot.setText('' if evidence else str(step_no))
            dot.update()
            caption.setProperty('completedStageCaption', bool(evidence))
            for line_attr in ('_left_line', '_right_line'):
                line = getattr(step_widget, line_attr, None)
                if line is not None:
                    line.setProperty('completedConnector', bool(evidence))
                    line.style().unpolish(line)
                    line.style().polish(line)
            dot.style().unpolish(dot)
            dot.style().polish(dot)
        from expert_package_summary import package_context
        choice = section.get('package_format_choice')
        if choice is not None:
            is_extension = discovered.get('technology') == 'Tarayıcı eklentisi'
            choice.blockSignals(True)
            try:
                choice.setItemText(0, 'Tarayıcı eklentisi (ZIP)' if is_extension else 'Otomatik seçim')
                choice.model().item(1).setEnabled(not is_extension)
                windows_suite = getattr(host, '_expert_source_composite', False)
                choice.model().item(2).setEnabled(not is_extension and not windows_suite)
                if is_extension:
                    choice.setCurrentIndex(0)
                elif windows_suite:
                    choice.setCurrentIndex(1)
            finally:
                choice.blockSignals(False)
        package_preview = package_context(
            discovered, application=identity, version=version,
            package_format=choice.currentData() if choice is not None else 'auto')
        for field, value in section.get('context_rows', ()):
            if section['route'] == 'expert-build':
                continue
            if section['route'] == 'expert-package':
                display = package_preview[field]
                value.setText(display)
                value.setToolTip(display)
                continue
            if field == 'Uygulama':
                display = app
            elif 'sürüm' in field.lower():
                display = version
            elif field == 'Kaynak deposu':
                display = source if context[1] == 'github' and source else 'Yerel kaynak'
                if not source:
                    display = 'Kaynak seçilmedi'
            elif field == 'Yayıncı':
                display = discovered.get('publisher') or 'Yayıncı belirlenmedi'
            elif field == 'Kaynak':
                display = 'Yerel kaynak' if host.source_mode == 'computer' else 'GitHub'
            elif field == 'İmza anahtarı':
                display = 'Anahtar tanımlı' if key_ready else 'Anahtar doğrulanmadı'
            elif section['route'] == 'expert-test':
                if field == 'Test yöntemi':
                    technology = str(discovered.get('technology', '')).strip()
                    suggested = str(discovered.get('_discovered_test_plan') or discovered.get('test_recipe', '')).strip()
                    display = ('Bulunan tarif: ' + suggested) if suggested else (('Proje: ' + technology + ' · test tarifi bulunamadı') if technology else 'Henüz algılanmadı')
                elif field == 'Test kapsamı':
                    display = 'Proje testleri / bağımsız Windows testleri'
                elif field == 'Test sonucu':
                    display = ('Son çalıştırma başarılı' if tested == 0 else
                               'Son çalıştırma durduruldu' if tested == 130 else
                               'Son çalıştırma başarısız' if tested is not None else 'Henüz çalıştırılmadı')
                else:
                    display = (f'Son test günlüğü · çıkış kodu {tested}' if tested is not None
                               else 'Test çıktısı ve çıkış kodu henüz yok')
            else:
                # A saved job reference is not evidence of a completed test,
                # build, signature, or publication. Never imply success.
                display = 'Henüz doğrulanmadı'
            value.setText(display)
            value.setToolTip(display)
    refresh_build_context(host)
    refresh_source_identity(host)




def refresh_source_identity(host):
    """Use the original source icon if safely discoverable, else the saved app icon.

    A source image is read as data only; neither archive extraction nor code
    execution is performed to render the badge. Unknown icons stay unknown.
    """
    sections = getattr(host, '_expert_stage_sections', {})
    if not hasattr(host, 'app_choice'):
        return
    selected = host.app_choice.currentIndex()
    icon = host.app_choice.itemIcon(selected) if selected >= 0 else QIcon()
    app = host.selected_application_id()
    context = host._expert_profile_context()
    cached = getattr(host, '_source_icon_cache', {}).get(context)
    rendered = {}
    if cached:
        from expert_source_identity import source_icon_pixmap
    for section in sections.values():
        icon_label = section.get('source_icon')
        if icon_label is None:
            continue
        ratio = icon_label.devicePixelRatioF()
        if ratio not in rendered:
            pixmap = source_icon_pixmap(cached, 44, ratio) if cached else QPixmap()
            if pixmap.isNull() and not icon.isNull():
                pixmap = icon.pixmap(QSize(44, 44), ratio)
            rendered[ratio] = pixmap
        pixmap = rendered[ratio]
        icon_label.setPixmap(pixmap)
        icon_label.setToolTip('Kaynak simgesi' if not pixmap.isNull() else 'Simge belirlenmedi')


def remember_job(host):
    """Persist only a validated job reference, never stage success or credentials."""
    from common_job_workspace import validate
    raw = host.recovery_panel.job.text().strip()
    try:
        app = host.current_app()
        path, _ = validate(raw, app=app, version=host.version.text().strip() or None)
    except (ValueError, OSError, KeyError):
        host._release_session.update(app=None, job=None, trusted_key=None)
        refresh_context(host)
        return
    recent = host.config.setdefault('recent_managed_jobs', {})
    if not isinstance(recent, dict):
        recent = host.config['recent_managed_jobs'] = {}
    if recent.get(app) != str(path):
        recent[app] = str(path)
        host._save_config()
    # Invalidate any trust cached for a different job. Adoption rechecks ownership.
    from release_session_bridge import adopt_job
    host._release_session = adopt_job(host._release_session, path, app)
    refresh_context(host)


def restore_job(host):
    """Reopen a known job; unfinished stages still require their original gates."""
    from common_job_workspace import validate
    host._release_session.update(app=None, job=None, trusted_key=None)
    recent = host.config.get('recent_managed_jobs', {})
    try:
        app = host.current_app()
        raw = recent.get(app, '') if isinstance(recent, dict) else ''
        if raw:
            path, _ = validate(raw, app=app, version=host.version.text().strip() or None)
            host.recovery_panel.job.setText(str(path))
            remember_job(host)
        else:
            host.recovery_panel.job.clear()
    except (ValueError, OSError, KeyError):
        host.recovery_panel.job.clear()
    refresh_context(host)


# Keep the already approved Stage-1 drawer intact. For the remaining stages,
# arrange existing action *widgets* instead of creating duplicate buttons or
# callbacks. A group disclosure is presentation only and never starts work.
ADVANCED_TOOL_GROUPS = {
    'expert-config': (
        ('Proje kaydı ve derleme tarifi', ('project-settings', 'audit', 'recipe')),
    ),
    'expert-test': (
        ('Windows testleri ve sonuçlar', ('windows-test-center', 'windows-test-plan', 'windows-test-results', 'windows-observe')),
    ),
    'expert-build': (
        ('Derleme yöntemi', ('github-actions', 'local-build-mode')),
        ('Test paketi ve derleme kanıtları', ('candidate_pipeline_button',)),
    ),
    'expert-package': (
        ('Paket ve kanıt inceleme', ('import-package', 'local_package_review')),
    ),
    'expert-sign': (
        ('İmza anahtarı yönetimi', ('sign_register_button', 'sign_copy_button', 'sign_verify_button', 'sign_export_button',
                                 'generate_key_button')),
        ('Paket imzalama seçenekleri', ('sign_button', 'candidate_sign_button', 'managed_sign_button',
                                      'bridge_sign_button', 'trust-scan')),
    ),
    'expert-release': (
        ('Yayın hazırlığı ve denetimler', ('readiness', 'plan', 'stage', 'metadata', 'migration-review',
                                        'release_change_job_button')),
        ('GitHub taslağı ve doğrulama', ('release_draft_button', 'release_verify_button',
                                       'draft', 'verify-draft', 'full_draft_button',
                                       'draft_pipeline_button')),
        ('Yükleme ve kurtarma', ('local_delivery_button', 'local_delivery_retry')),
    ),
}


def arrange_advanced_button_rows(host, parent_layout):
    """Turn consecutive legacy tool buttons into two-column responsive grids.

    Non-button content (evidence, notes, checkboxes, approval widgets and
    controls) stays in its original order. Never replace or reconnect actions.
    """
    if not isinstance(parent_layout, QVBoxLayout):
        return
    position = 0
    while position < parent_layout.count():
        first = parent_layout.itemAt(position)
        nested = first.layout()
        if isinstance(nested, QVBoxLayout):
            arrange_advanced_button_rows(host, nested)
        widget = first.widget()
        if isinstance(widget, QWidget) and not isinstance(widget, QPushButton):
            child_layout = widget.layout()
            if isinstance(child_layout, QVBoxLayout):
                arrange_advanced_button_rows(host, child_layout)
        if not _is_advanced_action_button(widget):
            position += 1
            continue
        end = position
        buttons = []
        while end < parent_layout.count():
            current = parent_layout.itemAt(end).widget()
            if not _is_advanced_action_button(current):
                break
            buttons.append(current)
            end += 1
        if len(buttons) < 2:
            position = end
            continue
        for button in buttons:
            parent_layout.removeWidget(button)
            for grid, members in host._responsive_grids:
                if button in members:
                    grid.removeWidget(button)
                    members.remove(button)
        grid = QGridLayout()
        grid.setSpacing(8)
        grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        grid.setProperty('expertAdvancedActionGrid', True)
        for index, button in enumerate(buttons):
            button.setFixedSize(320, 44)
            button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            grid.addWidget(button, index // 2, index % 2)
            button.show()
        parent_layout.insertLayout(position, grid)
        host._responsive_grids.append((grid, buttons))
        position += 1


def _is_advanced_action_button(widget):
    return (isinstance(widget, QPushButton)
            and not widget.property('navigationOnly')
            and not widget.property('supersededAction')
            and not widget.isCheckable()
            and widget.objectName() not in (
                'expertAdvancedGroupDisclosure', 'expertSourceToolDisclosure',
                'expertAdvancedToggle', 'sourceAdvancedToggle'))


def organize_advanced_tools(host):
    """Categorize Expert 2–7 drawers without replacing any operation handlers.

    Called *after* package precheck is installed, so late-added readiness
    widgets remain reachable under a folded 'other settings' section.
    """
    for section in host._expert_stage_sections.values():
        route = section['route']
        if route not in ADVANCED_TOOL_GROUPS:
            continue
        advanced = section['advanced']
        root = section['advanced_widget']

        def group(title, suffix):
            # Match the approved Source Management accordion on every stage.
            # The header takes the full available width; no operation handler
            # or evidence/approval control is reconstructed here.
            frame = QFrame(root)
            frame.setObjectName('expertAdvancedToolGroup')
            frame.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            column = QVBoxLayout(frame)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(0)
            header = QWidget(frame)
            header.setObjectName('expertAdvancedGroupHeader')
            header_layout = QHBoxLayout(header)
            header_layout.setContentsMargins(8, 0, 10, 0)
            header_layout.setSpacing(10)
            trigger = QPushButton(disclosure_title(title), header)
            trigger.setObjectName('expertAdvancedGroupDisclosure')
            trigger.setProperty('navigationOnly', True)
            trigger.setCheckable(True)
            trigger.setAccessibleName(title)
            trigger.setFixedHeight(44)
            trigger.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            header_layout.addWidget(trigger, 0)
            descriptions = {
                'Proje kaydı ve derleme tarifi': 'Proje kimliği, teknoloji ve derleme ayarları',
                'Windows testleri ve sonuçlar': 'Test planı, Windows kabulü ve sonuç kanıtları',
                'Derleme yöntemi': 'Yerel derleme ve GitHub Actions seçimi',
                'Test paketi ve derleme kanıtları': 'Derleme öncesi doğrulanmış kanıtlar',
                'Paket ve kanıt inceleme': 'Paket dosyası ve bütünlük incelemesi',
                'İmza anahtarı yönetimi': 'Kayıtlı anahtar ve güvenlik doğrulaması',
                'Paket imzalama seçenekleri': 'Doğrulanmış paketi güvenli imzalama',
                'Yayın hazırlığı ve denetimler': 'Yayın öncesi kontroller ve hazırlık',
                'GitHub taslağı ve doğrulama': 'Taslak hazırlama ve uzak doğrulama',
                'Yükleme ve kurtarma': 'Teslim ve güvenli yeniden deneme',
                'Nihai yayın · ayrı açık onay': 'Gerçek yayın yalnız açık onayla yapılır',
            }
            description = QLabel(descriptions.get(title, 'Diğer seçenekler ve doğrulama araçları'), header)
            description.setObjectName('expertAdvancedGroupDescription')
            description.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            description.setToolTip(description.text())
            trigger.setToolTip(description.text())
            header_layout.addWidget(description, 1)
            column.addWidget(header)
            content = QWidget(frame)
            content.setObjectName('expertToolGroup_' + suffix)
            layout = QVBoxLayout(content)
            layout.setContentsMargins(12, 8, 12, 12)
            layout.setSpacing(8)
            content.hide()
            column.addWidget(content)
            trigger.toggled.connect(lambda checked, body=content, button=trigger, heading=title: (
                body.setVisible(checked),
                button.setText(disclosure_title(heading, checked))))
            advanced.addWidget(frame)
            return content, layout

        # Move the old advanced material to a single collapsed fallback, keeping
        # package precheck, signing fingerprint, checkboxes and their signals.
        fallback_titles = {
            'expert-config': 'Yayıncı profili ve diğer bilgiler',
            'expert-customize': 'Ek paket özelleştirmeleri',
            'expert-test': 'Ek test ayarları ve kanıtlar',
            'expert-build': 'Çalıştırma seçenekleri ve derleme ayrıntıları',
            'expert-package': 'Paketleme ön kontrolleri ve ek araçlar',
            'expert-sign': 'Anahtar durumu ve imza kanıtları',
            'expert-release': 'Yayın kanıtları ve diğer kontroller',
        }
        legacy_content, legacy_layout = group(fallback_titles[route], 'other_' + route.replace('-', '_'))
        legacy_frame = legacy_content.parentWidget()
        advanced.removeWidget(legacy_frame)
        old_items = []
        while advanced.count():
            old_items.append(advanced.takeAt(0))
        for item in old_items:
            if item.widget() is not None:
                legacy_layout.addWidget(item.widget())
            elif item.layout() is not None:
                nested = item.layout()
                nested.setParent(None)
                legacy_layout.addLayout(nested)
            elif item.spacerItem() is not None:
                legacy_layout.addItem(item.spacerItem())

        # Resolve exact managed-action keys; never search by partial captions,
        # which could accidentally move a confirmation or security control.
        owned = list(legacy_content.findChildren(QPushButton))
        for title, keys in ADVANCED_TOOL_GROUPS[route]:
            matched = []
            for key in keys:
                button = next((b for b in owned if b.property('expertAction') == key), None)
                if button is None and (key.endswith('_button') or key == 'local_delivery_retry'):
                    candidate = getattr(host, key, None)
                    if candidate in owned:
                        button = candidate
                if button is None and key == 'local_package_review':
                    candidate = getattr(host, key, None)
                    if candidate in owned:
                        button = candidate
                if button is None or button.property('supersededAction') or button in matched:
                    continue
                matched.append(button)
                owned.remove(button)
            if not matched:
                continue
            body, body_layout = group(title, route.replace('-', '_') + '_' + str(len(matched)) + '_' + str(len(keys)))
            grid = QGridLayout()
            grid.setSpacing(8)
            grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            grid.setProperty('expertAdvancedActionGrid', True)
            for position, button in enumerate(matched):
                for prior, members in host._responsive_grids:
                    if button in members:
                        prior.removeWidget(button)
                        members.remove(button)
                button.setParent(body)
                button.setFixedSize(320, 44)
                button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
                grid.addWidget(button, position // 2, position % 2)
                button.show()
            body_layout.addLayout(grid)
            host._responsive_grids.append((grid, matched))
        # Legacy auxiliary buttons were formerly left in long vertical stacks.
        # The original widgets and their signal connections are reused.
        arrange_advanced_button_rows(host, legacy_layout)
        advanced.addWidget(legacy_frame)
        if route == 'expert-release':
            # A real release is different from draft preparation. Keep its
            # existing warning + approval button together, in a separate last
            # disclosure; never auto-trigger publish through presentation code.
            final = legacy_content.findChild(QFrame, 'finalPublicationApproval')
            if final is not None:
                final_body, final_layout = group('Nihai yayın · ayrı açık onay', 'release_final_approval')
                legacy_layout.removeWidget(final)
                final.setParent(final_body)
                final_layout.addWidget(final)
        # These headings are genuine nested disclosures, not a second top-level
        # primary operation. All groups stay closed until explicitly expanded.

    # Stage 1 uses its own source disclosure categories; apply the same grid
    # rule there without changing its source selector or grouped callbacks.
    source_section = next((section for section in host._expert_stage_sections.values()
                           if section['route'] == 'expert-source'), None)
    if source_section is not None:
        arrange_advanced_button_rows(host, source_section['advanced'])
    # r55: category disclosures themselves were still stacked one per row.
    # Use a two-column index when closed; expand to full-width rows when a
    # category opens so its existing two-column *action* grid has room.
    for section in host._expert_stage_sections.values():
        _install_advanced_group_grid(host, section['advanced'],
                                     single_column=True)
    reflow_advanced_group_grids(host)


def _install_advanced_group_grid(host, advanced, *, single_column=False):
    """Arrange existing disclosure frames without cloning any action widgets."""
    frames = []
    for index in range(advanced.count()):
        item = advanced.itemAt(index)
        widget = item.widget()
        if isinstance(widget, QFrame) and widget.objectName() in (
                'expertAdvancedToolGroup', 'expertSourceToolGroup'):
            frames.append(widget)
    if not frames:
        return
    grid = QGridLayout()
    grid.setHorizontalSpacing(8)
    grid.setVerticalSpacing(8)
    grid.setAlignment(Qt.AlignTop)
    grid.setColumnStretch(0, 1)
    for frame in frames:
        advanced.removeWidget(frame)
        trigger = frame.findChild(QPushButton, 'expertAdvancedGroupDisclosure')
        if trigger is None:
            trigger = frame.findChild(QPushButton, 'expertSourceToolDisclosure')
        if trigger is not None:
            trigger.toggled.connect(lambda checked, h=host: reflow_advanced_group_grids(h))
    advanced.insertLayout(0, grid)
    host._advanced_group_grids.append((grid, frames, single_column))

def reflow_advanced_group_grids(host):
    """Two columns of group headings; expanded content gets a full-width row."""
    available = max(1, host.stage_stack.width() - 65)
    for grid, frames, single_column in getattr(host, '_advanced_group_grids', ()):
        expanded = False
        for frame in frames:
            trigger = frame.findChild(QPushButton, 'expertAdvancedGroupDisclosure')
            if trigger is None:
                trigger = frame.findChild(QPushButton, 'expertSourceToolDisclosure')
            expanded = expanded or bool(trigger and trigger.isChecked())
        columns = 1 if single_column or expanded or available < 740 else 2
        signature = (columns, single_column and available >= 900, tuple(frames))
        if getattr(grid, '_packpilot_group_geometry', None) == signature:
            continue
        grid._packpilot_group_geometry = signature
        for frame in frames:
            grid.removeWidget(frame)
        for index, frame in enumerate(frames):
            grid.addWidget(frame, index // columns, index % columns)
            frame.setMinimumWidth(0)
            frame.setMaximumWidth(16777215 if single_column else (700 if columns == 1 else 360))
            frame.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            description = frame.findChild(QLabel, 'expertSourceToolDescription')
            if description is not None:
                # On 800x600 layouts the title must remain fully readable.
                # The short explanation is preserved as a tooltip.
                description.setVisible(single_column and available >= 900)
            other_description = frame.findChild(QLabel, 'expertAdvancedGroupDescription')
            if other_description is not None:
                other_description.setVisible(single_column and available >= 900)
        grid.invalidate()
