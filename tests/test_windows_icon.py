from pathlib import Path
import struct
from windows_icon import prepare_icon, SIZES


def test_project_icon_is_packaged_at_all_windows_sizes_without_changing_source(tmp_path):
    source = Path(__file__).resolve().parents[1] / 'assets/packpilot.ico'
    before = source.read_bytes()
    target = prepare_icon(source, tmp_path / 'app.ico')
    data = target.read_bytes()
    assert struct.unpack('<HHH', data[:6]) == (0, 1, len(SIZES))
    for index, size in enumerate(SIZES):
        width, height, _, _, _, _, length, offset = struct.unpack('<BBBBHHII', data[6+index*16:22+index*16])
        assert (width or 256, height or 256) == (size, size)
        assert data[offset:offset+8] == b'\x89PNG\r\n\x1a\n'
        assert len(data[offset:offset+length]) == length
    assert source.read_bytes() == before


def test_wide_logo_keeps_proportions_and_transparent_padding(tmp_path):
    from PySide6.QtGui import QImage, QImageReader, QColor
    source=tmp_path/'wide.png'
    image=QImage(80,40,QImage.Format_ARGB32)
    image.fill(QColor('red'))
    image.save(str(source))
    target=prepare_icon(source,tmp_path/'wide.ico')
    frame=QImageReader(str(target)).read()
    assert not frame.isNull()
    assert frame.pixelColor(frame.width()//2,0).alpha()==0
    assert frame.pixelColor(frame.width()//2,frame.height()//2).red()==255
