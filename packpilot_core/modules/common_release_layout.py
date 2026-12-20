"""Non-publishing release contract. Source repos always remain private and separate."""
import re
from dataclasses import dataclass
from github_sync import REPOSITORIES
from pathlib import Path
from release_center_profiles import target_for

RELEASE_REPOSITORY = 'mburakharput/uygulama-guncellemeleri'
VERSION = re.compile(r'\d+\.\d+\.\d+(?:\.\d+)?\Z')


def tag_prefix(tag, version):
 if not isinstance(version, str) or not VERSION.fullmatch(version) or not isinstance(tag, str) or not tag.endswith('-v' + version):
  raise ValueError('Doğrulanmış hedef etiketi paket sürümüyle eşleşmiyor.')
 return tag.removesuffix(version)

@dataclass(frozen=True)
class ReleaseLayout:
 app: str
 source_repository: str
 release_repository: str
 metadata_directory: str
 tag: str


def layout(app: str, version: str, *, legacy_kanalizasyon=True, app_id=None) -> ReleaseLayout:
 from github_sync import repositories
 from project_registry import load, registry_path
 from release_center_profiles import configured_mapping
 known=repositories()
 if not isinstance(version, str) or not VERSION.fullmatch(version):
  raise ValueError('Geçersiz sürüm')
 config = Path.home() / '.package-pilotage' / 'release-center.json'
 source_repository = known.get(app, '')
 if not source_repository:
  local = next((item for item in load(registry_path()) if item['id'] == app
                and item['enabled'] and item['source_type'] == 'local'), None)
  if local is None:
   raise ValueError('Bilinmeyen uygulama')
  mapping = configured_mapping(config)
  if app not in mapping['applications'] and mapping.get('default_repository_id') is None:
   raise ValueError('Bu yerel uygulama için yayın deposunu seçin')
 # A release name must never be selected from a built-in application catalog.
 # Registered IDs are already validated as safe slugs by project_registry.
 name = app
 # A registered app's verified updater contract (when one exists) defines its
 # release tag. Never invent a tag from a display name for those applications.
 from common_updater_compatibility import TAG_PREFIX
 from common_application_identity import contract_for
 contract = contract_for(app) if app_id is None else contract_for(app, app_id)
 tag = (TAG_PREFIX[contract] + version) if contract in TAG_PREFIX else (name + '-v' + version)
 return ReleaseLayout(app, source_repository, target_for(config, app, source_repository),
                      f'uygulamalar/{name}', tag)
