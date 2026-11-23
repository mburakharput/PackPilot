"""Bounded ZIP/libarchive data reader. Never extract source paths or run code."""
from contextlib import contextmanager
from pathlib import Path
import shutil
import subprocess
import threading
import time
from zipfile import ZipFile, ZipInfo, is_zipfile


class TarMetadataArchive:
    def __init__(self, path):
        from archive_source import archive_names
        from local_source_prepare import _path_has_link_component
        if _path_has_link_component(path):
            raise ValueError('Arşiv yolu bağlantı içeremez.')
        self.path = Path(path)
        self.tool = shutil.which('tar')
        self.deadline = time.monotonic() + 45
        self.entries = []
        self.original = {}
        self.cache = {}
        self.total = 0
        for original in archive_names(path):
            normalized = original.replace('\\', '/')
            while normalized.startswith('./'):
                normalized = normalized[2:]
            if not normalized:
                continue
            info = ZipInfo(normalized)
            info.file_size = 0  # Untrusted size is enforced when bytes are read.
            self.entries.append(info)
            self.original[normalized] = original
        from generic_exe import validate_zip_inventory
        validate_zip_inventory(self)

    def infolist(self):
        return self.entries

    def read(self, member):
        name = member.filename if isinstance(member, ZipInfo) else member
        if name in self.cache:
            return self.cache[name]
        if name not in self.original or len(self.cache) >= 256 or self.total >= 16 * 1024 * 1024:
            raise ValueError('Arşiv önizleme okuma sınırına ulaşıldı.')
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise ValueError('Arşiv önizleme zaman sınırına ulaşıldı.')
        process = subprocess.Popen([self.tool, '-xOf', str(self.path), '--', self.original[name]],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        timer = threading.Timer(min(10, remaining), process.kill)
        timer.start()
        chunks, size = [], 0
        try:
            while chunk := process.stdout.read(65536):
                size += len(chunk)
                if size > 5 * 1024 * 1024 or self.total + size > 16 * 1024 * 1024:
                    raise ValueError('Arşiv dosyası güvenli önizleme boyutunu aşıyor.')
                chunks.append(chunk)
            if process.wait() != 0:
                raise ValueError('Arşiv dosyası okunamadı.')
        finally:
            timer.cancel()
            process.stdout.close()
            if process.poll() is None:
                process.kill()
            process.wait()
        self.total += size
        self.cache[name] = b''.join(chunks)
        return self.cache[name]


@contextmanager
def open_metadata_archive(path):
    if is_zipfile(path):
        with ZipFile(path) as archive:
            yield archive
    else:
        yield TarMetadataArchive(path)
