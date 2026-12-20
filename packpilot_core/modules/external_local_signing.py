"""Explicit, receipt-free, LOCAL ONLY Ed25519 signing of imported artifacts.

An imported file is NEVER a verified PackPilot build or a release candidate.
"""
from pathlib import Path
import hashlib
import re
import unicodedata


class ExternalArtifactError(ValueError):
    pass


def external_signing_identity(value):
    """An independently pinned key namespace; never borrow a registered app key."""
    value = str(value).strip().lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', value):
        raise ExternalArtifactError('Uygulama kimliği 1–64 küçük harf, rakam, _ veya - içermeli.')
    return 'external-' + value



def suggest_external_identity(path):
    """Return an editable, untrusted identity suggestion from an EXE/ZIP name."""
    stem = unicodedata.normalize('NFKD', Path(path).stem).casefold()
    stem = ''.join(c for c in stem if not unicodedata.combining(c))
    stem = re.sub(r'[^a-z0-9]+', '-', stem).strip('-')
    # Architecture suffixes may appear before or after the version suffix.
    arch = r'(?:x86|x64|amd64|arm64|32bit|64bit|win32|win64)'
    stem = re.sub(r'(?:-' + arch + r')+$', '', stem)
    stem = re.sub(r'-v?\d+(?:-\d+){1,3}$', '', stem)
    stem = re.sub(r'(?:-' + arch + r')+$', '', stem)
    return stem[:64].rstrip('-') or 'uygulama'

def inspect_external_artifact(path):
    """Pin user-selected input bytes, with no inference about its provenance."""
    from local_source_prepare import _path_has_link_component
    artifact = Path(path).expanduser().absolute()
    if (artifact.suffix.lower() not in {'.exe', '.zip'} or not artifact.is_file()
            or _path_has_link_component(artifact)):
        raise ExternalArtifactError('Sadece normal, bağlantı olmayan EXE/ZIP dosyaları seçilebilir.')
    sha = hashlib.sha256()
    with artifact.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            sha.update(chunk)
    if not artifact.stat().st_size:
        raise ExternalArtifactError('Boş paket imzalanamaz.')
    return artifact, sha.hexdigest()


def verify_external_local_signature(pending, proof):
    """Recheck selected bytes, pinned key and detached signature; no release attestation."""
    from signing_manager import key_status, inspect_key
    from cryptography.hazmat.primitives import serialization
    artifact, digest = inspect_external_artifact(pending['artifact'])
    if (str(artifact) != pending['artifact'] or digest != pending['sha256']
            or proof.get('artifact') != pending['artifact']
            or proof.get('sha256') != digest or proof.get('app') != pending['app']):
        raise ExternalArtifactError('Dış paket imzalama öncesinde veya sırasında değişmiş.')
    signature = artifact.with_name(artifact.name + '.sig')
    if signature.is_symlink() or proof.get('signature') != str(signature) or not signature.is_file():
        raise ExternalArtifactError('İmza dosyası bulunamadı veya beklenen dosya değil.')
    record = key_status(pending['config'], pending['app'])
    if record is None:
        raise ExternalArtifactError('Kayıtlı imza anahtarı bulunamadı.')
    info = inspect_key(record['path'])
    if info['fingerprint'] != record['fingerprint'] or proof.get('fingerprint') != record['fingerprint']:
        raise ExternalArtifactError('İmza anahtarı parmak izi uyuşmuyor.')
    public_key = serialization.load_pem_public_key(info['public_pem'])
    from artifact_message import raw_message
    with raw_message(artifact) as payload:
        public_key.verify(signature.read_bytes(), payload)
        if __import__('hashlib').sha256(payload).hexdigest() != digest:
            raise ExternalArtifactError('Dış paket son kontrolde değişmiş.')
    return True
