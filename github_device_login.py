"""Terminal-free GitHub OAuth device authorization, for an operator-owned OAuth App.

The client ID is public. Private credentials and device tokens are never logged.
GitHub CLI remains the credential owner; this module does not store tokens.
"""
import json
import re
import shutil
import subprocess
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DEVICE_ENDPOINT = 'https://github.com/login/device/code'
TOKEN_ENDPOINT = 'https://github.com/login/oauth/access_token'
CODE_PATTERN = re.compile(r'^[A-Z0-9]{4}-[A-Z0-9]{4}$')
CLIENT_PATTERN = re.compile(r'^[A-Za-z0-9_-]{8,100}$')


class DeviceLoginError(ValueError):
    pass


def _post(url, fields, *, opener=urlopen):
    body = urlencode(fields).encode('ascii')
    req = Request(url, data=body, headers={'Accept': 'application/json',
                                           'Content-Type': 'application/x-www-form-urlencoded'}, method='POST')
    try:
        with opener(req, timeout=15) as response:
            data = response.read(16384)
        result = json.loads(data)
        if not isinstance(result, dict):
            raise ValueError('not an object')
        return result
    except (OSError, ValueError, TypeError) as exc:
        raise DeviceLoginError('GitHub kimlik doğrulama servisine erişilemedi.') from exc


def begin_device_login(client_id, *, request=_post):
    if not isinstance(client_id, str) or not CLIENT_PATTERN.fullmatch(client_id):
        raise DeviceLoginError('Geçerli bir GitHub OAuth Client ID girin.')
    result = request(DEVICE_ENDPOINT, {'client_id': client_id, 'scope': 'repo workflow'})
    code = result.get('user_code')
    uri = result.get('verification_uri')
    device = result.get('device_code')
    if not isinstance(code, str) or not CODE_PATTERN.fullmatch(code):
        raise DeviceLoginError('GitHub doğrulama kodu alınamadı.')
    if uri != 'https://github.com/login/device':
        raise DeviceLoginError('Beklenmeyen GitHub doğrulama adresi.')
    if not isinstance(device, str) or len(device) < 10:
        raise DeviceLoginError('GitHub oturum bilgisi eksik.')
    try:
        interval = max(5, int(result.get('interval', 5)))
        expiry = min(900, int(result['expires_in']))
    except (KeyError, ValueError, TypeError) as exc:
        raise DeviceLoginError('GitHub oturum zaman aşımı bilgisi geçersiz.') from exc
    if expiry <= 0:
        raise DeviceLoginError('GitHub oturumu süresi dolmuş.')
    return {'code': code, 'uri': uri, 'device_code': device, 'interval': interval,
            'expires_in': expiry, 'client_id': client_id}


def await_device_login(session, *, request=_post, pause=time.sleep, now=time.monotonic, cancelled=lambda: False):
    deadline = now() + session['expires_in']
    interval = session['interval']
    while now() < deadline:
        if cancelled():
            raise DeviceLoginError('GitHub girişi iptal edildi.')
        pause(min(interval, max(0, deadline - now())))
        if cancelled():
            raise DeviceLoginError('GitHub girişi iptal edildi.')
        response = request(TOKEN_ENDPOINT, {'client_id': session['client_id'],
                                           'device_code': session['device_code'],
                                           'grant_type': 'urn:ietf:params:oauth:grant-type:device_code'})
        token = response.get('access_token')
        if isinstance(token, str) and len(token) >= 16:
            return token
        error = response.get('error')
        if error == 'authorization_pending':
            continue
        if error == 'slow_down':
            interval += 5
            continue
        if error in ('expired_token', 'access_denied'):
            raise DeviceLoginError('GitHub girişine izin verilmedi veya süre doldu.')
        raise DeviceLoginError('GitHub giriş isteği tamamlanamadı.')
    raise DeviceLoginError('GitHub doğrulama süresi doldu.')


def register_with_cli(token, *, locate=shutil.which, execute=subprocess.run):
    gh = locate('gh')
    if not gh:
        raise DeviceLoginError('GitHub CLI kurulu değil.')
    # CLI uses its own OS credential store where available. Never put token on argv.
    try:
        result = execute([gh, 'auth', 'login', '--hostname', 'github.com',
                          '--git-protocol', 'https', '--with-token'],
                         input=token + '\n', capture_output=True, text=True,
                         timeout=35, check=False,
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.SubprocessError) as exc:
        raise DeviceLoginError('GitHub oturumu kaydedilemedi.') from exc
    if result.returncode != 0:
        raise DeviceLoginError('GitHub CLI oturumu kabul etmedi. Kimlik doğrulama ayarlarını kontrol edin.')
    return True
