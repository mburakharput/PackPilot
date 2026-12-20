"""Bind public GitHub repository identity in an owned, disposable build tree.

Projects opt in with a root release-config.json containing repository or
repository_id. No application source, private key or authentication is changed.
"""
import hashlib
import json
from pathlib import Path

from local_source_prepare import _path_has_link_component
from release_repository_identity import NAME, validate_id

NAME_OF_CONFIG = 'release-config.json'
LIMIT = 128 * 1024
FIELDS = ('repository', 'repository_id')


def _unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError('Yayın JSON alanı yineleniyor: ' + k)
        result[k] = v
    return result


def decode(raw):
    if not isinstance(raw, bytes) or len(raw) > LIMIT:
        raise ValueError('Yayın yapılandırması boyutu geçersiz')
    data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_unique)
    if not isinstance(data, dict):
        raise ValueError('Yayın yapılandırması nesne olmalı')
    return data


def read_bytes(path):
    path = Path(path)
    if _path_has_link_component(path) or not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError('Yayın yapılandırma yolu veya boyutu güvenli değil')
    return path.read_bytes()


def digest(raw):
    return {'sha256': hashlib.sha256(raw).hexdigest(), 'size': len(raw)}


def target_fields(target):
    if not isinstance(target, dict):
        raise ValueError('Yayın deposu kanıtı geçersiz')
    repo_id = validate_id(target.get('id'))
    name = target.get('repository')
    if (not isinstance(name, str) or not NAME.fullmatch(name) or '..' in name
            or target.get('private') is not False):
        raise ValueError('Herkese açık doğrulanmış yayın deposu gerekli')
    return {'repository': name, 'repository_id': repo_id}


def current_target(mapping_path, *, source_repository=None, resolver=None):
    from release_center_profiles import configured_mapping
    from release_repository_identity import resolve_id
    repo_id = configured_mapping(mapping_path).get('default_repository_id')
    if repo_id is None:
        return None  # Existing non-ID installations keep legacy behavior.
    target = (resolver or resolve_id)(repo_id)
    fields = target_fields(target)
    if fields['repository_id'] != repo_id:
        raise ValueError('Yayın deposu kimliği uyuşmuyor')
    if source_repository and fields['repository'].casefold() == source_repository.casefold():
        raise ValueError('Kaynak deposu yayın deposuyla aynı olamaz')
    return target


def bind(source, mapping_path, *, source_repository=None, resolver=None):
    """Return a precise transformation proof, or None if no opt-in/ID."""
    path = Path(source) / NAME_OF_CONFIG
    if not path.exists() and not path.is_symlink():
        return None
    before = read_bytes(path)
    original = decode(before)
    if not any(field in original for field in FIELDS):
        return None
    target = current_target(mapping_path, source_repository=source_repository, resolver=resolver)
    if target is None:
        return None
    fields = target_fields(target)
    after = {**original, **fields}
    if after != original:
        raw = (json.dumps(after, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
        if len(raw) > LIMIT:
            raise ValueError('Yayın yapılandırması boyut sınırını aşıyor')
        path.write_bytes(raw)
    else:
        raw = before
    from generic_job_evidence import record_controlled_repository_binding
    record_controlled_repository_binding(source, before, target)
    return {'schema': 1, 'path': NAME_OF_CONFIG, **fields,
            'before': digest(before), 'after': digest(raw)}


def verify_fields(config, repository, repository_id=None):
    """ID-bound policies survive repository rename; legacy policies use names."""
    if 'repository_id' in config:
        name = config.get('repository')
        if not isinstance(name, str) or not NAME.fullmatch(name) or '..' in name:
            raise ValueError('Updater yayın depo adı geçersiz')
        if repository_id is None or validate_id(config['repository_id']) != validate_id(repository_id):
            raise ValueError('Updater yayın depo kimliği uyuşmuyor')
    elif not isinstance(config.get('repository'), str) or config['repository'].casefold() != repository.casefold():
        raise ValueError('Updater release deposu kayıtlı yayın hedefiyle uyuşmuyor')



def github_source_repository(url):
    from urllib.parse import urlsplit
    if not isinstance(url, str) or not url:
        return None
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if parsed.scheme != 'https' or parsed.netloc.casefold() != 'github.com':
        return None
    name = parsed.path.strip('/').removesuffix('.git')
    return name if NAME.fullmatch(name) and '..' not in name else None


def copy_payload(args, source, destination):
    """Copy the exact bound JSON to the canonical runtime data location."""
    proof = getattr(args, 'release_config_binding', None)
    if not proof:
        return
    raw = read_bytes(Path(source) / NAME_OF_CONFIG)
    # A source-owned signing bridge may add a public key later; generic runtime
    # adapters do not alter the configuration after repository binding.
    if digest(raw) != proof['after']:
        raise ValueError('Yayın yapılandırması derleme sırasında değişti')
    destination = Path(destination)
    if not destination.is_dir() or _path_has_link_component(destination):
        raise ValueError('Yayın yapılandırması paket dizini güvenli değil')
    path = destination / NAME_OF_CONFIG
    if _path_has_link_component(path) or (path.exists() and not path.is_file()):
        raise ValueError('Yayın yapılandırması paket yolu güvenli değil')
    if path.exists() and read_bytes(path) != raw:
        raise ValueError('Derleyici farklı yayın yapılandırması üretti')
    if not path.exists():
        with path.open('xb') as stream:
            stream.write(raw)
    if digest(read_bytes(path)) != proof['after']:
        raise ValueError('Paket yayın yapılandırması doğrulanamadı')
    proof['payload_verified'] = True


def _serialized(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def effective_config(source, proof):
    """Reconstruct the exact transformed policy from the immutable job snapshot."""
    original = read_bytes(Path(source) / NAME_OF_CONFIG)
    data = decode(original)
    if not proof:
        return data
    if not isinstance(proof, dict) or proof.get('schema') != 1 or proof.get('path') != NAME_OF_CONFIG:
        raise ValueError('Yayın yapılandırması kanıtı geçersiz')
    if digest(original) != proof.get('before') or not any(k in data for k in FIELDS):
        raise ValueError('Yayın yapılandırması özgün kaynakla eşleşmiyor')
    fields = target_fields({'id': proof.get('repository_id'), 'repository': proof.get('repository'), 'private': False})
    after = {**data, **fields}
    raw = original if data == after else _serialized(after)
    if digest(raw) != proof.get('after'):
        raise ValueError('Yayın deposu dönüşüm kanıtı uyuşmuyor')
    if 'bound_public_key' in proof:
        import re
        old, new = after.get('signing_public_key'), proof['bound_public_key']
        if ('signing_public_key' not in after or not isinstance(new, str)
                or not re.fullmatch(r'[0-9a-f]{64}', new) or new == '0' * 64
                or (isinstance(old, str) and re.fullmatch(r'[a-fA-F0-9]{64}', old) and old != '0' * 64)):
            raise ValueError('Onaysız açık anahtar dönüşümü')
        after['signing_public_key'] = new
        raw = _serialized(after)
    if digest(raw) != proof.get('final'):
        raise ValueError('Son yayın yapılandırması özeti uyuşmuyor')
    return after


def verify_python_payload(args, source, executable, *, allow_unverified=False):
    """Verify the literal JSON in a loose runtime or PyInstaller CArchive.

    Never execute or extract an untrusted EXE. Read only the bounded data entry.
    """
    proof = getattr(args, 'release_config_binding', None)
    if not proof:
        return False
    raw = read_bytes(Path(source) / NAME_OF_CONFIG)
    expected = digest(raw)
    executable = Path(executable)
    if _path_has_link_component(executable) or not executable.is_file():
        raise ValueError('Yayın yapılandırması için güvenli uygulama EXE gerekli')
    # Onedir may store data at the application root or _internal.
    loose = [executable.parent / NAME_OF_CONFIG, executable.parent / '_internal' / NAME_OF_CONFIG]
    found = False
    for item in loose:
        if item.exists() or item.is_symlink():
            if digest(read_bytes(item)) != expected:
                raise ValueError('Uygulama yanında farklı yayın yapılandırması var')
            found = True
    # Onefile CArchive cookie and table are inspectable without importing PyInstaller.
    embedded = pyinstaller_config(executable)
    if embedded is not None:
        if digest(embedded) != expected:
            raise ValueError('EXE içinde farklı yayın yapılandırması var')
        found = True
    if not found:
        if allow_unverified:
            return False
        raise ValueError('EXE yayın yapılandırması doğrulanamadı; PyInstaller datas bölümüne release-config.json ekleyin.')
    proof['payload_verified'] = True
    return True


def pyinstaller_config(executable):
    import struct
    import zlib
    magic = b'MEI\x0c\x0b\x0a\x0b\x0e'
    cookie = struct.Struct('!8sIIII64s')
    entry = struct.Struct('!IIIIBc')
    with Path(executable).open('rb') as stream:
        stream.seek(0, 2)
        size = stream.tell()
        tail = min(size, 32 * 1024 * 1024)
        stream.seek(size - tail)
        chunk = stream.read(tail)
        index = chunk.rfind(magic)
        if index < 0 or index + cookie.size > len(chunk):
            return None
        _, archive_size, toc_offset, toc_size, _, _ = cookie.unpack_from(chunk, index)
        end = size - tail + index + cookie.size
        start = end - archive_size
        if (start < 0 or toc_size > 16 * 1024 * 1024 or toc_offset + toc_size > archive_size - cookie.size):
            raise ValueError('PyInstaller yayın yapılandırması arşivi geçersiz')
        stream.seek(start + toc_offset)
        toc = stream.read(toc_size)
        offset = 0
        found = None
        while offset < len(toc):
            if len(toc) - offset < entry.size:
                raise ValueError('PyInstaller arşiv tablosu eksik')
            length, pos, packed, unpacked, compressed, kind = entry.unpack_from(toc, offset)
            if length < entry.size or offset + length > len(toc):
                raise ValueError('PyInstaller arşiv tablosu geçersiz')
            name = toc[offset + entry.size:offset + length].rstrip(b'\x00')
            offset += length
            if name.replace(b'\\', b'/') != NAME_OF_CONFIG.encode():
                continue
            if (found is not None or kind not in (b'x', b'b') or packed > LIMIT or unpacked > LIMIT
                    or pos + packed > toc_offset or compressed not in (0, 1)):
                raise ValueError('PyInstaller yayın yapılandırması girdisi geçersiz')
            stream.seek(start + pos)
            raw = stream.read(packed)
            if compressed:
                decoder = zlib.decompressobj()
                raw = decoder.decompress(raw, LIMIT + 1)
                if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
                    raise ValueError('PyInstaller yayın yapılandırması sıkıştırması geçersiz')
            if len(raw) != unpacked or len(raw) > LIMIT:
                raise ValueError('PyInstaller yayın yapılandırması boyutu geçersiz')
            found = raw
        return found
