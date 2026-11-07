"""Safe local installer discovery: never silently sign stale or ambiguous outputs."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import re

VERSION = re.compile(r'^[0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?$')
# Paths are relative to the selected, verified local checkout.
WINDOWS_OUTPUTS = {
    'rundows': ('output', r'RunDows-{version}-Setup-x64.exe'),
    'paranoya': ('installer-output', r'ParaNoya-{version}-Setup.exe'),
    'mediasist': ('release', r'MediAsist-{version}-Setup-x64.exe'),
    'ogretmen-asistani': ('release', r'OgretmenAsistani-{version}-Setup-x64.exe'),
    'playlist-studio': ('release', r'PlaylistStudio-{version}-Setup-x64.exe'),
    'kanalizasyon': ('release', r'Kanal-i-zasyon-{version}-Setup-x64.exe'),
    'mizansen': ('release', r'Mizansen-{version}-Setup-x64.exe'),
}

class ArtifactError(ValueError):
    pass

@dataclass(frozen=True)
class Snapshot:
    size: int
    mtime_ns: int
    inode: int
    digest: str


def file_sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def resolve_candidate(root, app, version):
    """Resolve a pinned installer name, never scan broadly for '*.exe'."""
    if app not in WINDOWS_OUTPUTS:
        raise ArtifactError('Bu uygulamada kesin Windows çıktı tarifi bulunmuyor')
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ArtifactError('Geçersiz sürüm')
    folder, template = WINDOWS_OUTPUTS[app]
    from path_safety import resolve_existing
    base = resolve_existing(root)
    output = (base / folder).resolve()
    if not output.is_relative_to(base):
        raise ArtifactError('Çıktı klasörü kaynak dışına yönlendiriliyor')
    candidate = output / template.format(version=version)
    if candidate.exists() and (candidate.is_symlink() or not candidate.resolve().is_relative_to(output)):
        raise ArtifactError('Güvensiz çıktı bağlantısı')
    return candidate


def snapshot(path):
    p = Path(path)
    if not p.is_file() or p.is_symlink():
        return None
    stat = p.stat()
    return Snapshot(stat.st_size, stat.st_mtime_ns, stat.st_ino, file_sha256(p))


def freshly_built(root, app, version, before):
    candidate = resolve_candidate(root, app, version)
    after = snapshot(candidate)
    if after is None or after.size <= 0:
        raise ArtifactError('Yeni kurulum dosyası bulunamadı veya boş')
    if after == before:
        raise ArtifactError('Kurulum dosyası yeniden üretilmemiş; eski dosya reddedildi')
    return candidate, after.digest
