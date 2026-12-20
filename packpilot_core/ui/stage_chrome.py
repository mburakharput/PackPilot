"""Expert Mode 8-stage definitions, guidance copy, and DPI-scalable chrome widgets.

Extracted from expert_stage_layout.py into packpilot_core/ui for modular ownership.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPainterPath, QPen, QColor
from PySide6.QtWidgets import QWidget, QLabel, QPushButton, QVBoxLayout, QFrame

# Storage indices are retained for legacy handlers. Visible order is the catalog order.
STAGES = (
    (1, 'expert-source', 'Kaynak Yönetimi', 'Kaynağı alın ve dosyaları kontrol edin.'),
    (0, 'expert-config', 'Proje Yapılandırması', 'Uygulama kaydı ve derleme tarifini düzenleyin.'),
    (7, 'expert-customize', 'Paket Yapılandırması', 'Paket kimliği, görünüm, kurulum ve çıktı ayarlarını yönetin.'),
    (2, 'expert-test', 'Proje Testleri', 'Kaynak kod testlerini çalıştırın ve sonuçlarını doğrulayın.'),
    (3, 'expert-build', 'Derleme Merkezi', 'Test edilmiş kaynaktan derleme ve paketlemeyi tek adımda çalıştırın.'),
    (4, 'expert-package', 'Paketleme Merkezi', 'Üretilen çıktıyı, SHA-256 bütünlüğünü ve bağlı kanıtları doğrulayın (tekrar derleme yapmaz).'),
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
        'Derle ve paketi hazırla',
        'Çıktı biçimini ve hedef klasörü seçerek derleme ile paketlemeyi tek adımda çalıştırın.',
        'Üretilen EXE/Setup çıktısı gerçek derleme ve SHA-256 kanıtıyla doğrulanır.',
        'Derleme tamamlandığında Paketleme Merkezi sekmesinde çıktıyı ve kanıtları kontrol edin.',
    ),
    'expert-package': (
        'Çıktıyı ve kanıtları doğrula',
        'Derleme Merkezi’nde üretilen paketin SHA-256 özetini, mimarisini ve makbuzlarını inceleyin.',
        'Bu aşama tekrar derleme yapmaz; yalnızca doğrulanmış çıktıyı kontrol eder ve çıktı klasörüne erişim sağlar.',
        'Çıktı ve kanıtlar tamamsa doğrudan İmza ve Güvenlik aşamasına geçin.',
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

