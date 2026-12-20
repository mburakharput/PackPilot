"""Package existing project artwork as a multi-resolution Windows ICO."""
from pathlib import Path
import struct

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def write_wizard_bitmap(artwork, destination):
    """Center the application mark on a high-DPI Inno wizard side panel."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage, QImageReader, QPainter

    reader = QImageReader(str(artwork))
    if artwork.suffix.lower() == '.ico':
        sizes = []
        for i in range(reader.imageCount()):
            if reader.jumpToImage(i):
                sizes.append((reader.size().width(), i))
        if sizes:
            reader.jumpToImage(max(sizes)[1])
    logo = reader.read()
    if logo.isNull():
        raise ValueError('Kurulum sihirbazı logosu okunamadı.')
    panel = QImage(328, 628, QImage.Format_RGB32)
    panel.fill(QColor('#e8f2f8'))
    logo = logo.scaled(272, 272, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    painter = QPainter(panel)
    painter.drawImage((panel.width() - logo.width()) // 2, (panel.height() - logo.height()) // 2, logo)
    painter.end()
    if not panel.convertToFormat(QImage.Format_RGB888).save(str(destination), 'BMP'):
        raise ValueError('Kurulum sihirbazı görseli yazılamadı.')


def extract_executable_icon(executable, destination):
    """Copy the primary embedded Windows icon as ICO without modifying the EXE."""
    import pefile

    with pefile.PE(str(executable), fast_load=True) as pe:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_RESOURCE']])
        resources = {item.id: item.directory.entries for item in
                     getattr(getattr(pe, 'DIRECTORY_ENTRY_RESOURCE', None), 'entries', ())
                     if item.id in (3, 14) and getattr(item, 'directory', None)}
        groups = resources.get(14, ())
        if not groups:
            return None
        group_ref = groups[0].directory.entries[0].data.struct
        group = pe.get_data(group_ref.OffsetToData, min(group_ref.Size, 4096))
        if len(group) < 6 or group[:4] != b'\x00\x00\x01\x00':
            return None
        count = struct.unpack_from('<H', group, 4)[0]
        if not 0 < count <= 255 or len(group) < 6 + 14 * count:
            return None
        icon_ids = {item.id: item.directory.entries[0].data.struct for item in resources.get(3, ())}
        offset = 6 + 16 * count
        entries, frames = [], []
        for index in range(count):
            position = 6 + 14 * index
            size, identifier = struct.unpack_from('<IH', group, position + 8)
            ref = icon_ids.get(identifier)
            if ref is None or size != ref.Size or not 0 < size <= 1024 * 1024 or offset + size > 4 * 1024 * 1024:
                return None
            image = pe.get_data(ref.OffsetToData, size)
            if len(image) != size:
                return None
            entries.append(group[position:position + 12] + struct.pack('<I', offset))
            frames.append(image)
            offset += size
    with Path(destination).open('xb') as output:
        output.write(group[:6] + b''.join(entries) + b''.join(frames))
    return Path(destination)



def validate_svg_artwork(text):
    """Reject active/external SVG content before delegating rendering to Qt."""
    import re
    if not isinstance(text, str) or len(text) > 2 * 1024 * 1024:
        raise ValueError('SVG simgesi çok büyük veya geçersiz.')
    forbidden = (r'<!DOCTYPE|<!ENTITY|<\s*(?:script|foreignObject|iframe|image|use)\b',
                 r'\b(?:xlink:)?href\s*=', r'\bon[a-z]+\s*=',
                 r'@import\b|url\(\s*[^#\s]')
    if any(re.search(pattern, text, re.I) for pattern in forbidden):
        raise ValueError('SVG simgesi etkin içerik, dış kaynak veya bağlantı içeremez.')
    from xml.etree import ElementTree
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as exc:
        raise ValueError('SVG simgesi geçerli XML değil.') from exc
    if root.tag != '{http://www.w3.org/2000/svg}svg':
        raise ValueError('Simge SVG kök öğesi içermiyor.')


def prepare_icon(source, destination):
    from PySide6.QtGui import QImageReader, QImage, QPainter
    from PySide6.QtCore import QByteArray, QBuffer, QIODevice, Qt
    source, destination = Path(source), Path(destination)
    from local_source_prepare import _path_has_link_component
    if _path_has_link_component(source) or _path_has_link_component(destination):
        raise ValueError('Simge yolu bağlantı içeremez.')
    if not source.is_file() or source.stat().st_size > 20 * 1024 * 1024:
        raise ValueError('Simge dosyası bulunamadı veya boyut sınırını aşıyor.')
    if source.suffix.lower() == '.svg':
        import re
        if source.stat().st_size > 2*1024*1024:
            raise ValueError('SVG simgesi çok büyük.')
        text=source.read_text(encoding='utf-8-sig')
        validate_svg_artwork(text)
    if destination.exists() or destination.is_symlink():
        raise ValueError('Simge hedefi yeni çalışma dosyası olmalı.')
    reader = QImageReader(str(source))
    size = reader.size()
    if size.width() > 8192 or size.height() > 8192 or reader.imageCount() > 64:
        raise ValueError('Simge görüntü boyutu veya kare sayısı sınırını aşıyor.')
    if source.suffix.lower() == '.svg' and size.isValid():
        # Rasterize the vector at the largest output frame, rather than
        # enlarging a low-resolution image rendered at the SVG's default size.
        size.scale(256, 256, Qt.KeepAspectRatio)
        reader.setScaledSize(size)
    images = []
    for index in range(max(1, reader.imageCount())):
        reader.jumpToImage(index)
        image = reader.read()
        if not image.isNull():
            images.append(image)
    if not images:
        raise ValueError('Windows simgesi okunamadı.')
    original = max(images, key=lambda image: image.width() * image.height())
    frames = []
    for size in SIZES:
        exact = next((image for image in images if image.width() == size and image.height() == size), None)
        if exact is not None:
            frame = exact
        else:
            scaled = original.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            frame = QImage(size,size,QImage.Format_ARGB32_Premultiplied)
            frame.fill(Qt.transparent)
            painter=QPainter(frame)
            painter.drawImage((size-scaled.width())//2,(size-scaled.height())//2,scaled)
            painter.end()
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.WriteOnly)
        if not frame.save(buffer, 'PNG'):
            raise ValueError('Windows simge katmanı kodlanamadı.')
        frames.append(bytes(data))
    header = struct.pack('<HHH', 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    for size, data in zip(SIZES, frames):
        header += struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    with destination.open('xb') as stream:
        stream.write(header + b''.join(frames))
    if original.width() < 256 or original.height() < 256:
        print('ICON_QUALITY_WARNING=Kaynak simge 256 pikselden küçük; büyütme özgün ayrıntıyı geri getirmez.', flush=True)
    return destination
