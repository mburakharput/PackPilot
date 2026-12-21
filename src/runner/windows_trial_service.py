"""HTTPS entry point for an operator-managed, disposable Windows test guest."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import base64
import hmac
import json
import os
import re
import ssl
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from build_receipt import verify_receipt
from generic_exe import is_reserved, workspace
from local_source_prepare import _path_has_link_component
from path_safety import resolve_existing
from recovery_storage import write
from signing_manager import load_private
from windows_test_workspace import load_receipt
from windows_trial_result import package_result

SETUP_LIMIT = 1024 * 1024 * 1024


def read_json(path, limit):
    if _path_has_link_component(path) or not path.is_file() or path.stat().st_size > limit:
        raise ValueError('Test hizmeti kaydı geçersiz.')
    return json.loads(path.read_bytes())


def trial(request, stream, size, controller, key, *, token_env=None):
    from process_tree import run_owned_command

    filename = request['filename']
    if (request.get('schema') != 1 or not re.fullmatch(r'[\w][\w. ()-]{0,159}\.exe', filename)
            or is_reserved(filename) or not 0 < size <= SETUP_LIMIT):
        raise ValueError('Windows test isteği geçersiz.')
    if not re.fullmatch(r'[a-f0-9]{32}', request.get('session_id', '')):
        raise ValueError('Test oturumu geçersiz.')
    status = {}
    with workspace(resolve_existing(tempfile.gettempdir()), status=status) as work:
        artifact, receipt_path = work / filename, work / 'receipt.json'
        with artifact.open('xb') as outgoing:
            remaining = size
            while remaining:
                chunk = stream.read(min(remaining, 1024 * 1024))
                if not chunk:
                    raise ValueError('Setup aktarımı tamamlanmadı.')
                outgoing.write(chunk)
                remaining -= len(chunk)
        write(receipt_path, request['receipt'], exclusive=True)
        receipt = load_receipt(receipt_path, artifact)
        checked = verify_receipt(artifact, receipt)
        if (checked.get('kind') != 'windows' or checked.get('sha256') != request.get('artifact_sha256')
                or any(checked.get(field) != request.get(field) for field in ('app', 'version'))):
            raise ValueError('Aktarılan Setup ve paket kaydı eşleşmiyor.')
        request_path = work / 'request.json'
        write(request_path, request, exclusive=True)
        child_env = os.environ.copy()
        if token_env:
            child_env.pop(token_env, None)
        run_owned_command([*controller, str(work)], cwd=work, check=True, timeout=1500, env=child_env)
        # Only the trusted host controller writes this record after restoring
        # the guest. The guest cannot write to the host coordination directory.
        observations = read_json(work / 'observations.json', 1024 * 1024)
        isolation = read_json(work / 'isolation.json', 16384)
        if isolation.get('session_id') != request['session_id']:
            raise ValueError('Misafir ortamı kaydı farklı bir oturuma ait.')
        payload = package_result(request, observations, machine_id=isolation['machine_id'],
                                 observed_updater_key_sha256=isolation['installed_updater_key_sha256'],
                                 guest_reset_verified=isolation.get('guest_reset_verified'), signing_key=key)
    if status.get('status') != 'completed':
        raise ValueError('Test hizmetinin geçici klasörü temizlenemedi.')
    return payload


def handler_factory(endpoint, token, controller, key, token_env):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(120)
            super().setup()

        def do_POST(self):
            if self.path != endpoint:
                self.send_error(404)
                return
            provided = self.headers.get('Authorization', '')
            if not hmac.compare_digest(provided.encode('utf-8'), ('Bearer ' + token).encode('ascii')):
                self.send_error(401)
                return
            try:
                if self.headers.get_content_type() != 'application/octet-stream' or self.headers.get('Transfer-Encoding'):
                    raise ValueError('Setup içerik türü geçersiz.')
                encoded = self.headers.get('X-PackPilot-Request', '')
                if not 0 < len(encoded) <= 8192:
                    raise ValueError('Test istek başlığı geçersiz.')
                request = json.loads(base64.b64decode(encoded, altchars=b'-_', validate=True))
                payload = trial(request, self.rfile, int(self.headers.get('Content-Length', '0')),
                                controller, key, token_env=token_env)
            except Exception as exc:
                self.log_error('Bağımsız Windows testi tamamlanamadı (%s)', type(exc).__name__)
                self.send_error(422, 'Windows trial failed')
                return
            self.send_response(200)
            self.send_header('Content-Type', 'application/zip')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    args = parser.parse_args()
    config = read_json(args.config, 16384)
    token = os.environ.get(config['token_env'], '')
    controller = config['controller']
    if (not re.fullmatch(r'[A-Za-z0-9_.~-]{16,512}', token)
            or not isinstance(controller, list) or not controller
            or not all(isinstance(arg, str) and arg for arg in controller)):
        raise ValueError('Test hizmeti kimlik doğrulaması veya misafir kontrolü yapılandırılmalı.')
    executable = Path(controller[0])
    if not executable.is_absolute() or _path_has_link_component(executable) or not executable.is_file():
        raise ValueError('Misafir kontrol aracı mutlak, normal bir dosya olmalı.')
    key_path = Path(config['test_private_key'])
    if _path_has_link_component(key_path):
        raise ValueError('Test özel anahtarı yolu bağlantı içeremez.')
    key = load_private(key_path)
    address = config.get('bind', '127.0.0.1'), config.get('port', 8443)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(config['tls_certificate'], config['tls_key'])
    handler = handler_factory(config.get('endpoint', '/windows-test'), token, controller, key, config['token_env'])
    with HTTPServer(address, handler) as server:
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
