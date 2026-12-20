"""Bounded PE structure check before executable launch, not a loader or trust verdict."""
from pathlib import Path
import struct

MACHINES = {0x14c: ('x86', 0x10b), 0x8664: ('x64', 0x20b), 0xaa64: ('arm64', 0x20b)}


def validate_pe_structure(path, *, dll=False):
    """Check executable kind, architecture, optional header and raw section ranges.

    Authenticode overlays are allowed. This does not certify Windows loadability.
    """
    path = Path(path)
    def invalid():
        return ValueError('Windows PE yapısı veya çalıştırılabilir türü geçersiz')
    with path.open('rb') as stream:
        size = stream.seek(0, 2)
        stream.seek(0)
        dos = stream.read(64)
        if len(dos) != 64 or dos[:2] != b'MZ':
            raise invalid()
        offset = struct.unpack_from('<I', dos, 60)[0]
        if not 64 <= offset <= min(16 * 1024 * 1024, size - 24):
            raise invalid()
        stream.seek(offset)
        header = stream.read(24)
        if len(header) != 24 or header[:4] != b'PE\0\0':
            raise invalid()
        machine, sections, _, _, _, opt_size, flags = struct.unpack_from('<HHIIIHH', header, 4)
        if machine not in MACHINES or not 1 <= sections <= 96 or not flags & 2 or (dll is not None and bool(flags & 0x2000) != dll):
            raise invalid()
        architecture, magic = MACHINES[machine]
        minimum = 96 if magic == 0x10b else 112
        table_end = offset + 24 + opt_size + sections * 40
        if not minimum <= opt_size <= 4096 or table_end > size:
            raise invalid()
        optional = stream.read(opt_size)
        if len(optional) != opt_size or struct.unpack_from('<H', optional)[0] != magic:
            raise invalid()
        image_size, headers_size = struct.unpack_from('<II', optional, 56)
        number_dirs = struct.unpack_from('<I', optional, minimum - 4)[0]
        if (not table_end <= headers_size <= size or image_size < headers_size
                or number_dirs > (opt_size - minimum) // 8):
            raise invalid()
        ranges = []
        for _ in range(sections):
            section = stream.read(40)
            if len(section) != 40:
                raise invalid()
            virtual_size, virtual_address, raw_size, raw_offset = struct.unpack_from('<IIII', section, 8)
            if virtual_address + max(virtual_size, raw_size) > image_size:
                raise invalid()
            if raw_size:
                if raw_offset < headers_size or raw_offset + raw_size > size:
                    raise invalid()
                ranges.append((raw_offset, raw_offset + raw_size))
        ranges.sort()
        if not ranges or any(a[1] > b[0] for a, b in zip(ranges, ranges[1:])):
            raise invalid()
    return architecture
