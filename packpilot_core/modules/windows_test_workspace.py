"""Local, non-authoritative Windows test session records.

This controller never executes installers or converts observations into verified results.
"""
import json
import os
from pathlib import Path
from common_windows_test_center import plan, verify, LABELS
from windows_install_test_gate import CHECKS
from build_receipt import verify_receipt


def load_receipt(path, artifact=None):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Paket kaydı nesne olmalı')
    if data.get('schema') == 2 and artifact is not None:
        from generic_test_receipt import normalize
        return normalize(artifact,data)
    return data


def create_session(artifact, receipt_path, destination):
    receipt = load_receipt(receipt_path, artifact)
    session = plan(artifact, receipt)
    write_session(session, Path(destination))
    return session


def write_session(session, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(session, ensure_ascii=False, indent=2)
    with target.open('x', encoding='utf-8') as out:
        out.write(payload + '\n')


def resume_package_session(artifact, receipt_path):
    from local_source_prepare import _path_has_link_component

    artifact = Path(artifact).absolute()
    receipt = load_receipt(receipt_path, artifact)
    expected = plan(artifact, receipt)
    target = artifact.parent / '.pilotage-test-sessions' / (expected['artifact_sha256'] + '.json')
    if _path_has_link_component(target):
        raise ValueError('Test oturumu yolu bağlantı içeremez.')
    try:
        write_session(expected, target)
        session = expected
    except FileExistsError:
        session = read_session(target)
        if any(session.get(key) != expected[key] for key in ('app', 'version', 'artifact_sha256')):
            raise ValueError('Kayıtlı test oturumu bu pakete ait değil.')
    return session, target


def read_session(path):
    session = json.loads(Path(path).read_text(encoding='utf-8'))
    if session.get('platform') != 'win32' or session.get('publish_allowed') is not False:
        raise ValueError('Windows oturumu güvenli değil')
    if [entry.get('id') for entry in session.get('checklist', [])] != list(CHECKS):
        raise ValueError('Eksik test kontrolü')
    return session


def verify_session(artifact, receipt_path, evidence, signature, test_key, publisher_key=None):
    receipt = load_receipt(receipt_path, artifact)
    result = verify(artifact, receipt, evidence, signature, test_key, publisher_key)
    return result


def describe(session):
    return '\n'.join(f"{LABELS[key]}: Çalıştırılmadı" for key in CHECKS)
