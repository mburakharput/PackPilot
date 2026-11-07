"""Find exact, revalidated receipts; refuse ambiguous candidates and overwrites."""
from pathlib import Path
from recovery_storage import read, write
from build_receipt import verify_receipt


def store(artifact, data):
    artifact = Path(artifact)
    verify_receipt(artifact, data)
    target = artifact.with_name(artifact.name + '.receipt.json')
    write(target, data, exclusive=True)
    return target


def discover(directory, app, version):
    matches = []
    for path in Path(directory).glob('*.receipt.json'):
        if path.is_symlink():
            raise ValueError('Bağlantı kayıt dosyası reddedildi')
        data = read(path)
        if data.get('app') != app or data.get('version') != version:
            continue
        name = data.get('file')
        if not isinstance(name, str) or Path(name).name != name or '/' in name or '\\' in name:
            raise ValueError('Paket kayıt yolu geçersiz')
        artifact = path.parent / name
        verify_receipt(artifact, data)
        matches.append((artifact, data, path))
    if len(matches) != 1:
        raise ValueError('Tek ve doğrulanmış paket kaydı bulunamadı')
    return matches[0]
