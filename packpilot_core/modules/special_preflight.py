"""Read-only preflight for projects with no approved local build recipe."""
import json
import re
import zipfile
from pathlib import Path


class PreflightError(ValueError):
    pass


def _inside(root: Path, member: str) -> bool:
    path = Path(member.replace('\\', '/'))
    return not path.is_absolute() and not any(part in ('..', '.') for part in path.parts)


def inspect_video_rip(source: Path) -> list[str]:
    """Check source archive without running PowerShell or extracting it."""
    guide = source / 'YAYIN_HAZIRLIK.md'
    if not guide.is_file():
        raise PreflightError('Video Rip Studio yayın hazırlık belgesi eksik')
    text = guide.read_text(encoding='utf-8-sig')
    archives = re.findall(r'[\w.-]+\.zip', text, flags=re.IGNORECASE)
    archives = list(dict.fromkeys(a for a in archives if a.startswith('VideoRipStudio_') and _inside(source, a)))
    if not archives:
        raise PreflightError('Yayın belgesinde Video Rip Studio kaynak ZIP bilgisi bulunamadı')
    candidates = [source / a for a in archives if (source / a).is_file()]
    if not candidates:
        raise PreflightError('Gerekli kaynak ZIP yerel depoda bulunamadı: ' + ', '.join(archives))
    archive = candidates[0]
    with zipfile.ZipFile(archive) as z:
        files = [entry.filename for entry in z.infolist()]
        if any(not _inside(source, name) for name in files):
            raise PreflightError('Kaynak arşivinde güvenli olmayan dosya yolu')
        if z.testzip() is not None:
            raise PreflightError('Kaynak ZIP bütünlük testi başarısız')
        if not any(x.endswith('tools/build.ps1') for x in files):
            raise PreflightError('Kaynak arşivinde tools/build.ps1 bulunamadı')
    return [f'Kaynak arşivi: {archive.name}', f'ZIP girişleri: {len(files)}',
            'Arşiv okunabildi; Windows derlemesi ve imzalama doğrulanmadı.']


def inspect_ogretmen(source: Path) -> list[str]:
    """Verify Next.js scripts without installing dependencies or running npm."""
    path = source / 'package.json'
    if not path.is_file():
        raise PreflightError('Öğretmen Asistanı package.json bulunamadı')
    config = json.loads(path.read_text(encoding='utf-8-sig'))
    scripts = config.get('scripts')
    if not isinstance(scripts, dict) or not isinstance(scripts.get('build'), str):
        raise PreflightError('Next.js build komutu bulunamadı')
    if not isinstance(config.get('dependencies'), dict) or 'next' not in config['dependencies']:
        raise PreflightError('Next.js bağımlılığı doğrulanamadı')
    return ['Proje tipi: Next.js web uygulaması', f"Build komutu: {scripts['build']}",
            'Windows EXE paketi doğrulanmadı; web derlemesi burada başlatılmıyor.']


def inspect(source: Path, app: str) -> list[str]:
    if app == 'video-rip-studio':
        return inspect_video_rip(source)
    if app == 'ogretmen-asistani':
        return inspect_ogretmen(source)
    raise PreflightError('Bilinmeyen özel ön kontrol')
