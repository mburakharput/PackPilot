"""Synthetic PE header/section layout for structural tests only; never run it."""
import struct


def structured_pe(machine=0x8664, *, dll=False):
    data = bytearray(1024)
    data[:2] = b'MZ'
    struct.pack_into('<I', data, 60, 128)
    data[128:132] = b'PE\0\0'
    opt_size = 224 if machine == 0x14c else 240
    struct.pack_into('<HHIIIHH', data, 132, machine, 1, 0, 0, 0, opt_size, 2 | (0x2000 if dll else 0))
    start = 152
    struct.pack_into('<H', data, start, 0x10b if machine == 0x14c else 0x20b)
    struct.pack_into('<II', data, start + 56, 8192, 512)
    struct.pack_into('<I', data, start + (92 if machine == 0x14c else 108), 16)
    section = start + opt_size
    data[section:section+5] = b'.text'
    struct.pack_into('<IIII', data, section + 8, 512, 4096, 512, 512)
    return bytes(data)
