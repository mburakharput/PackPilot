"""Submit an exact Setup to a configured independent Windows test service."""
import base64
import http.client
import io
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4
from zipfile import ZipFile

from build_receipt import sha256, verify_receipt
from local_source_prepare import _path_has_link_component
from windows_install_test_gate import CHECKS
from windows_test_workspace import load_receipt, verify_session

RESPONSE_LIMIT = 24 * 1024 * 1024
EVIDENCE = 'evidence.json'
SIGNATURE = 'evidence.sig'


def load_profile(filename):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.hazmat.primitives.serialization import load_pem_public_key

    path = Path(filename).absolute()
    if _path_has_link_component(path) or not path.is_file() or path.stat().st_size > 16384:
        raise ValueError('Geçerli bir bağımsız Windows test ortamı profili seçin.')
    profile = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(profile, dict) or profile.get('schema') != 1:
        raise ValueError('Windows test ortamı profili geçersiz.')
    endpoint = urlsplit(profile['endpoint'])
    if (endpoint.scheme != 'https' or not endpoint.hostname or endpoint.username or endpoint.password
            or endpoint.fragment or endpoint.query or not endpoint.path or endpoint.path == '/'):
        raise ValueError('Bağımsız test ortamı için geçerli bir HTTPS uç adresi gerekli.')
    key = (path.parent / profile['trusted_test_key']).absolute()
    if _path_has_link_component(key) or not key.is_file() or key.stat().st_size > 16384:
        raise ValueError('Test ortamının güvenilir açık anahtarı gerekli.')
    pem = key.read_bytes()
    if not isinstance(load_pem_public_key(pem), Ed25519PublicKey):
        raise ValueError('Test ortamı açık anahtarı Ed25519 türünde olmalı.')
    token_env = profile.get('token_env')
    if token_env is not None and (not isinstance(token_env, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{1,63}', token_env)):
        raise ValueError('Bağımsız test erişim ayarı geçersiz.')
    return endpoint, pem, token_env


def submit(endpoint, artifact, request, *, access_token=None):
    token = base64.urlsafe_b64encode(json.dumps(request, ensure_ascii=True).encode('ascii')).decode('ascii')
    connection = http.client.HTTPSConnection(endpoint.hostname, endpoint.port, timeout=1800)
    try:
        headers = {
                'Content-Type': 'application/octet-stream',
                'Content-Length': str(artifact.stat().st_size),
                'X-PackPilot-Request': token,
                'Accept': 'application/zip',
        }
        if access_token:
            headers['Authorization'] = 'Bearer ' + access_token
        with artifact.open('rb') as setup:
            connection.request('POST', endpoint.path, setup, headers)
        with connection.getresponse() as response:
            if response.status != 200 or response.headers.get_content_type() != 'application/zip':
                raise ValueError(f'Bağımsız test hizmeti başarılı sonuç döndürmedi (HTTP {response.status}).')
            payload = response.read(RESPONSE_LIMIT + 1)
    finally:
        connection.close()
    if len(payload) > RESPONSE_LIMIT:
        raise ValueError('Bağımsız test yanıtı boyut sınırını aşıyor.')
    return payload


def unpack_evidence(payload, folder):
    with ZipFile(io.BytesIO(payload)) as archive:
        entries = archive.infolist()
        names = [item.filename for item in entries]
        if (not 3 <= len(entries) <= 2 + len(CHECKS) or len(set(n.casefold() for n in names)) != len(names)
                or not {EVIDENCE, SIGNATURE}.issubset(names)
                or sum(item.file_size for item in entries) > RESPONSE_LIMIT):
            raise ValueError('Bağımsız test dosya listesi geçersiz.')
        from generic_exe import is_reserved
        for item in entries:
            name = item.filename
            if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}', name) or name.endswith('.')
                    or is_reserved(name) or item.flag_bits & 1 or (item.external_attr >> 16) & 0o170000 == 0o120000
                    or (name not in (EVIDENCE, SIGNATURE) and not name.endswith(('.json', '.txt', '.log')))):
                raise ValueError('Bağımsız test kanıtı dosya adı geçersiz.')
            if ((name == EVIDENCE and item.file_size > 65536)
                    or (name == SIGNATURE and item.file_size != 64)):
                raise ValueError('Bağımsız test kanıtı boyutu geçersiz.')
            (folder / name).write_bytes(archive.read(item))


def run(artifact, receipt_path, profile_path, *, transport=submit):
    endpoint, pem, token_env = load_profile(profile_path)
    artifact = Path(artifact).absolute()
    if _path_has_link_component(artifact) or _path_has_link_component(receipt_path):
        raise ValueError('Setup ve paket kaydı bağlantı içeremez.')
    receipt = load_receipt(receipt_path, artifact)
    verify_receipt(artifact, receipt)
    if receipt['kind'] != 'windows':
        raise ValueError('Bağımsız test için Windows Setup gerekli.')
    request = {'schema': 1, 'session_id': uuid4().hex, 'app': receipt['app'],
               'version': receipt['version'], 'artifact_sha256': receipt['sha256'], 'filename': artifact.name,
               'receipt': {key: receipt[key] for key in ('app', 'version', 'kind', 'file', 'sha256', 'size')}}
    if receipt.get('schema') == 2:
        delivery = receipt['delivery']
        request['receipt'].update(schema=2, artifact=artifact.name,
                                  delivery={key: delivery[key] for key in ('app_id', 'name', 'version', 'format', 'architecture')},
                                  technology=receipt.get('technology'))
    access_token = os.environ.get(token_env) if token_env else None
    if token_env and (not access_token or not re.fullmatch(r'[A-Za-z0-9_.~-]{16,512}', access_token)):
        raise ValueError('Bağımsız test ortamının erişim anahtarı tanımlı değil veya geçersiz.')
    payload = transport(endpoint, artifact, request, access_token=access_token)
    if len(payload) > RESPONSE_LIMIT:
        raise ValueError('Bağımsız test yanıtı boyut sınırını aşıyor.')
    records = artifact.parent / '.pilotage-independent-tests'
    if _path_has_link_component(records):
        raise ValueError('Bağımsız test kaydı yolu bağlantı içeremez.')
    records.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.receiving-', dir=records) as temporary:
        stage = Path(temporary) / 'verified'
        stage.mkdir()
        unpack_evidence(payload, stage)
        evidence, signature, key = stage / EVIDENCE, stage / SIGNATURE, stage / 'trusted-test.pem'
        key.write_bytes(pem)
        result = verify_session(artifact, receipt_path, evidence, signature, key)
        evidence_files = {entry['file'] for entry in json.loads(evidence.read_bytes())['checks'].values()}
        if evidence_files != {item.name for item in stage.iterdir()} - {EVIDENCE, SIGNATURE, key.name}:
            raise ValueError('Bağımsız test kanıtı dosyaları eşleşmiyor.')
        if result['session_id'] != request['session_id'] or sha256(artifact) != request['artifact_sha256']:
            raise ValueError('Bağımsız test sonucu bu istek veya Setup ile eşleşmiyor.')
        target = records / request['session_id']
        stage.rename(target)
    return {'evidence': str(target / EVIDENCE), 'signature': str(target / SIGNATURE),
            'test_key': str(target / key.name)}
