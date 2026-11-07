"""Bind read-only registry observations to a candidate; no installation claim."""
from build_receipt import verify_receipt


def bind(artifact, receipt, observation):
    verify_receipt(artifact, receipt)
    if observation.get('installation_tested') or observation.get('release_authorized'):
        raise ValueError('Kayıt defteri gözlemi test veya yayın kanıtı olamaz')
    matches = [r for r in observation.get('observations', []) if r.get('DisplayVersion') == receipt['version']
               and r.get('InstallLocation') and r.get('UninstallString')]
    if len(matches) != 1:
        raise ValueError('Tek ve tutarlı kurulum gözlemi bulunamadı')
    return {'app': receipt['app'], 'version': receipt['version'], 'artifact_sha256': receipt['sha256'],
            'observation': matches[0], 'installation_tested': False, 'release_authorized': False}
