"""Resolve a local Setup, its receipt and its registered release destination."""
from project_registry import registry_path
from pathlib import Path
import re

from local_source_prepare import _path_has_link_component


def setup_receipt_path(artifact):
    path = Path(artifact).expanduser().absolute()
    if path.suffix.lower() != '.exe' or _path_has_link_component(path) or not path.is_file():
        raise ValueError('Geçerli bir yerel Setup EXE dosyası seçin.')
    receipt = path.parent / 'paket-kaydi.json'
    if not receipt.exists():
        receipt = path.parent.parent / '.pilotage-receipts' / (path.parent.name + '.json')
    if not receipt.exists():
        receipt = path.with_name(path.name + '.receipt.json')
    if _path_has_link_component(receipt) or not receipt.is_file():
        raise ValueError('Bu Setup’ın paket kaydı bulunamadı. Setup’ı PackPilot’un oluşturduğu klasörde açın.')
    return path, receipt


def registered_release_app(project_url, app_id):
    """Compatibility facade; source/app_id matching is centrally validated."""
    from common_application_identity import find_identity
    try:
        found = find_identity(project_url, app_id)
    except ValueError:
        return None
    return found.registry_id if found else None


def inspect_setup(artifact):
    from generic_exe import verify_result
    from recovery_storage import read

    path, receipt = setup_receipt_path(artifact)
    record = read(receipt)
    if not isinstance(record, dict) or record.get('schema') != 2:
        raise ValueError('Setup paket kaydı desteklenen biçimde değil.')
    delivery = record.get('delivery')
    if not isinstance(delivery, dict) or delivery.get('format') != 'setup':
        raise ValueError('Bu işlem bir Windows Setup çıktısı gerektirir.')
    verify_result({'artifact': str(path), 'sha256': record.get('sha256')})
    if not re.fullmatch(r'[0-9a-f]{64}', str(record.get('source_sha256', ''))):
        raise ValueError('Paket kaydında kaynak dosyalarının SHA-256 özeti bulunamadı.')
    from common_application_identity import find_identity
    try:
        identity = find_identity(delivery.get('url'), delivery.get('app_id'))
    except ValueError as exc:
        identity = None
        identity_problem = str(exc)
    else:
        identity_problem = ''
    app = identity.registry_id if identity else None
    version = record.get('version')
    destination = None
    problem = ''
    if app is None:
        problem = identity_problem or 'Paketin kaynak deposu tek bir kayıtlı uygulamayla eşleşmiyor.'
    else:
        from common_release_layout import layout
        from common_updater_compatibility import required_assets
        try:
            # A release layout alone does not establish that the installed
            # application's signed updater understands this asset contract.
            # Refuse unsupported applications before offering draft actions.
            contract = identity.updater_contract
            if contract is None:
                raise ValueError('Uygulamanın güncelleyici sözleşmesi henüz doğrulanmadı')
            expected = required_assets(contract, version)[0]
            destination = layout(app, version, app_id=identity.app_id)
            if contract == 'packpilot':
                if path.name != expected:
                    problem = f'Yayın profili {expected} dosya adını bekliyor.'
        except ValueError as exc:
            problem = str(exc) + '.'
    return {'artifact': path, 'receipt': receipt, 'sha256': record['sha256'],
            'managed_job': record.get('managed_job'),
            'universal_available': bool(app and destination and not problem),
            'source_sha256': record['source_sha256'], 'version': version,
            'name': delivery.get('name') or path.stem, 'app': app,
            'app_id': identity.app_id if identity else None,
            'updater_contract': identity.updater_contract if identity else None,
            'destination': destination,
            'tested': record.get('tests_passed') is True, 'problem': problem}


def recent_setup(output, app=None):
    """Look for recent delivered Setups under the existing output location."""
    from recovery_storage import read
    output = Path(output)
    receipts = output / '.pilotage-receipts'
    if _path_has_link_component(receipts) or not receipts.is_dir():
        return None
    from itertools import islice
    entries = []
    for receipt in islice(receipts.glob('*.json'), 2000):
        try:
            if not receipt.is_symlink() and receipt.is_file():
                entries.append((receipt.stat().st_mtime_ns, receipt))
        except OSError:
            continue
    for _, receipt in sorted(entries, reverse=True)[:20]:
        try:
            record = read(receipt)
            name = record.get('artifact') if isinstance(record, dict) else None
            if not isinstance(name, str) or Path(name).name != name or not name.lower().endswith('.exe'):
                continue
            package = inspect_setup(output / receipt.stem / name)
            if not app or app == package['app']:
                return package
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None
