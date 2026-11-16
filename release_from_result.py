"""Resolve a local Setup, its receipt and its registered release destination."""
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
    from generic_exe import repository
    from github_sync import repositories
    from project_registry import load

    try:
        repo = repository(str(project_url or '').strip().rstrip('/')).casefold()
    except ValueError:
        repo = ''
    matches = {app for app, url in repositories().items() if url.casefold() == repo}
    if isinstance(app_id, str) and app_id:
        matches.update(project['id'] for project in load(Path(__file__).parent / 'local-state' / 'projects.json')
                       if project['enabled'] and project.get('app_id') == app_id)
    return next(iter(matches)) if len(matches) == 1 else None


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
    app = registered_release_app(delivery.get('url'), delivery.get('app_id'))
    version = record.get('version')
    destination = None
    problem = ''
    if app is None:
        problem = 'Paketin kaynak deposu tek bir kayıtlı uygulamayla eşleşmiyor.'
    else:
        from common_release_layout import layout
        from common_updater_compatibility import required_assets
        try:
            destination = layout(app, version)
            expected = required_assets(app, version)[0]
            if path.name != expected:
                problem = f'Yayın profili {expected} dosya adını bekliyor.'
        except ValueError as exc:
            problem = str(exc) + '.'
    return {'artifact': path, 'receipt': receipt, 'sha256': record['sha256'],
            'managed_job': record.get('managed_job'),
            'universal_available': bool(app and destination),
            'source_sha256': record['source_sha256'], 'version': version,
            'name': delivery.get('name') or path.stem, 'app': app, 'destination': destination,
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
