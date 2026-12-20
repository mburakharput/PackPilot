"""Bind a generic Setup receipt to local Windows tests, never to release approval."""
from pathlib import Path


def setup_delivery_filename(delivery, version):
    from build_receipt import ReceiptError
    from inno_package_customization import safe_setup_basename

    name = delivery.get('name')
    architecture = delivery.get('architecture') or 'any'
    if not isinstance(name, str) or not name.strip() or architecture not in ('x86', 'x64', 'arm64', 'any'):
        raise ReceiptError('Paket adı veya hedef mimarisi geçersiz.')
    customization = delivery.get('package_customization') or {}
    if not isinstance(customization, dict):
        raise ReceiptError('Kurulum adı ayarları geçersiz.')
    pattern = customization.get('setup_name')
    if pattern:
        if not isinstance(pattern, str) or delivery.get('installer_preferences_applied') is not True:
            raise ReceiptError('Özel kurulum adı için uygulanmış ayar kaydı gerekli.')
        return safe_setup_basename(pattern, name, version, architecture) + '.exe'
    return f'{name}-{version}-Setup-{architecture}.exe'


def normalize(artifact, data):
    from build_receipt import ReceiptError, sha256, verify_windows_pe
    from local_source_prepare import _path_has_link_component
    from common_job_workspace import GENERIC_VERSION
    path = Path(artifact)
    if not isinstance(data,dict) or data.get('schema') != 2:
        raise ReceiptError('Ortak paket kaydı schema=2 olmalı.')
    delivery = data.get('delivery')
    if not isinstance(delivery,dict) or delivery.get('format') != 'setup':
        raise ReceiptError('Windows kurulum paketi kaydı gerekli.')
    app, version = delivery.get('app_id'), data.get('version')
    if not isinstance(app,str) or not app.strip() or any(c in app for c in '\r\n\x00'):
        raise ReceiptError('Kalıcı uygulama kimliği gerekli.')
    if not isinstance(version,str) or not GENERIC_VERSION.fullmatch(version) or delivery.get('version') != version:
        raise ReceiptError('Paket sürümü eşleşmiyor.')
    if (_path_has_link_component(path) or not path.is_file() or path.suffix.lower() != '.exe'
            or path.name != data.get('artifact')):
        raise ReceiptError('Paket dosyası kayıtla eşleşmiyor.')
    if sha256(path) != data.get('sha256'):
        raise ReceiptError('Paket SHA-256 değeri kayıtla eşleşmiyor.')
    verify_windows_pe(path)
    expected = setup_delivery_filename(delivery, version)
    if expected != path.name:
        raise ReceiptError(f'Paket kimliği veya mimarisi için beklenen dosya adı {expected}; seçilen dosya {path.name}.')
    for key, expected_value in {'app':app, 'kind':'windows', 'file':path.name, 'size':path.stat().st_size}.items():
        if key in data and data[key] != expected_value:
            raise ReceiptError('Test paketi kaydı alanı eşleşmiyor: ' + key)
    return {**data, 'app':app, 'kind':'windows', 'file':path.name, 'size':path.stat().st_size,
            'status':'candidate', 'published':False}
