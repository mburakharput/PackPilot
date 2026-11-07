"""Local, non-authoritative Windows test session records.

This controller never executes installers or converts observations into verified results.
"""
import json
import os
from pathlib import Path
from common_windows_test_center import plan, verify, LABELS
from windows_install_test_gate import CHECKS
from build_receipt import verify_receipt


def load_receipt(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Paket kaydı nesne olmalı')
    return data


def create_session(artifact, receipt_path, destination):
    receipt = load_receipt(receipt_path)
    session = plan(artifact, receipt)
    target = Path(destination)
    if target.exists():
        raise FileExistsError('Mevcut test oturumu üzerine yazılamaz')
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(session, ensure_ascii=False, indent=2)
    with target.open('x', encoding='utf-8') as out:
        out.write(payload + '\n')
    return session


def read_session(path):
    session = json.loads(Path(path).read_text(encoding='utf-8'))
    if session.get('platform') != 'win32' or session.get('publish_allowed') is not False:
        raise ValueError('Windows oturumu güvenli değil')
    if [entry.get('id') for entry in session.get('checklist', [])] != list(CHECKS):
        raise ValueError('Eksik test kontrolü')
    return session


def verify_session(artifact, receipt_path, evidence, signature, test_key, publisher_key=None):
    receipt = load_receipt(receipt_path)
    result = verify(artifact, receipt, evidence, signature, test_key, publisher_key)
    return result


def describe(session):
    return '\n'.join(f"{LABELS[key]}: Çalıştırılmadı" for key in CHECKS)
