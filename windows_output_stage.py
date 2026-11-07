"""Stage a verified candidate without overwriting prior installers or receipts."""
import shutil
from pathlib import Path
from build_receipt import receipt, sha256
from receipt_store import store


def stage(source, output, app, version):
    source, output = Path(source), Path(output)
    data = receipt(source, app, version, kind='windows')
    output.mkdir(parents=True, exist_ok=True)
    if output.is_symlink():
        raise ValueError('Çıktı klasörü bağlantı olamaz')
    # Each rebuild gets a separate directory; canonical executable and receipt
    # names stay unchanged so receipt validation remains compatible.
    folder = output
    if (folder / source.name).exists() or (folder / source.name).is_symlink() or (folder / (source.name + '.receipt.json')).exists():
        for index in range(1, 1001):
            candidate = output / f'tekrar-{index:03d}'
            try:
                candidate.mkdir(mode=0o700)
            except FileExistsError:
                continue
            folder = candidate
            break
        else:
            raise FileExistsError('Güvenli yeni paket klasörü oluşturulamadı')
    target = folder / source.name
    created = False
    try:
        with source.open('rb') as incoming, target.open('xb') as outgoing:
            created = True
            shutil.copyfileobj(incoming, outgoing)
        if sha256(target) != data['sha256'] or sha256(source) != data['sha256']:
            raise ValueError('Aktarım sırasında paket değişti')
        store(target, data)
    except Exception:
        if created:
            target.unlink(missing_ok=True)
        raise
    return target, data
