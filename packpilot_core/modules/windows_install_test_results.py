"""Review local evidence as observations; it never grants release authorization."""
import json
from pathlib import Path
from build_receipt import verify_receipt, sha256
from windows_install_test_gate import CHECKS


def review(artifact, receipt, evidence):
    verify_receipt(artifact, receipt)
    evidence = Path(evidence)
    data = json.loads(evidence.read_text(encoding='utf-8'))
    if data.get('app') != receipt['app'] or data.get('version') != receipt['version'] or data.get('artifact_sha256') != receipt['sha256']:
        raise ValueError('Test sonuçları başka pakete ait')
    if data.get('release_authorized') or data.get('publish_allowed'):
        raise ValueError('Yerel test kaydı yayın yetkisi veremez')
    checks = data.get('checks', {})
    for name in CHECKS:
        result = checks.get(name)
        if not isinstance(result, dict) or result.get('status') != 'passed':
            raise ValueError('Eksik veya başarısız test: ' + name)
        filename = result.get('file', '')
        if not isinstance(filename, str) or not filename or '/' in filename or '\\' in filename or ':' in filename or filename in ('.', '..'):
            raise ValueError('Kanıt dosyası yolu güvenli değil')
        target = evidence.parent / filename
        if target.is_symlink() or sha256(target) != result.get('sha256'):
            raise ValueError('Test kanıt dosyası değişmiş')
    return {'observations_valid': True, 'independently_verified': False, 'release_authorized': False}
