"""Non-publishing release contract. Source repos always remain private and separate."""
import re
from dataclasses import dataclass
from github_sync import REPOSITORIES
from pathlib import Path
from release_center_profiles import target_for

RELEASE_REPOSITORY = 'mburakharput/uygulama-guncellemeleri'
DISPLAY_NAMES = {
 'rundows':'RunDows','paranoya':'ParaNoya','mediasist':'MediAsist',
 'ogretmen-asistani':'OgretmenAsistani','video-rip-studio':'VideoRipStudio',
 'playlist-studio':'PlaylistStudio','kanalizasyon':'Kanalizasyon',
 'mizansen':'Mizansen','izrota':'Izrota','e-okul-yardimcisi':'E-Okul-Yardimcisi',
 'packpilot':'Package-Pilotage',
}
VERSION = re.compile(r'\d+\.\d+\.\d+(?:\.\d+)?\Z')

@dataclass(frozen=True)
class ReleaseLayout:
 app: str
 source_repository: str
 release_repository: str
 metadata_directory: str
 tag: str


def layout(app: str, version: str, *, legacy_kanalizasyon=True) -> ReleaseLayout:
 from github_sync import repositories
 known={**repositories(), 'packpilot': 'mburakharput/PackPilot'}
 if app not in known:
  raise ValueError('Bilinmeyen uygulama')
 if not isinstance(version, str) or not VERSION.fullmatch(version):
  raise ValueError('Geçersiz sürüm')
 name = DISPLAY_NAMES.get(app,app)
 # The 0.5.10 transition release must remain discoverable by older installs.
 prefix = 'Kanal-i-zasyon' if app == 'kanalizasyon' and legacy_kanalizasyon else name
 return ReleaseLayout(app, known[app], target_for(
                      Path.home() / '.package-pilotage' / 'release-center.json', app, known[app]),
                      f'uygulamalar/{name}', f'{prefix}-v{version}')
