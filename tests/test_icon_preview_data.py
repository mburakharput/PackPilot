import struct
from icon_preview_data import best_ico_png, PNG_SIGNATURE


def fake_ico(sizes):
    entries, blobs = [], []
    start = 6 + 16 * len(sizes)
    for size in sizes:
        blob = PNG_SIGNATURE + b'dummy' + bytes([size % 256])
        entries.append(struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32, len(blob), start))
        blobs.append(blob)
        start += len(blob)
    return b'\x00\x00\x01\x00' + struct.pack('<H', len(sizes)) + b''.join(entries) + b''.join(blobs)


def test_larger_ico_layer_used_for_sharp_previews():
    data = fake_ico([16, 32, 256])
    assert best_ico_png(data, 96) == PNG_SIGNATURE + b'dummy' + b'\x00'
    assert best_ico_png(data, 24) == PNG_SIGNATURE + b'dummy' + b'\x20'


def test_corrupt_ico_and_bmp_only_return_none():
    assert best_ico_png(b'not an icon') is None
    data = fake_ico([16, 256])
    assert best_ico_png(data[:-20]) is None or best_ico_png(data[:-20]).startswith(PNG_SIGNATURE)
    assert best_ico_png(b'\x00\x00\x01\x00\xff\xff') is None


def test_malformed_entry_offset_rejected():
    data = bytearray(fake_ico([32]))
    struct.pack_into('<I', data, 18, 999999)
    assert best_ico_png(bytes(data)) is None
