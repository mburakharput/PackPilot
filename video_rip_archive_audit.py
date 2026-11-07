"""Offline, read-only inspection of Video Rip Studio's source ZIP.

No archive contents are extracted or executed. No installer is built/published.
"""
import argparse
import hashlib
import json
import re
import struct
import zipfile
from pathlib import Path, PurePosixPath

REQUIRED = ('tools/build.ps1', 'installer/VideoRipStudio.iss',
            'VideoRipStudio.spec', 'requirements.txt', 'run_studio.py')
MAX_ENTRIES = 10000
MAX_UNCOMPRESSED = 2 * 1024**3
MAX_INNO_SIZE = 1024**2


class ArchiveAuditError(ValueError):
    pass


def _check_raw_central_directory_names(z, expected_entries):
    """Check raw filenames before Windows zipfile normalizes backslashes."""
    position = z.fp.tell()
    try:
        z.fp.seek(z.start_dir)
        for _ in range(expected_entries):
            header = z.fp.read(zipfile.sizeCentralDir)
            if len(header) != zipfile.sizeCentralDir:
                raise ArchiveAuditError('Güvenli olmayan ZIP merkez dizini')
            fields = struct.unpack(zipfile.structCentralDir, header)
            if fields[0] != zipfile.stringCentralDir:
                raise ArchiveAuditError('Güvenli olmayan ZIP merkez dizini')
            name_length = fields[zipfile._CD_FILENAME_LENGTH]
            extra_length = fields[zipfile._CD_EXTRA_FIELD_LENGTH]
            comment_length = fields[zipfile._CD_COMMENT_LENGTH]
            raw_name = z.fp.read(name_length)
            if len(raw_name) != name_length or b'\\' in raw_name:
                raise ArchiveAuditError('Güvenli olmayan ZIP girdisi')
            z.fp.seek(extra_length + comment_length, 1)
    finally:
        z.fp.seek(position)


def audit(archive):
    archive = Path(archive)
    if not archive.is_file() or not zipfile.is_zipfile(archive):
        raise ArchiveAuditError('Geçerli kaynak ZIP dosyası gerekli')
    with archive.open('rb') as file_handle:
        archive_digest = hashlib.file_digest(file_handle, 'sha256').hexdigest()
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        if len(infos) > MAX_ENTRIES or sum(f.file_size for f in infos) > MAX_UNCOMPRESSED:
            raise ArchiveAuditError('Arşiv güvenli inceleme sınırlarını aşıyor')
        _check_raw_central_directory_names(z, len(infos))
        names = set()
        for item in infos:
            path = PurePosixPath(item.filename)
            if (item.filename.startswith('/') or '\\' in item.filename or
                    path.is_absolute() or '..' in path.parts or
                    (item.external_attr >> 16) & 0o170000 == 0o120000):
                raise ArchiveAuditError('Güvenli olmayan ZIP girdisi')
            normalized = str(path)
            if normalized in names:
                raise ArchiveAuditError('Tekrarlanan ZIP girdisi')
            names.add(normalized)
        missing = [p for p in REQUIRED if p not in names]
        if missing:
            raise ArchiveAuditError('Kaynak arşivde gerekli dosyalar eksik: '+', '.join(missing))
        member = z.getinfo('installer/VideoRipStudio.iss')
        if member.file_size > MAX_INNO_SIZE:
            raise ArchiveAuditError('Inno tarifi inceleme sınırını aşıyor')
        try:
            iss = z.read(member).decode('utf-8-sig')
        except UnicodeError as exc:
            raise ArchiveAuditError('Inno tarifi UTF-8 değil; elle inceleme gerekli') from exc
        setup = re.search(r'^\[Setup\]\s*$(.*?)(?=^\[[A-Za-z]+\]\s*$|\Z)', iss, re.M | re.I | re.S)
        if not setup:
            raise ArchiveAuditError('Inno [Setup] bölümü bulunamadı')
        ids = re.findall(r'^\s*AppId\s*=\s*(\S.*?)\s*$', setup.group(1), re.M | re.I)
        if len(ids) != 1 or not ids[0].strip():
            raise ArchiveAuditError('Tek bir kalıcı AppId doğrulanamadı')
        if not re.search(r'^\[Files\]\s*$', iss, re.M | re.I) or not re.search(r'^\[Icons\]\s*$', iss, re.M | re.I):
            raise ArchiveAuditError('Inno Files/Icons bölümü eksik')
        return {
            'application': 'Video Rip Studio',
            'source_zip': str(archive),
            'archive_sha256': archive_digest,
            'installer_recipe': member.filename,
            'installer_sha256': hashlib.sha256(z.read(member)).hexdigest(),
            'app_id': ids[0],
            'archive_structure_verified': True,
            'installation_identity_reviewed': False,
            'automatic_build_allowed': False,
            'publication_allowed': False,
            'next_step': 'AppId, [Code], [Tasks], install scope and previous published installer must be reviewed before enabling build.'
        }


def main(argv=None):
    p=argparse.ArgumentParser(description='Video Rip Studio ZIP ve Inno kurulum kimliği incelemesi')
    p.add_argument('archive')
    p.add_argument('--report')
    args=p.parse_args(argv)
    try:
        result=audit(args.archive)
    except (ArchiveAuditError, OSError, zipfile.BadZipFile) as e:
        p.exit(1, 'İnceleme başarısız: '+str(e)+'\n')
    output=json.dumps(result, ensure_ascii=False, indent=2)+'\n'
    if args.report:
        path=Path(args.report)
        with path.open('x',encoding='utf-8') as f:
            f.write(output)
    print(output)

if __name__=='__main__':
    main()
