"""Conservative updater-contract check; filename checks do NOT verify signatures."""
from dataclasses import dataclass
from common_release_layout import DISPLAY_NAMES

@dataclass(frozen=True)
class UpdaterCheck:
 compatible: bool
 reasons: tuple[str, ...]
 required_assets: tuple[str, ...]

# Confirmed from the old conversation's updater-code inspection. Others fail closed.
ASSET_PREFIX = {'rundows':'RunDows', 'playlist-studio':'PlaylistStudio',
                'kanalizasyon':'Kanal-i-zasyon', 'mediasist':'MediAsist', 'mizansen':'Mizansen',
                'packpilot':'Package-Pilotage'}
TAG_PREFIX = {key: value+'-v' for key,value in ASSET_PREFIX.items()}

def packpilot_setup_name(version: str) -> str:
 return f'PackPilot-{version}-64bit.exe'


def required_assets(app: str, version: str) -> tuple[str, ...]:
 from common_release_layout import VERSION
 if app not in ASSET_PREFIX:
  raise ValueError('Uygulamanın güncelleyici sözleşmesi henüz doğrulanmadı')
 if not isinstance(version,str) or not VERSION.fullmatch(version):
  raise ValueError('Geçersiz sürüm')
 prefix = f'{ASSET_PREFIX[app]}-{version}'
 setup = packpilot_setup_name(version) if app == 'packpilot' else f'{prefix}-Setup-x64.exe'
 return (setup, f'{prefix}-manifest.json', f'{prefix}-manifest.json.sig')


def check_updater(app: str, version: str, tag: str, assets) -> UpdaterCheck:
 if app not in ASSET_PREFIX:
  return UpdaterCheck(False, ('Güncelleyici sözleşmesi doğrulanmadı',), ())
 try:
  required = required_assets(app,version)
 except ValueError as exc:
  return UpdaterCheck(False,(str(exc),),())
 issues=[]
 if tag != f'{TAG_PREFIX[app]}{version}':
  issues.append('Kurulu uygulamanın beklediği Release etiketiyle uyuşmuyor')
 if not isinstance(assets,(list,tuple,set,frozenset)):
  issues.append('Release dosyaları listesi geçersiz')
 else:
  missing = set(required)-set(assets)
  if missing: issues.append('Eksik dosyalar: '+', '.join(sorted(missing)))
 return UpdaterCheck(not issues,tuple(issues),required)
