"""Conservative local Windows output validation; never signs or publishes."""
import json
import re
from pathlib import Path
from artifact_guard import resolve_candidate, snapshot, freshly_built, ArtifactError


def release_version(root, app):
    root = Path(root).resolve()
    if app == 'paranoya':
        iss = (root / 'installer' / 'ParaNoya.iss').read_text(encoding='utf-8-sig')
        match = re.search(r'^\s*#define\s+AppVersion\s+"(\d+\.\d+\.\d+(?:\.\d+)?)"', iss, re.M)
        if not match:
            raise ArtifactError('ParaNoya kurulum sürümü bulunamadı')
        return match.group(1)
    if app == 'ogretmen-asistani':
        from application_profiles import inspect_profile
        profile = inspect_profile(app, root)
        versions = profile.get('declared_versions', {})
        values = list(versions.values())
        if not values or any(not isinstance(value, str) or not value for value in values):
            raise ArtifactError('Öğretmen Asistanı kurulum sürümü bulunamadı')
        if len(set(values)) != 1:
            raise ArtifactError('Öğretmen Asistanı builder ve Inno sürümleri uyuşmuyor')
        return values[0]
    config = json.loads((root / 'release-config.json').read_text(encoding='utf-8-sig'))
    version = config.get('version')
    if not isinstance(version, str):
        raise ArtifactError('Geçersiz kurulum sürümü')
    return version


def capture_before(root, app, expected_version=''):
    version = release_version(root, app)
    if expected_version and version != expected_version:
        raise ArtifactError('Kaynak sürümü beklenen sürümle eşleşmiyor')
    path = resolve_candidate(root, app, version)
    return version, snapshot(path)


def validate_after(root, app, version, before):
    """Require a fresh, pinned installer and re-check version after building."""
    if release_version(root, app) != version:
        raise ArtifactError('Derleme sırasında sürüm değişti')
    return freshly_built(root, app, version, before)
