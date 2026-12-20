"""Read source archives through Windows libarchive without extracting their paths."""
import shutil
import subprocess
import threading
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, is_zipfile

SUFFIXES = ('.zip', '.rar', '.7z', '.tar', '.tar.gz', '.tgz', '.tar.bz2', '.tar.xz')


def is_source_archive(path):
    path = Path(path)
    return path.is_file() and (path.name.lower().endswith(SUFFIXES) or is_zipfile(path))


def archive_names(path):
    tool = shutil.which('tar')
    if tool is None:
        raise ValueError('Bu arşivi okumak için Windows tar aracı gerekli.')
    try:
        result = subprocess.run([tool, '-tf', str(path)], capture_output=True,
                                check=True, timeout=30, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        types = subprocess.run([tool, '-tvf', str(path)], capture_output=True,
                               check=True, timeout=30, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if any(line and line[:1] not in (b'-', b'd') for line in types.stdout.splitlines()):
            raise ValueError('Arşivde bağlantı veya özel dosya var. Normal kaynak dosyalarını kullanın.')
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError('Arşiv okunamadı. Dosya bozuk, şifreli veya desteklenmeyen biçimde olabilir.') from exc
    names = result.stdout.decode('utf-8', errors='strict').splitlines()
    if not names or len(names) > 20000:
        raise ValueError('Arşiv boş veya 20000 dosya sınırını aşıyor.')
    modes = [line[:1] for line in types.stdout.splitlines() if line]
    if len(modes) != len(names):
        raise ValueError('Arşiv dosya türleri ve yol listesi eşleşmiyor.')
    names = [name.rstrip('/\\') + '/' if mode == b'd' else name
             for name, mode in zip(names, modes)]
    return names


def convert_to_zip(path, output):
    names = archive_names(path)
    tool = shutil.which('tar')
    seen = set()
    total = 0
    with ZipFile(output, 'x', compression=ZIP_DEFLATED) as archive:
        for name in names:
            if name.endswith('/'):
                continue
            normalized = name.replace(chr(92), '/')
            while normalized.startswith('./'):
                normalized = normalized[2:]
            parts = normalized.split('/')
            if (not normalized or normalized.casefold() in seen
                    or any(part in ('', '.', '..') or ':' in part for part in parts)):
                raise ValueError('Arşivde güvenli olmayan veya çakışan dosya yolu var.')
            seen.add(normalized.casefold())
            # Member contents are streamed to a ZIP entry. Archive paths, links and
            # device nodes are never created on the filesystem.
            process = subprocess.Popen([tool, '-xOf', str(path), '--', name],
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            timer = threading.Timer(30, process.kill)
            timer.start()
            try:
                with archive.open(normalized, 'w', force_zip64=True) as outgoing:
                    while block := process.stdout.read(1024 * 1024):
                        total += len(block)
                        if total > 2 * 1024**3:
                            raise ValueError('Arşivin açılmış boyutu 2 GB sınırını aşıyor.')
                        outgoing.write(block)
                if process.wait() != 0:
                    raise ValueError('Arşiv dosyası okunamadı veya zaman sınırı aşıldı.')
            finally:
                timer.cancel()
                process.stdout.close()
                if process.poll() is None:
                    process.kill()
                process.wait()
    return Path(output)
