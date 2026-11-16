"""Select the sharpest PNG layer from an ICO without relying on Qt's first-frame choice.

An ICO can contain many resolutions; QPixmap.loadFromData can choose a tiny
16/32px frame even when a 256px PNG frame is present.
"""
import struct

PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'


def best_ico_png(data: bytes, requested_size: int = 96) -> bytes | None:
    """Return an embedded PNG image, favoring the smallest frame >= display size.

    Reject invalid offsets and impossible dimensions; return None when the ICO
    only provides BMP/DIB layers, for which Qt's ICO reader remains the fallback.
    """
    if len(data) < 6 or data[:4] != b'\x00\x00\x01\x00':
        return None
    count = struct.unpack_from('<H', data, 4)[0]
    if not 1 <= count <= 256 or len(data) < 6 + count * 16:
        return None
    choices = []
    for i in range(count):
        offset = 6 + i * 16
        width_byte, height_byte, _, _, _, _, length, start = struct.unpack_from('<BBBBHHII', data, offset)
        width, height = width_byte or 256, height_byte or 256
        if not length or start < 6 + count * 16 or start > len(data) or length > len(data) - start:
            continue
        blob = data[start:start + length]
        if not blob.startswith(PNG_SIGNATURE):
            continue
        # Prefer sufficient original pixels, avoiding excessive downscaling.
        size = min(width, height)
        large_enough = size >= requested_size
        choices.append(((0 if large_enough else 1, size if large_enough else -size), blob))
    return min(choices, key=lambda item: item[0])[1] if choices else None
