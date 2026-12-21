"""r400: Windows Authenticode-signed self-check-only EXE of r397 binary candidate."""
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
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from delivery_patch_exe_builder import _powershell_authenticode, _sign_authenticode, _sha
from secure_update import no_links
from binary_patch_exe_runtime import verify_embedded_binary_candidate


def build_binary_patch_exe(*, candidate_zip, candidate_manifest, candidate_signature,
                           pinned_public_key, signing_private_key, output_dir,
                           publisher_thumbprint, pyinstaller_runner=None,
                           authenticode_signer=None, authenticode_verifier=None):
    if sys.platform != 'win32' and pyinstaller_runner is None:
        raise RuntimeError('Gerçek Windows üzerinde EXE oluşturulmalı')
    if not isinstance(publisher_thumbprint, str) or not re.fullmatch('[0-9a-fA-F]{40}', publisher_thumbprint):
        raise ValueError('Authenticode sertifika parmak izi gerekli')
    thumb = publisher_thumbprint.upper()
    paths = [no_links(p) for p in (candidate_zip, candidate_manifest, candidate_signature,
                                  pinned_public_key, signing_private_key, output_dir)]
    archive, manifest, signature, pub, secret, out = paths
    if not out.is_dir() or any(not x.is_file() for x in paths[:-1]):
        raise ValueError('Yama paketi veya çıktı klasörü eksik')
    if any(out == p.parent or out in p.parents for p in paths[:-1]):
        raise ValueError('Anahtarlar ve girdiler çıktı klasöründen bağımsız olmalı')
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    public = serialization.load_pem_public_key(pub.read_bytes())
    private = serialization.load_pem_private_key(secret.read_bytes(), password=None)
    if not isinstance(public, Ed25519PublicKey) or not isinstance(private, Ed25519PrivateKey):
        raise ValueError('Ed25519 anahtarları gerekli')
    if private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw) != public.public_bytes(Encoding.Raw, PublicFormat.Raw):
        raise ValueError('Özel anahtar güvenilir yayıncıyla uyuşmuyor')
    pin = hashlib.sha256(public.public_bytes(Encoding.Raw, PublicFormat.Raw)).hexdigest()
    with tempfile.TemporaryDirectory(prefix='packpilot-r400-') as tmp:
        work = Path(tmp)
        payload = work / 'binary_patch_payload'
        payload.mkdir()
        for source, name in ((archive, 'candidate.zip'), (manifest, 'candidate.json'),
                             (signature, 'candidate.json.sig'), (pub, 'publisher.pem')):
            shutil.copyfile(source, payload / name)
        result = verify_embedded_binary_candidate(payload, expected_key_sha256=pin)
        stem = f"PackPilot-{result['version']}-Yama"
        if not re.fullmatch(r'PackPilot-[0-9A-Za-z.-]+-Yama', stem):
            raise ValueError('Yama adı geçersiz')
        targets = (out / (stem + '.exe'), out / (stem + '.json'), out / (stem + '.json.sig'))
        if any(p.exists() or p.is_symlink() for p in targets):
            raise ValueError('Var olan yama çıktısı üzerine yazılmaz')
        runtime = no_links(Path(__file__).with_name('binary_patch_exe_runtime.py'))
        command = [sys.executable, '-m', 'PyInstaller', '--onefile', '--windowed',
                   '--clean', '--noconfirm', '--name', stem, '--distpath', str(work / 'dist'),
                   '--workpath', str(work / 'build'), '--specpath', str(work),
                   '--paths', str(runtime.parent), '--add-data',
                   str(payload) + os.pathsep + 'binary_patch_payload', str(runtime)]
        built = work / 'dist' / (stem + '.exe')
        if pyinstaller_runner is None:
            subprocess.run(command, check=True, capture_output=True, timeout=900)
        else:
            pyinstaller_runner(command, built)
        if not built.is_file() or built.stat().st_size < 64 or built.open('rb').read(2) != b'MZ':
            raise ValueError('Windows PE yama dosyası bulunamadı')
        signer = authenticode_signer or (lambda path: _sign_authenticode(path, thumb))
        verifier = authenticode_verifier or (lambda path: _powershell_authenticode(path, thumb))
        if signer(built) is not True or verifier(built) is not True:
            raise ValueError('Authenticode imzalama ve doğrulama başarısız')
        # Actual frozen executable smoke check is mandatory for real Windows
        # builds, but mock PE unit tests cannot provide Windows acceptance.
        if pyinstaller_runner is None:
            result = subprocess.run([str(built), '--self-check'], capture_output=True,
                                    text=True, timeout=90)
            if result.returncode != 0:
                raise ValueError('Gerçek Yama EXE --self-check çalıştırılamadı')
        doc = {'schema': 1, 'kind': 'packpilot-binary-patch-exe',
               'base_version': result['base_version'], 'version': result['version'],
               'name': targets[0].name, 'size': built.stat().st_size,
               'sha256': _sha(built), 'publisher_thumbprint': thumb,
               'publisher_key_sha256': pin,
               'candidate_manifest_sha256': hashlib.sha256(manifest.read_bytes()).hexdigest(),
               'installation_enabled': False, 'publication_authorized': False,
               'baseline_disk_verified': False}
        raw = (json.dumps(doc, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')
        signed = private.sign(raw)
        public.verify(signed, raw)
        written = []
        try:
            for target, content in ((targets[0], built.read_bytes()), (targets[1], raw),
                                    (targets[2], signed)):
                with target.open('xb') as f:
                    f.write(content)
                written.append(target)
            if verifier(targets[0]) is not True or _sha(targets[0]) != doc['sha256']:
                raise ValueError('Teslim edilen Yama EXE doğrulanamadı')
        except BaseException:
            for p in written:
                p.unlink(missing_ok=True)
            raise
        return targets
