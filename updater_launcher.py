"""Verify a shipped helper, copy it out of the installation, then wait for readiness."""
import hashlib
import os
from pathlib import Path
import subprocess
import uuid

from secure_update import load_policy, no_links, verify_staged
from build_receipt import verify_windows_pe


def helper_payload(policy_path, installed_directory):
    policy, key = load_policy(policy_path)
    helper = policy.get('updater')
    if helper is None:
        raise ValueError('Kurulumla gelen güvenilir güncelleyici kaydı yok')
    directory = no_links(installed_directory)
    artifact = no_links(directory / helper['name'])
    signature = no_links(directory / helper['signature'])
    if artifact.stat().st_size > 100 * 1024 * 1024 or signature.stat().st_size != 64:
        raise ValueError('Bağımsız güncelleyici veya imza boyutu geçersiz')
    payload = artifact.read_bytes()
    if hashlib.sha256(payload).hexdigest() != helper['sha256']:
        raise ValueError('Bağımsız güncelleyici SHA-256 kaydıyla eşleşmiyor')
    key.verify(signature.read_bytes(), payload)
    verify_windows_pe(artifact)
    return artifact, payload


def launch(policy_path, current_version, directory, installed_directory, *, approved=False):
    if not approved:
        raise ValueError('Kurulum için ayrı açık onay gerekli')
    if os.name != 'nt':
        raise ValueError('Bağımsız güncelleyici yalnız Windows içindir')
    from independent_updater import locked_artifact
    directory = no_links(directory)
    verify_staged(policy_path, current_version, directory)
    policy, _ = load_policy(policy_path)
    original = no_links(Path(installed_directory) / policy['updater']['name'])
    with locked_artifact(original):
        _, payload = helper_payload(policy_path, installed_directory)
    # Run the trusted copy from staging: the installer can replace the installed helper.
    target = no_links(directory / original.name)
    with target.open('xb') as stream:
        stream.write(payload)
    token = uuid.uuid4().hex
    ready = directory / ('update-handshake-' + token + '.json')
    command = [str(target), '--directory', str(directory), '--wait-pid', str(os.getpid()),
               '--approve-install', '--ready-file', str(ready), '--ready-token', token]
    from process_tree import popen_group_options
    options = popen_group_options()
    options['creationflags'] = options.get('creationflags', 0) | subprocess.CREATE_NO_WINDOW
    with locked_artifact(target):
        if hashlib.sha256(target.read_bytes()).hexdigest() != policy['updater']['sha256']:
            raise ValueError('Hazırlanan güncelleyici kopyası değişmiş')
        with (directory / 'updater.log').open('xb') as log:
            process = subprocess.Popen(command, cwd=str(directory), stdout=log,
                                       stderr=subprocess.STDOUT, **options)
    return {'process': process, 'ready_file': ready, 'token': token,
            'parent_pid': os.getpid()}


def is_ready(pending):
    import json
    path = no_links(pending['ready_file'])
    if not path.exists():
        return False
    if path.stat().st_size > 4096:
        raise ValueError('Güncelleyici hazır bildirimi çok büyük')
    data = json.loads(path.read_bytes())
    if (data.get('schema') != 1 or data.get('token') != pending['token']
            or data.get('parent_pid') != pending['parent_pid']):
        raise ValueError('Güncelleyici hazır bildirimi uyuşmuyor')
    return pending['process'].poll() is None
