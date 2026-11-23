"""r403: verified published baseline -> signed binary candidate -> optional local EXE.

Never installs, publishes, elevates, or accesses private source repositories.
Old source snapshots are unnecessary; old signed files.json + old signed Setup
provide the old file hashes.  The installer contents are NOT independently
extracted or proved by this workflow, so Windows acceptance remains required.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from common_updater_compatibility import required_assets
from packpilot_file_inventory import sidecar_names, verify_inventory
from previous_packpilot_release import (
    BaselineUnavailable, _gh, published_candidates, verify_published_candidate,
)
from secure_update import no_links
from signed_inventory_patch_plan import build_from_signed_baseline
from update_manifest import verify as verify_release_manifest



def create_patch_from_release(*, release_repository, target_version, new_root,
                              signing_private_key, pinned_public_key, output_dir,
                              gh=_gh, build_exe=False, publisher_thumbprint=None,
                              exe_builder=None):
    """Select latest earlier published release and verify all FIVE signed assets.

    If any of the selected release assets fail validation, stop. Never choose
    an older baseline as an invisible fallback. No private repository access.
    """
    new = no_links(new_root)
    out = no_links(output_dir)
    key = no_links(pinned_public_key)
    secret = no_links(signing_private_key)
    if not new.is_dir() or not out.is_dir() or not key.is_file() or not secret.is_file():
        raise ValueError('Yeni derleme, çıktı klasörü veya imza anahtarı bulunamadı')
    if out == new or out in new.parents or new in out.parents:
        raise ValueError('Yama çıktısı derlenmiş dosyalardan bağımsız olmalı')
    matches = published_candidates(release_repository, target_version, gh=gh)
    if not matches:
        raise BaselineUnavailable('Önceki yayımlanmış sürüm yok; Tam Setup gerekli')
    selected = matches[0]
    base_version = selected['version']
    names = (*required_assets('packpilot', base_version), *sidecar_names(base_version))
    # Only explicit expected names, from a single published tag. No wildcard.
    with tempfile.TemporaryDirectory(prefix='packpilot-signed-baseline-') as directory:
        root = Path(directory)
        try:
            detail = json.loads(gh('release', 'view', selected['tag'], '--repo',
                                   release_repository, '--json', 'tagName,isDraft,isPrerelease,assets'))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise BaselineUnavailable('Yayın ayrıntısı doğrulanamadı') from exc
        if (not isinstance(detail, dict) or detail.get('tagName') != selected['tag']
                or detail.get('isDraft') is not False or detail.get('isPrerelease') is not False):
            raise BaselineUnavailable('Önceki sürüm artık yayımlanmış durumda değil')
        assets = detail.get('assets')
        if (not isinstance(assets, list) or not all(isinstance(a, dict)
                and isinstance(a.get('name'), str) for a in assets)):
            raise BaselineUnavailable('Yayın dosya listesi geçersiz')
        asset_names = [a['name'] for a in assets]
        if len(asset_names) != len(set(asset_names)) or not set(names).issubset(asset_names):
            raise BaselineUnavailable('Önceki yayında imzalı dosya envanteri bulunamadı; Tam Setup gerekli')
        for name in names:
            try:
                gh('release', 'download', selected['tag'], '--repo', release_repository,
                   '--pattern', name, '--dir', str(root))
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                raise BaselineUnavailable('Eski yayın dosyası indirilemedi') from exc
        if (set(p.name for p in root.iterdir()) != set(names) or
                any(not (root / name).is_file() or (root / name).is_symlink() for name in names)):
            raise BaselineUnavailable('İndirilen eski sürüm dosyaları güvenli değil')
        setup, release_json, release_sig, files_json, files_sig = (root / name for name in names)
        try:
            signed = verify_release_manifest(setup, release_json, release_sig,
                                             key, 'packpilot', base_version)
            inventory = verify_inventory(files_json.read_bytes(),
                                         files_sig.read_text(encoding='ascii'),
                                         key, setup, base_version)
        except Exception as exc:
            raise BaselineUnavailable('Önceki Setup veya dosya envanteri imza doğrulamasından geçmedi') from exc
        if inventory['setup_sha256'] != signed['sha256']:
            raise BaselineUnavailable('İki imzalı sözleşme aynı Setup dosyasına ait değil')
        # Never create the output candidate until all the baseline checks pass.
        created = build_from_signed_baseline(
            baseline_manifest=files_json, baseline_signature=files_sig,
            baseline_setup=setup, base_version=base_version,
            new_root=new, target_version=target_version,
            signing_private_key=secret, pinned_public_key=key, output_dir=out)
    result = {'schema': 'packpilot-auto-binary-patch-v1',
              'base_version': base_version, 'version': target_version,
              'release_repository': release_repository, 'baseline_tag': selected['tag'],
              'candidate_files': [str(path) for path in created],
              'baseline_signature_verified': True, 'inventory_signature_verified': True,
              'installation_enabled': False, 'publication_authorized': False}
    if build_exe:
        if not isinstance(publisher_thumbprint, str):
            raise ValueError('Authenticode parmak izi olmadan Yama EXE üretilemez')
        from binary_patch_exe_builder import build_binary_patch_exe
        builder = exe_builder or build_binary_patch_exe
        executables = builder(candidate_zip=created[0], candidate_manifest=created[1],
                              candidate_signature=created[2], pinned_public_key=key,
                              signing_private_key=secret, output_dir=out,
                              publisher_thumbprint=publisher_thumbprint)
        result['exe_files'] = [str(path) for path in executables]
    return result
