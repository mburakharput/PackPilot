"""Read-only release-job evidence status; a review receipt never grants publication."""
import hashlib
import json
from pathlib import Path

from common_job_workspace import state, validate

STAGES = ('source', 'test', 'build', 'sign', 'draft', 'publish', 'remote_verify')


def _digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def review_status(job):
    job, owner = validate(job)
    steps = state(job)['steps']
    directory = job / 'review-evidence'
    receipt = directory / 'review-link.json'
    review = {'status': 'missing', 'reason': 'Bağlanmış inceleme kanıtı bulunamadı'}
    if directory.is_symlink() or receipt.is_symlink():
        review = {'status': 'invalid', 'reason': 'Kanıt bağlantı yolu güvenli değil'}
    elif receipt.is_file():
        try:
            record = json.loads(receipt.read_text(encoding='utf-8'))
            if not isinstance(record, dict) or record.get('schema') != 1 or any(record.get(k) != owner[k] for k in ('app', 'version')):
                raise ValueError('Kanıt sahipliği uyuşmuyor')
            base = Path(record['review_directory']).absolute()
            if base.is_symlink() or any(p.is_symlink() for p in base.parents):
                raise ValueError('Kanıt klasörü bağlantı içeriyor')
            for name, key in (('setup-review.json', 'review_sha256'), ('evidence-index.json', 'inventory_sha256')):
                target = base / name
                if target.is_symlink() or not target.is_file() or _digest(target) != record[key]:
                    raise ValueError(name + ' değişmiş veya bulunamadı')
            package = Path(record['package_file']).absolute()
            if package.parent != base or package.is_symlink() or not package.is_file() or _digest(package) != record['package_sha256']:
                raise ValueError('İncelenen paket değişmiş veya bulunamadı')
            review = {'status': 'linked', 'reason': 'İnceleme kanıtlarının dosya bütünlüğü tekrar doğrulandı; yayın onayı değildir'}
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            review = {'status': 'invalid', 'reason': str(exc)}

    signed_package = {'status': 'missing', 'reason': 'İmzalı paket incelemesi bulunamadı',
                      'release_eligible': False}
    package_review_path = directory / 'signed-package-import.json'
    if directory.is_symlink() or package_review_path.is_symlink():
        signed_package = {'status': 'invalid', 'reason': 'İmzalı paket kanıt yolu güvenli değil',
                          'release_eligible': False}
    elif package_review_path.is_file():
        try:
            record = json.loads(package_review_path.read_text(encoding='utf-8'))
            if (not isinstance(record, dict) or record.get('schema') != 1
                    or record.get('app') != owner['app'] or record.get('version') != owner['version']):
                raise ValueError('İmzalı paket kanıtı iş kimliğiyle uyuşmuyor')
            from signed_package_import import review_existing_package
            checked = review_existing_package(owner['app'], record['artifact_path'],
                                               record['trusted_public_key_path'],
                                               record.get('receipt_path'))
            if checked.get('sha256') != record.get('artifact_sha256'):
                raise ValueError('İmzalı paket dosyası incelemeden sonra değişmiş')
            verified = (checked.get('package_signature_verified') is True
                        and checked.get('updater_manifest_verified') is True)
            signed_package = {
                'status': 'verified' if verified else 'incomplete',
                'reason': ('Paket ve güncelleyici imzası yeniden doğrulandı; yayın izni değildir'
                           if verified else 'İmzalı paket kanıtı eksik veya doğrulanamadı'),
                'missing': checked.get('missing', []),
                'problems': checked.get('problems', []),
                'sha256': checked.get('sha256'),
                'release_eligible': False,
            }
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            signed_package = {'status': 'invalid', 'reason': str(exc),
                              'release_eligible': False}
    return {
        'app': owner['app'], 'version': owner['version'],
        'review': review,
        'signed_package': signed_package,
        'stages': {name: 'recorded' if bool(steps.get(name)) else 'missing' for name in STAGES},
        'release_eligible': False,
        'note': 'Bu salt okunur özet yayın izni vermez. Gerçek yayın ön kontrolleri ayrıca zorunludur.'
    }
