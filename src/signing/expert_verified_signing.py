"""Pinned Expert Mode build and local-signature checks (never publish)."""
from pathlib import Path
import hashlib


def verified_current_build(host):
    context = host._expert_profile_context()
    if getattr(host, '_expert_build_verified_context', None) != context:
        raise ValueError('Bu kaynak için doğrulanmış derleme bulunamadı')
    if getattr(host, '_expert_build_verified_version', None) != host.version.text().strip():
        raise ValueError('Derleme sürümü değişmiş; yeniden derleyin')
    if context[1] == 'github' and getattr(host, '_expert_build_verified_commit', None) != getattr(host, '_expert_source_commit', None):
        raise ValueError('GitHub commit değişmiş; yeniden derleyin')
    result = getattr(host, '_expert_build_verified_result', None)
    if not isinstance(result, dict):
        raise ValueError('Doğrulanmış derleme makbuzu bulunamadı')
    from generic_exe import verified_result_receipt
    artifact, receipt = verified_result_receipt(result)
    return artifact, receipt, context



def verified_recovery_build(host, selected_artifact, *, allow_unselected=False):
    """Recover an existing delivery without rebuilding or trusting UI state.

    A user explicitly chooses the output. The durable delivery receipt must
    validate the on-disk bytes, selected application identity and version.
    This is local-signing evidence, NEVER a publishing authorization.
    """
    import re
    from generic_exe import verified_result_receipt
    from local_source_prepare import _path_has_link_component

    artifact = Path(selected_artifact).expanduser().absolute()
    if (_path_has_link_component(artifact) or not artifact.is_file()
            or artifact.suffix.lower() not in {'.exe', '.zip'}):
        raise ValueError('Mevcut paket normal bir EXE veya ZIP dosyası olmalı.')
    # The verifier reads the receipt in the output directory, checks the
    # file digest and applies the delivery-evidence security policy.
    from build_receipt import sha256
    result = {'artifact': str(artifact), 'sha256': sha256(artifact)}
    actual, receipt = (verified_result_receipt(result, require_managed=True)
                       if allow_unselected else verified_result_receipt(result))
    context = host._expert_profile_context()
    version = host.version.text().strip()
    if allow_unselected:
        selected_app = host.selected_application_id() if hasattr(host, 'selected_application_id') else None
        if not version or (not selected_app and not context[2]):
            version = str(receipt.get('version') or '').strip()
    if not version or receipt.get('version') != version:
        raise ValueError('Paketin kayıtlı sürümü, seçilen hedef sürümle eşleşmiyor.')
    delivery = receipt.get('delivery')
    if not isinstance(delivery, dict) or delivery.get('version') != version:
        raise ValueError('Paket teslim kimliği veya sürümü doğrulanamadı.')
    fields = getattr(host, 'expert_profile_inputs', {})
    def field(name):
        widget = fields.get(name) if isinstance(fields, dict) else None
        return str(widget.text()).strip() if widget is not None else ''
    expected_name = field('name')
    expected_app_id = field('app_id')
    if not allow_unselected:
        if not expected_name or not expected_app_id:
            raise ValueError('Kaynak Yönetimi içindeki uygulama adı ve AppId doğrulanmalı.')
        if delivery.get('name') != expected_name or delivery.get('app_id') != expected_app_id:
            raise ValueError('Seçilen paket başka uygulamaya ait: ad veya AppId eşleşmiyor.')
    else:
        # A recovered package can be selected on an otherwise empty Expert
        # page. Identify its application by the immutable registered app_id,
        # never by its filename or a guessed display label.
        from common_application_identity import declared_app_id
        registered = getattr(host, 'registered_projects', {})
        matches = [key for key, project in registered.items()
                   if project.get('enabled') is True
                   and (declared_app_id(project) or project.get('id')) == delivery.get('app_id')]
        if len(matches) == 0 and delivery.get('identity_origin') == 'local' and delivery.get('name'):
            by_name = [key for key, project in registered.items()
                       if project.get('enabled') is True
                       and str(project.get('name') or '').casefold() == str(delivery.get('name') or '').casefold()]
            if len(by_name) == 1:
                matches = by_name
            elif len(by_name) == 0:
                slug = re.sub(r'[^a-z0-9]+', '-', str(delivery.get('name')).casefold()).strip('-')
                if slug:
                    matches = [slug]
                    result['recovery_local_unregistered'] = True
        if len(matches) != 1:
            raise ValueError('Paket AppId değeri tek bir kayıtlı uygulamayla eşleşmeli.')
        current_app = host.selected_application_id()
        if current_app and current_app != matches[0]:
            raise ValueError('Seçili uygulama ile kurtarılan paketin AppId değeri farklı.')
        result['recovery_app'] = matches[0]
    if not allow_unselected and (not context[0] or not context[2]):
        raise ValueError('Önce aynı uygulamayı ve kaynağı seçin.')
    source_git = receipt.get('source_git', {})
    if context[1] == 'github' and not allow_unselected:
        commit = getattr(host, '_expert_source_commit', '')
        if (not commit or not isinstance(source_git, dict)
                or source_git.get('commit_verified') is not True
                or source_git.get('commit_sha') != commit):
            raise ValueError('GitHub commit kanıtı geçersiz veya seçilen kaynakla eşleşmiyor.')
    # Legacy local-source receipts do not carry an original-source binding.
    # Do not invent test success or a release approval from this recovery.
    if not re.fullmatch(r'[0-9a-f]{64}', str(receipt.get('source_sha256', ''))):
        raise ValueError('Derleme kaynak parmak izi bulunamadı.')
    return actual, receipt, context, result


def verify_local_sign_result(host, pending, proof):
    from signing_manager import key_status, inspect_key
    if host._expert_profile_context() != pending['context']:
        raise ValueError('İmzalama sırasında seçilen kaynak değişti')
    if pending.get('recovered'):
        artifact, receipt, _, recovered_result = verified_recovery_build(
            host, pending['artifact'], allow_unselected=pending.get('detached', False))
        if pending.get('detached') and recovered_result.get('recovery_app') != pending['app']:
            raise ValueError('Kurtarılan uygulamanın kayıtlı kimliği değişmiş')
    else:
        artifact, receipt, _ = verified_current_build(host)
    if (str(artifact) != pending['artifact'] or receipt['sha256'] != pending['sha256']
            or str(artifact) != proof.get('artifact') or proof.get('sha256') != pending['sha256']
            or proof.get('app') != pending['app']):
        raise ValueError('İmza ve derleme makbuzu farklı paketlere ait')
    signature = artifact.with_name(artifact.name + '.sig')
    if signature.is_symlink() or proof.get('signature') != str(signature):
        raise ValueError('İmza dosyası farklı veya güvenli değil')
    record = key_status(pending['config'], pending['app'])
    if record is None:
        raise ValueError('İmza anahtarı kaydı eksik')
    info = inspect_key(record['path'])
    if info['fingerprint'] != record['fingerprint'] or proof.get('fingerprint') != record['fingerprint']:
        raise ValueError('İmza anahtarının kayıtlı parmak izi değişti')
    from cryptography.hazmat.primitives import serialization
    public = serialization.load_pem_public_key(info['public_pem'])
    from artifact_message import raw_message
    with raw_message(artifact) as payload:
        public.verify(signature.read_bytes(), payload)
        if hashlib.sha256(payload).hexdigest() != pending['sha256']:
            raise ValueError('İmzalanan paket son kontrolde değişmiş')
    return True
