"""Verify the previous stable manifest with the current release public key."""
import json
import re
import tempfile
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from local_source_prepare import _path_has_link_component
from release_version_guard import _version_tuple, stable_releases
from common_release_layout import tag_prefix


def verify_previous(data, public_path, *, manifest_app, manifest_pattern, api):
    current = _version_tuple(data['version'])
    if current is None:
        raise ValueError('Yayın sürümü karşılaştırılamadı.')
    prefix = tag_prefix(data['tag'], data['version']) if 'tag' in data else None
    prior = [row for row in stable_releases(data['app'], api=api, repository=data['repository'],
                                            target_prefix=prefix) if row[0] < current]
    if not prior:
        raise ValueError('İmza karşılaştırması için önceki kararlı GitHub yayını bulunamadı. Daha önce yayımlamadıysanız İlk yayın seçeneğini kullanın.')
    latest = max(row[0] for row in prior)
    candidates = [(version, release) for value, version, release in prior if value == latest]
    if len(candidates) != 1:
        raise ValueError('Önceki kararlı GitHub yayını tekil olarak doğrulanamadı.')
    version, release = candidates[0]
    tag = release['tag_name']
    assets = release.get('assets', [])
    if not isinstance(assets, list):
        raise ValueError('Önceki yayın dosyaları doğrulanamadı.')
    names = [item.get('name') for item in assets if isinstance(item, dict)]
    if (len(names) != len(assets) or any(not isinstance(name, str) for name in names)
            or len({name.casefold() for name in names}) != len(names)):
        raise ValueError('Önceki yayın dosyaları doğrulanamadı.')
    by_name = {item['name']: item for item in assets}
    matches = []
    for name in names:
        if not name.lower().endswith('.exe') or '/' in name or '\\' in name:
            continue
        manifest = manifest_pattern.replace('{version}', version).replace('{stem}', Path(name).stem)
        if re.fullmatch(r'[A-Za-z0-9_.-]{1,160}\.json', manifest) and {manifest, manifest + '.sig'} <= set(names):
            matches.append((name, manifest))
    if len(matches) != 1:
        raise ValueError('Önceki Setup’ın imzalı manifesti tekil olarak bulunamadı.')
    setup, manifest = matches[0]
    signature = manifest + '.sig'
    for name, limit in ((manifest, 1024 * 1024), (signature, 256)):
        size = by_name[name].get('size')
        if type(size) is not int or not 0 < size <= limit:
            raise ValueError('Önceki imza veya manifest boyutu geçersiz.')
    with tempfile.TemporaryDirectory(prefix='release-key-check-') as temporary:
        root = Path(temporary)
        api('release', 'download', tag, '--repo', data['repository'],
            '--pattern', manifest, '--pattern', signature, '--dir', temporary)
        for name in (manifest, signature):
            path = root / name
            if _path_has_link_component(path) or not path.is_file() or path.stat().st_size != by_name[name]['size']:
                raise ValueError('Önceki imza dosyaları doğrulanamadı.')
        payload = (root / manifest).read_bytes()
        key = load_pem_public_key(Path(public_path).read_bytes())
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError('Ed25519 yayın açık anahtarı gerekli.')
        try:
            key.verify(bytes.fromhex((root / signature).read_text(encoding='ascii')), payload)
        except (InvalidSignature, ValueError) as exc:
            raise ValueError('Yeni yayın anahtarı önceki sürümün manifest imzasını doğrulamadı.') from exc
    signed = json.loads(payload)
    setup_asset = by_name[setup]
    if (not isinstance(signed, dict) or type(signed.get('schema')) is not int or signed['schema'] != 1
            or (signed.get('app'), signed.get('version'), signed.get('tag'), signed.get('name'))
            != (manifest_app, version, tag, setup)
            or type(signed.get('size')) is not int or not 0 < signed['size'] == setup_asset.get('size')
            or not re.fullmatch(r'[a-f0-9]{64}', str(signed.get('sha256', '')))
            or (setup_asset.get('digest') and setup_asset['digest'] != 'sha256:' + signed['sha256'])):
        raise ValueError('Önceki imzalı manifest GitHub yayınıyla eşleşmiyor.')
    if not setup_asset.get('digest'):
        # Older GitHub assets may lack digest metadata. Name and size are not proof.
        from build_receipt import sha256
        with tempfile.TemporaryDirectory(prefix='release-previous-setup-') as temporary:
            api('release', 'download', tag, '--repo', data['repository'], '--pattern', setup, '--dir', temporary)
            downloaded = Path(temporary) / setup
            if (_path_has_link_component(downloaded) or not downloaded.is_file()
                    or downloaded.stat().st_size != signed['size'] or sha256(downloaded) != signed['sha256']):
                raise ValueError('Önceki Setup SHA-256 doğrulanamadı.')
    return tag
