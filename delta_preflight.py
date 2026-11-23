"""Read-only, ephemeral delta preflight for the update panel.

Never changes installed files, never grants installation authorization, and
always deletes its temporary download/extraction directory on return/error.
"""
import tempfile

from delta_release import stage_delta_candidate
from delta_transaction import _validate_scope
from delta_update import check_installed_base, verify_delta_manifest
from secure_update import load_policy, no_links


def preview_delta_candidate(policy_path, current_version, candidate, installed_root, *, fetch=None):
    """Verify signed identity, installed base and downloaded payload, then discard it.

    Returns only summary metadata for the UI; not an install token. A future
    trusted Windows launcher MUST repeat every verification independently.
    """
    policy, _ = load_policy(policy_path)
    if not isinstance(candidate, dict) or not isinstance(candidate.get('raw'), bytes) or not isinstance(candidate.get('signature'), bytes):
        raise ValueError('Hızlı güncelleme adayı eksik')
    manifest = verify_delta_manifest(candidate['raw'], candidate['signature'], policy_path, current_version)
    if manifest['app'] != policy['app']:
        raise ValueError('Hızlı güncelleme uygulama kimliği uyuşmuyor')
    _validate_scope(manifest)
    root = no_links(installed_root)
    check_installed_base(manifest, root)
    with tempfile.TemporaryDirectory(prefix='packpilot-delta-preview-') as work:
        extracted = stage_delta_candidate(policy_path, current_version, candidate, work, fetch=fetch)
        for entry in manifest['files']:
            path = no_links(extracted.joinpath(*entry['path'].split('/')))
            if not path.is_file() or path.stat().st_size != entry['size']:
                raise ValueError('Geçici hızlı güncelleme dosyası eksik')
        # TemporaryDirectory deletes both the ZIP staging and extracted files.
        return {'version': manifest['version'], 'base_version': manifest['base_version'],
                'file_count': len(manifest['files']), 'archive_size': manifest['archive_size'],
                'installable': False}
