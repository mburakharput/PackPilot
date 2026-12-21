"""Pinned-trust update discovery and staging; checking never installs anything."""
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path, PureWindowsPath
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from release_center_profiles import validate_repository

MAX_INSTALLER = 1024 ** 3
VERSION = re.compile(r'\d+\.\d+\.\d+(?:\.\d+)?\Z')


def version_tuple(value, *, installed=False):
    if installed and isinstance(value, str):
        revision = re.fullmatch(r"(\d+\.\d+\.\d+(?:\.\d+)?)-r\d+", value)
        if revision:
            value = revision.group(1)
    if not isinstance(value, str) or not VERSION.fullmatch(value):
        raise ValueError('Güncelleme sürümü geçersiz')
    numbers = tuple(map(int, value.split('.')))
    return numbers + (0,) * (4 - len(numbers))


def no_links(path):
    path = Path(path).absolute()
    if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
        raise ValueError('Güncelleme yolunda bağlantı reddedildi')
    return path


def load_policy(path):
    path = no_links(path)
    data = json.loads(path.read_text(encoding='utf-8'))
    if (not isinstance(data, dict) or type(data.get('schema')) is not int or data.get('schema') != 1
            or data.get('app') not in ('PackPilot', 'Package-Pilotage')
            or not isinstance(data.get('public_key'), str)
            or Path(data['public_key']).name != data['public_key']
            or not re.fullmatch(r'[A-Za-z0-9_-]+\.(?:pem|pub)', data['public_key'])):
        raise ValueError('Kurulumla gelen güncelleme güven politikası geçersiz')
    validate_repository(data.get('repository'))
    if 'repository_id' in data:
        from release_repository_identity import validate_id
        validate_id(data['repository_id'])
    key_path = no_links(path.parent / data['public_key'])
    key = serialization.load_pem_public_key(key_path.read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Ed25519 güncelleme güven anahtarı gerekli')
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if hashlib.sha256(raw).hexdigest() != data.get('key_sha256'):
        raise ValueError('Güncelleme güven anahtarı parmak izi uyuşmuyor')
    helper = data.get('updater')
    if helper is not None and (not isinstance(helper, dict)
            or set(helper) != {'name', 'signature', 'sha256'}
            or helper['name'] != 'Package-Pilotage-Updater.exe'
            or helper['signature'] != helper['name'] + '.sig'
            or not re.fullmatch(r'[0-9a-f]{64}', str(helper['sha256']))):
        raise ValueError('Bağımsız güncelleyici güven kaydı geçersiz')
    return data, _manifest_key(data, key)


def _manifest_key(policy, root):
    chain = policy.get('manifest_rotations', [])
    if not isinstance(chain, list) or len(chain) > 64:
        raise ValueError('Güven geçiş dizisi geçersiz')
    if not chain:
        return root
    from packpilot_core.services.security_service import verify_key_rotation_attestation
    seen = {policy['key_sha256']}
    previous = None
    key = root
    for index, document in enumerate(chain, 1):
        pem = key.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        record = verify_key_rotation_attestation(document, pem, expected_app_id=policy['app'])
        if (record['schema'] != 2 or record['sequence'] != index
                or record['new_fingerprint'] in seen):
            raise ValueError('Rotasyon sırası veya anahtar geçmişi geçersiz')
        version = version_tuple(record['bridge_version'])
        if previous is not None and version <= previous:
            raise ValueError('Köprü sürümü artmalı')
        previous = version
        seen.add(record['new_fingerprint'])
        key = serialization.load_pem_public_key(record['new_public_pem'].encode('ascii'))
    return key


def approve_manifest_rotation(policy_path, document, *, installed_version, approved=False):
    """Explicit local bridge migration. No network discovery or helper-key changes."""
    from packpilot_core.storage import locked_json_update
    if approved is not True:
        raise ValueError('Anahtar geçişi için açık onay gerekli')
    path = no_links(policy_path)
    def append(current):
        policy, active = load_policy(path)
        if policy != current:
            raise ValueError('Güven politikası değişti')
        candidate = dict(current, manifest_rotations=[*current.get('manifest_rotations', []), document])
        root = serialization.load_pem_public_key(no_links(path.parent / policy['public_key']).read_bytes())
        if hashlib.sha256(root.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest() != policy['key_sha256']:
            raise ValueError('Kök anahtar değişti')
        _manifest_key(candidate, root)
        if version_tuple(document['payload']['bridge_version']) != version_tuple(installed_version, installed=True):
            raise ValueError('Geçiş yalnız imzalanmış köprü sürümünde yapılabilir')
        return candidate
    return locked_json_update(path, append)


def verify_manifest(raw, signature, policy, key, current_version):
    if len(raw) > 65536 or len(signature) > 256:
        raise ValueError('Güncelleme manifesti veya imzası çok büyük')
    try:
        sig = bytes.fromhex(signature.decode('ascii').strip())
        if len(sig) != 64:
            raise ValueError('İmza uzunluğu geçersiz')
        key.verify(sig, raw)
    except (UnicodeError, ValueError) as exc:
        raise ValueError('Güncelleme imza biçimi geçersiz') from exc
    def unique_fields(pairs):
        result = {}
        for name, value in pairs:
            if name in result:
                raise ValueError('Güncelleme manifestinde yinelenen alan var')
            result[name] = value
        return result
    data = json.loads(raw, object_pairs_hook=unique_fields)
    if not isinstance(data, dict):
        raise ValueError('Güncelleme manifesti geçersiz')
    version = data.get('version')
    if policy.get('manifest_rotations'):
        last = policy['manifest_rotations'][-1]['payload']
        if version_tuple(current_version, installed=True) < version_tuple(last['bridge_version']):
            raise ValueError('Kurulu sürüm güven geçişinden eski')
    if version_tuple(version) <= version_tuple(current_version, installed=True):
        raise ValueError('Geriye veya aynı sürüme güncelleme engellendi')
    expected = {'schema', 'app', 'version', 'tag', 'name', 'size', 'sha256'}
    if (set(data) != expected or type(data['schema']) is not int or data['schema'] != 1
            or data['app'] != policy['app'] or data['tag'] != policy['app'] + '-v' + version
            or not isinstance(data['name'], str)
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*\.exe', data['name'], re.IGNORECASE)
            or '..' in data['name'] or PureWindowsPath(data['name']).is_reserved()
            or type(data['size']) is not int or not 0 < data['size'] <= MAX_INSTALLER
            or not isinstance(data['sha256'], str) or not re.fullmatch(r'[0-9a-f]{64}', data['sha256'])):
        raise ValueError('Güncelleme uygulama, dosya veya sürüm bilgisi uyuşmuyor')
    return data


def _url_allowed(url):
    parsed = urlsplit(url)
    return (parsed.scheme == 'https' and parsed.hostname in {
        'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'}
        and parsed.port in (None, 443) and not parsed.username and not parsed.password)


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _url_allowed(newurl):
            raise ValueError('Güncelleme indirme yönlendirmesi güvenilir değil')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, limit):
    if not _url_allowed(url):
        raise ValueError('Güvenilir HTTPS güncelleme adresi gerekli')
    # The limit is enforced while reading, including when Content-Length is absent.
    with build_opener(SafeRedirect()).open(Request(url, headers={'User-Agent': 'Package-Pilotage'}), timeout=30) as response:
        payload = response.read(limit + 1)
    if len(payload) > limit:
        raise ValueError('Güncelleme dosyası boyut sınırını aştı')
    return payload


class NoRepositoryRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('GitHub depo kimliği yönlendirmesi reddedildi')


def effective_repository(policy, *, fetch=None):
    """Resolve optional pinned repository ID, never trust mutable local settings.

    Legacy installed policies without an ID keep their pinned owner/repo.
    New policies use GitHub's immutable ID and strict HTTPS API response validation.
    """
    from release_center_profiles import validate_repository
    from release_repository_identity import validate_id
    repo_id = policy.get('repository_id')
    if repo_id is None:
        return validate_repository(policy['repository'])
    validate_id(repo_id)
    endpoint = f'https://api.github.com/repositories/{repo_id}'
    if fetch is None:
        with build_opener(NoRepositoryRedirect()).open(
                Request(endpoint, headers={'Accept': 'application/vnd.github+json',
                                            'User-Agent': 'PackPilot-Update'}), timeout=20) as response:
            payload = response.read(65537)
    else:
        payload = fetch(endpoint)
    if not isinstance(payload, (str, bytes)) or len(payload) > 65536:
        raise ValueError('GitHub depo kimliği yanıtı geçersiz')
    try:
        record = json.loads(payload)
    except (ValueError, TypeError) as exc:
        raise ValueError('GitHub depo kimliği yanıtı okunamadı') from exc
    if not isinstance(record, dict) or type(record.get('id')) is not int or record['id'] != repo_id:
        raise ValueError('GitHub depo kimliği uyuşmuyor; güncelleme durduruldu')
    name = validate_repository(record.get('full_name'))
    if record.get('private') is not False or record.get('archived') is True or record.get('disabled') is True:
        raise ValueError('Güncelleme deposu herkese açık ve etkin değil')
    return name


def asset_url(policy, tag, name):
    repository = effective_repository(policy)
    return f"https://github.com/{repository}/releases/download/{quote(tag, safe='')}/{quote(name, safe='')}"


def check(policy_path, current_version, *, run=None, fetch=None):
    policy, key = load_policy(policy_path)
    version_tuple(current_version, installed=True)
    command = ['gh', 'api', '--paginate', '--slurp',
               f"repos/{effective_repository(policy)}/releases?per_page=100"]
    raw = (run or subprocess.run)(command, check=True, capture_output=True,
                                 text=True, encoding='utf-8', timeout=60,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
    pages = json.loads(raw)
    if not isinstance(pages, list) or not all(isinstance(p, list) for p in pages):
        raise ValueError('Güncelleme yayın listesi geçersiz')
    candidates = []
    prefix = policy['app'] + '-v'
    for release in (r for page in pages for r in page):
        if not isinstance(release, dict):
            raise ValueError('Güncelleme yayın kaydı geçersiz')
        tag = release.get('tag_name', '')
        if not isinstance(tag, str) or not tag.startswith(prefix):
            continue
        version = tag[len(prefix):]
        if not VERSION.fullmatch(version):
            continue
        if release.get('draft') is not False or release.get('prerelease') is not False:
            continue
        if version_tuple(version) > version_tuple(current_version, installed=True):
            candidates.append((version_tuple(version), release, version))
    if not candidates:
        return None
    _, release, version = max(candidates, key=lambda c: c[0])
    name = policy['app'] + '-' + version + '-manifest.json'
    names = [a.get('name') for a in release.get('assets', []) if isinstance(a, dict)]
    required = [name, name + '.sig']
    if any(names.count(n) != 1 for n in required):
        raise ValueError('Güncelleme yayın dosyaları eksik veya yinelenmiş')
    fetch = fetch or download
    raw = fetch(asset_url(policy, release['tag_name'], name), 65536)
    signature = fetch(asset_url(policy, release['tag_name'], name + '.sig'), 256)
    data = verify_manifest(raw, signature, policy, key, current_version)
    if names.count(data['name']) != 1:
        raise ValueError('İmzalı manifestteki kurulum dosyası GitHub yayınında tekil değil')
    if data['version'] != version or data['tag'] != release['tag_name']:
        raise ValueError('İmzalı manifest ve GitHub sürümü uyuşmuyor')
    return {'manifest': data, 'raw': raw, 'signature': signature, 'release_assets': names}


def _installer_chunks(url, limit):
    """Bounded streaming download, with the same HTTPS redirect policy."""
    if not _url_allowed(url):
        raise ValueError('Güvenilir HTTPS güncelleme adresi gerekli')
    with build_opener(SafeRedirect()).open(Request(url, headers={'User-Agent': 'Package-Pilotage'}), timeout=30) as response:
        remaining = limit
        while True:
            chunk = response.read(min(1024 * 1024, remaining + 1))
            if not chunk:
                break
            remaining -= len(chunk)
            if remaining < 0:
                raise ValueError('Güncelleme dosyası boyut sınırını aştı')
            yield chunk


def stage(policy_path, current_version, parent, candidate, *, fetch=None):
    import shutil
    policy, key = load_policy(policy_path)
    data = verify_manifest(candidate['raw'], candidate['signature'], policy, key, current_version)
    parent = no_links(parent)
    created_parent = not parent.exists()
    parent.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix='pilotage-update-', dir=parent))
    try:
        url = asset_url(policy, data['tag'], data['name'])
        # The injectable fetch interface is retained for existing callers/tests;
        # actual network downloads never buffer the entire installer.
        chunks = (fetch(url, data['size']),) if fetch is not None else _installer_chunks(url, data['size'])
        digest = hashlib.sha256()
        count = 0
        with (directory / data['name']).open('xb') as stream:
            for chunk in chunks:
                count += len(chunk)
                if count > data['size']:
                    raise ValueError('Güncelleme dosyası boyut sınırını aştı')
                digest.update(chunk)
                stream.write(chunk)
        if count != data['size'] or digest.hexdigest() != data['sha256']:
            raise ValueError('İndirilen güncelleme SHA-256 veya boyut doğrulamasını geçemedi')
        for name, contents in (('manifest.json', candidate['raw']), ('manifest.json.sig', candidate['signature'])):
            with (directory / name).open('xb') as stream:
                stream.write(contents)
        return directory
    except BaseException:
        shutil.rmtree(directory)
        if created_parent:
            try:
                parent.rmdir()  # Only remove an empty directory we created.
            except OSError:
                pass
        raise


def verify_staged(policy_path, current_version, directory):
    policy, key = load_policy(policy_path)
    directory = no_links(directory)
    manifest = no_links(directory / 'manifest.json')
    signature = no_links(directory / 'manifest.json.sig')
    if manifest.stat().st_size > 65536 or signature.stat().st_size > 256:
        raise ValueError('Hazırlanmış güncelleme kanıtı çok büyük')
    data = verify_manifest(manifest.read_bytes(), signature.read_bytes(), policy, key, current_version)
    artifact = no_links(directory / data['name'])
    if artifact.stat().st_size != data['size']:
        raise ValueError('Hazırlanmış güncelleme boyutu değişmiş')
    with artifact.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if digest != data['sha256']:
        raise ValueError('Hazırlanmış güncelleme SHA-256 değeri değişmiş')
    return artifact



def launch_setup(policy_path, current_version, directory, *, approved=False):
    """Launch standard Setup only after pinned signature and byte verification."""
    import os
    if not approved:
        raise ValueError('Kurulum için ayrı açık onay gerekli')
    if os.name != 'nt':
        raise ValueError('Windows Setup yalnız Windows üzerinde çalıştırılabilir')
    from windows_file_locks import locked_artifact
    from build_receipt import verify_windows_pe
    artifact = verify_staged(policy_path, current_version, directory)
    # Hold both the file and ancestor paths stable across final verification
    # and process creation. No shell, silent-install flag or downloaded key.
    with locked_artifact(artifact):
        verify_staged(policy_path, current_version, directory)
        verify_windows_pe(artifact)
        process = subprocess.Popen([str(artifact)], cwd=str(artifact.parent), close_fds=True)
    return process


def launch_managed_setup(policy_path, current_version, directory, *, approved=False):
    """Start a verified Windows Setup via a detached waiter that owns temp cleanup.

    Only an installer exit code of zero permits deletion of the verified
    ephemeral staging folder. Failure and cancellation retain evidence for
    recovery. No downloaded scripts or signing keys are ever executed.
    """
    import base64
    import os
    if not approved:
        raise ValueError('Kurulum için ayrı açık onay gerekli')
    if os.name != 'nt':
        raise ValueError('Windows Setup yalnız Windows üzerinde çalıştırılabilir')
    from windows_file_locks import locked_artifact
    from build_receipt import verify_windows_pe
    directory = no_links(directory)
    # Restrict automatic removal to the exact application-created temp tree.
    temp_root = no_links(Path(tempfile.gettempdir()) / 'PackPilot-Updates')
    if directory.parent != temp_root or not directory.name.startswith('pilotage-update-'):
        raise ValueError('Otomatik kurulum yalnız güvenli geçici indirme alanını kullanır')
    artifact = verify_staged(policy_path, current_version, directory)
    with locked_artifact(artifact):
        verify_staged(policy_path, current_version, directory)
        verify_windows_pe(artifact)
        with artifact.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        # The detached Windows PowerShell process waits for Setup to finish.
        # Encode paths as base64 to prevent PowerShell source interpolation.
        encoded_exe = base64.b64encode(str(artifact).encode('utf-8')).decode('ascii')
        encoded_dir = base64.b64encode(str(directory).encode('utf-8')).decode('ascii')
        script = (
            "$ErrorActionPreference='Stop'\n"
            "$exe=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('" + encoded_exe + "'))\n"
            "$stage=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('" + encoded_dir + "'))\n"
            "try {\n"
            "  if ((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant() -ne '" + digest + "') { exit 2 }\n"
            "  $setup=Start-Process -FilePath $exe -WorkingDirectory $stage -Wait -PassThru -ErrorAction Stop\n"
            "  if ($setup.ExitCode -eq 0) {\n"
            "    $dir=Get-Item -LiteralPath $stage -Force\n"
            "    while ($dir) { if ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint) { exit 4 }; $dir=$dir.Parent }\n"
            "    foreach ($path in @($exe, (Join-Path $stage 'manifest.json'), (Join-Path $stage 'manifest.json.sig'))) {\n"
            "      [IO.File]::Delete($path)\n"
            "    }\n"
            "    [IO.Directory]::Delete($stage, $false)\n"
            "  }\n"
            "} catch { exit 3 }\n"
        )
        encoded_script = base64.b64encode(script.encode('utf-16le')).decode('ascii')
        system_root = Path(os.environ.get('SystemRoot', r'C:\\Windows'))
        powershell = no_links(system_root / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe')
        if not powershell.is_file():
            raise ValueError('Güvenilir Windows PowerShell bulunamadı')
        process = subprocess.Popen([str(powershell), '-NoProfile', '-NonInteractive',
                                    '-ExecutionPolicy', 'Bypass', '-EncodedCommand', encoded_script],
                                   cwd=str(temp_root), close_fds=True,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) |
                                                 getattr(subprocess, 'DETACHED_PROCESS', 0))
    return process
