"""Windows patch-EXE producer: bundle *signed* delta without publishing or installing.

The executable contains no private signing key and cannot modify an installation.
Enabling the install action requires a trusted installed updater protocol and
real Windows E2E acceptance. The EXE itself MUST be Authenticode-signed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from delivery_delta_builder import verify_signed_delivery_delta
from delivery_evidence import trusted_capability, _read_small
from secure_update import no_links


def _sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _powershell_authenticode(path, thumbprint, *, runner=subprocess.run):
    """Verify signature chain and pinned leaf thumbprint, never trust status alone."""
    if sys.platform != 'win32':
        raise RuntimeError('Authenticode denetimi gerçek Windows gerektiriyor')
    script = ("$s=Get-AuthenticodeSignature -LiteralPath $env:PACKPILOT_VERIFY_EXE; "
              "@{status=[string]$s.Status;thumb=if($s.SignerCertificate){$s.SignerCertificate.Thumbprint}else{''}} | ConvertTo-Json -Compress")
    env = dict(os.environ, PACKPILOT_VERIFY_EXE=str(path))
    result = runner(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                    env=env, capture_output=True, text=True, timeout=60, check=True)
    data = json.loads(result.stdout)
    if data.get('status') != 'Valid' or str(data.get('thumb', '')).upper() != thumbprint:
        raise ValueError('Yama EXE Authenticode imzası kayıtlı yayıncıya ait değil')
    return True


def _sign_authenticode(path, thumbprint, *, runner=subprocess.run):
    if sys.platform != 'win32':
        raise RuntimeError('Windows Authenticode imzalama gerekli')
    runner(['signtool.exe', 'sign', '/sha1', thumbprint, '/fd', 'SHA256', str(path)],
           check=True, capture_output=True, timeout=120)
    return True


def build_signed_patch_exe(*, delta_zip, delta_manifest, delta_signature,
                           capability_raw, capability_signature,
                           pinned_public_key, signing_private_key, installed_updater,
                           app_id, base_version, target_version, output_dir,
                           publisher_thumbprint, pyinstaller_runner=None,
                           authenticode_signer=None, authenticode_verifier=None):
    """Produce patch EXE + signed detached patch manifest + Ed25519 signature.

    PyInstaller and Windows Authenticode are mandatory in real production.
    Injectable runner/signers exist for deterministic non-Windows unit tests;
    no such test is evidence of a Windows executable working.
    """
    if sys.platform != 'win32' and pyinstaller_runner is None:
        raise RuntimeError('Yama EXE derlemesi Windows ortamında yapılmalı')
    if not isinstance(publisher_thumbprint, str) or not re.fullmatch(r'[0-9A-Fa-f]{40}', publisher_thumbprint):
        raise ValueError('Kayıtlı Authenticode sertifika parmak izi gerekli')
    thumb = publisher_thumbprint.upper()
    names = (delta_zip, delta_manifest, delta_signature, capability_raw,
             capability_signature, pinned_public_key, signing_private_key,
             installed_updater, output_dir)
    dz, dm, ds, cr, cs, pub, private, updater, out = [no_links(p) for p in names]
    if not out.is_dir() or any(not x.is_file() for x in (dz, dm, ds, cr, cs, pub, private, updater)):
        raise ValueError('Yama üretim girdileri veya çıktı klasörü eksik')
    if any(out == p.parent or out in p.parents for p in (dz, dm, ds, cr, cs, pub, private, updater)):
        raise ValueError('Gizli anahtar ve yama dosyaları çıktı dizininden bağımsız olmalı')
    cap = trusted_capability(cr.read_bytes(), cs.read_bytes(), pub,
                             app_id=app_id, base_version=base_version,
                             target_version=target_version)
    archive, raw, signature = dz.read_bytes(), dm.read_bytes(), ds.read_bytes()
    doc = verify_signed_delivery_delta(archive, raw, signature, pub,
                                       app_id=app_id, base_version=base_version,
                                       target_version=target_version, installed_updater=updater)
    if (doc['updater_sha256'] != cap['updater_sha256'] or
            doc['capability_sha256'] != hashlib.sha256(cr.read_bytes()).hexdigest()):
        raise ValueError('İmzalı yetenek ile delta paketi uyuşmuyor')
    key = serialization.load_pem_private_key(_read_small(private, 16384), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError('Ed25519 imza anahtarı gerekli')
    trusted = serialization.load_pem_public_key(_read_small(pub, 8192))
    if key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw) != trusted.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw):
        raise ValueError('Özel anahtar kayıtlı yayıncıya ait değil')
    stem = f'{app_id}-{target_version}-patch'
    if not re.fullmatch(r'[A-Za-z0-9_.-]+', stem):
        raise ValueError('Yama dosya adı geçersiz')
    targets = (out / (stem + '.exe'), out / (stem + '.json'), out / (stem + '.json.sig'))
    if any(x.exists() or x.is_symlink() for x in targets):
        raise ValueError('Yama çıktıları zaten var; üzerine yazılmaz')
    signer = authenticode_signer or (lambda p: _sign_authenticode(p, thumb))
    verifier = authenticode_verifier or (lambda p: _powershell_authenticode(p, thumb))
    source = no_links(Path(__file__).with_name('delivery_patch_exe_runtime.py'))
    if not source.is_file():
        raise ValueError('Yama çalıştırıcı kaynağı bulunamadı')
    written = []
    with tempfile.TemporaryDirectory(prefix='packpilot-patch-build-') as work:
        working = Path(work)
        payload = working / 'payload'
        payload.mkdir()
        for src, name in ((dz,'delta.zip'), (dm,'delta.json'), (ds,'delta.json.sig'),
                          (cr,'capability.json'), (cs,'capability.json.sig'),
                          (pub,'publisher.pem')):
            shutil.copyfile(src, payload / name)
        # Revalidate staging before freezing, no hidden private key in payload.
        from delivery_patch_exe_runtime import verify_embedded_patch
        metadata = verify_embedded_patch(payload)
        if (metadata['app_id'], metadata['base_version'], metadata['version']) != (app_id, base_version, target_version):
            raise ValueError('Dondurulan yama içeriği yanlış uygulamaya ait')
        cmd = [sys.executable, '-m', 'PyInstaller', '--onefile', '--noconfirm',
               '--clean', '--name', stem, '--distpath', str(working / 'dist'),
               '--workpath', str(working / 'build'), '--specpath', str(working),
               '--paths', str(source.parent), '--add-data', str(payload) + os.pathsep + 'patch_payload',
               str(source)]
        if pyinstaller_runner is None:
            subprocess.run(cmd, check=True, capture_output=True, timeout=900)
        else:
            pyinstaller_runner(cmd, working / 'dist' / (stem + '.exe'))
        built = working / 'dist' / (stem + '.exe')
        if not built.is_file() or built.stat().st_size < 64 or built.open('rb').read(2) != b'MZ':
            raise ValueError('Windows PE yama EXE oluşturulmadı')
        if signer(built) is not True or verifier(built) is not True:
            raise ValueError('Yama EXE Authenticode imzası doğrulanamadı')
        if not built.is_file() or built.open('rb').read(2) != b'MZ':
            raise ValueError('İmzalanmış EXE geçersiz')
        output_manifest = {
            'schema': 1, 'kind': 'delivery-patch-exe', 'app_id': app_id,
            'base_version': base_version, 'version': target_version,
            'name': targets[0].name, 'size': built.stat().st_size,
            'sha256': _sha(built), 'publisher_thumbprint': thumb,
            'delta_manifest_sha256': hashlib.sha256(raw).hexdigest(),
            'delta_signature_sha256': hashlib.sha256(signature).hexdigest(),
            'updater_sha256': doc['updater_sha256'],
            'installation_enabled': False,
        }
        serialized = (json.dumps(output_manifest, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')
        detached_sig = key.sign(serialized)
        trusted.verify(detached_sig, serialized)
        try:
            for destination, content in ((targets[0], built.read_bytes()),
                                         (targets[1], serialized), (targets[2], detached_sig)):
                with destination.open('xb') as f:
                    f.write(content)
                written.append(destination)
            if verifier(targets[0]) is not True:
                raise ValueError('Teslim edilen EXE Authenticode doğrulamasından geçmedi')
        except BaseException:
            for file in written:
                file.unlink(missing_ok=True)
            raise
    return targets


def verify_signed_patch_exe(*, patch_exe, patch_manifest, patch_signature,
                            pinned_public_key, publisher_thumbprint,
                            authenticode_verifier=None, app_id=None,
                            base_version=None, target_version=None):
    """Independent release-side verifier; never uses signing private key."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.exceptions import InvalidSignature
    exe, manifest, signature, pub = [no_links(p) for p in (patch_exe, patch_manifest, patch_signature, pinned_public_key)]
    key = serialization.load_pem_public_key(_read_small(pub, 8192))
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Ed25519 güven anahtarı gerekli')
    raw = _read_small(manifest, 65536)
    sign = _read_small(signature, 128)
    if len(sign) != 64:
        raise ValueError('Yama manifest imzası uzunluğu yanlış')
    try:
        key.verify(sign, raw)
    except InvalidSignature as exc:
        raise ValueError('Yama EXE manifest imzası geçersiz') from exc
    doc = json.loads(raw)
    fields = {'schema','kind','app_id','base_version','version','name','size','sha256',
              'publisher_thumbprint','delta_manifest_sha256','delta_signature_sha256',
              'updater_sha256','installation_enabled'}
    if (not isinstance(doc, dict) or set(doc) != fields or doc['schema'] != 1
            or doc['kind'] != 'delivery-patch-exe' or doc['installation_enabled'] is not False
            or doc['publisher_thumbprint'] != publisher_thumbprint.upper()
            or doc['name'] != exe.name or type(doc['size']) is not int
            or doc['size'] <= 0 or not isinstance(doc['sha256'], str)
            or not re.fullmatch(r'[0-9a-f]{64}', doc['sha256'])
            or exe.stat().st_size != doc['size'] or _sha(exe) != doc['sha256']):
        raise ValueError('Yama EXE sözleşmesi veya dosya özeti geçersiz')
    for field, expected in (('app_id',app_id),('base_version',base_version),('version',target_version)):
        if expected is not None and doc[field] != expected:
            raise ValueError('Yama EXE uygulama veya sürüm kimliği uyuşmuyor')
    verifier = authenticode_verifier or (lambda p: _powershell_authenticode(p, publisher_thumbprint.upper()))
    if verifier(exe) is not True:
        raise ValueError('Yama EXE yayıncı Authenticode doğrulaması başarısız')
    return doc
