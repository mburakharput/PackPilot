"""Presentation-only state for the existing signed-release workflow.

No success state, artifact, approval or backend gate is produced here.
"""
import re

_STAGE = re.compile(r"^\[(\d+)\]\s+(.+)$")


def release_stage_heading(message, planned_stages):
    """Use only an observed stage whose exact title belongs to this launch."""
    match = _STAGE.fullmatch(str(message).strip())
    if not match:
        return None
    index = int(match[1])
    if not 1 <= index <= len(planned_stages):
        return None
    title = str(planned_stages[index - 1])
    if title != match[2].strip():
        return None
    return title


def release_approval_heading(state, description):
    """Human-readable pending approval, never an authorization decision."""
    if state == 'İşlem bekleniyor':
        return description if description else 'Kullanıcı onayı bekleniyor'
    if state == 'Tamamlandı':
        return description if description else 'Yayın seçimi tamamlandı'
    if state == 'Durduruldu':
        return description if description else 'Yayın seçimi iptal edildi'
    return None


def verified_release_completion(messages, *, app, version, target, draft, stages):
    """Presentation result only; require the same independently checked backend receipt.

    A worker exit, last [n] marker, or stage count cannot prove publication.
    """
    from automatic_release_journal import matching_universal_receipt
    receipt = matching_universal_receipt(messages, app=app, version=version,
                                         draft=draft, target=target, require_target=True)
    if receipt is None:
        return None
    substeps = {}
    if target:
        substeps['target'] = 'GitHub deposu ve hedef etiketi doğrulandı.'
        if draft or (type(receipt.get('first_release')) is bool
                     and receipt.get('reconciled') is not True):
            substeps['draft'] = 'GitHub taslağı ve dosyaları uzaktan doğrulandı.'
        if not draft:
            if type(receipt.get('first_release')) is bool:
                substeps['mode'] = 'İlk yayın' if receipt['first_release'] else 'Güncelleme'
            # universal_release.publish checks explicit approval before it can
            # return this package-bound Windows acceptance result.
            windows = receipt.get('windows_test')
            if (isinstance(windows, dict) and windows.get('status') in ('verified', 'skipped-with-approval')
                    and re.fullmatch(r'[0-9a-f]{64}', str(windows.get('artifact_sha256', '')))):
                substeps['approval'] = 'Bu paket ve hedef için açık yayın onayı doğrulandı.'
            substeps['verify'] = 'Yayımlanan dosyalar uzaktan doğrulandı.'
    return {
        'substeps': substeps,
        'heading': 'GitHub taslağı doğrulandı' if draft else 'Sürüm yayımlandı ve doğrulandı',
        'stages': [{'number': n, 'title': title, 'status': 'Tamamlandı'}
                   for n, title in enumerate(stages, 1)],
    }


def release_worker_journal_active(host):
    """One actual release job owns the live view, not the eight-stage summary.

    A user-decision modal is a separate, pre-worker view. The next launch
    clears that override. A finished worker retains its own result view.
    """
    from universal_release import DRAFT_STAGES, PUBLISH_STAGES
    return (getattr(host, 'operation_kind', None) == 'universal_release_review'
            and tuple(getattr(host, '_workflow_stage_plan', ()) or ()) in (DRAFT_STAGES, PUBLISH_STAGES)
            and not getattr(host, '_release_decision_journal_active', False))


def release_worker_stages(messages, result, plan):
    """Only exact, consecutive markers of the current worker can move rows.

    Publication success is finalized separately with the matching receipt.
    """
    from operation_result_summary import stage_summary
    accepted = []
    next_number = 1
    for message in messages:
        match = _STAGE.fullmatch(str(message).strip())
        if not match or int(match[1]) != next_number:
            continue
        if release_stage_heading(message, plan) is None:
            continue
        accepted.append(str(message))
        next_number += 1
    return stage_summary(accepted, result, plan, preserve_titles=True)


def release_worker_footer(stages, plan, result=None):
    """Match the numbered live worker row rather than a stale workflow decision."""
    from universal_release import DRAFT_STAGES
    draft = tuple(plan) == DRAFT_STAGES
    from core_workflow_evidence import normalize_exit_code
    if result is not None:
        result = normalize_exit_code(result)
    if result == 0:
        return 'GitHub taslağı doğrulandı' if draft else 'Sürüm yayımlandı ve doğrulandı'
    if result == 130:
        return 'Yayın işlemi durduruldu'
    if result is not None:
        failed = next((row['title'] for row in stages if row['status'] == 'Başarısız'), '')
        return f'{failed} · tamamlanamadı' if failed else 'Yayın işlemi tamamlanamadı'
    current = next((row for row in stages if row['status'] == 'Çalışıyor'), None)
    if current is None:
        return 'Yayın işlemi başlatılıyor'
    descriptions = (
        ('Setup ve paket kanıtları doğrulanıyor.', 'Yayın güveni ve imza anahtarı denetleniyor.',
         'Manifest imzalanıyor ve imza doğrulanıyor.', 'GitHub taslağı hazırlanıyor ve dosyalar yükleniyor.',
         'GitHub taslağındaki dosyalar uzaktan doğrulanıyor.') if draft else
        ('Setup ve imzalı manifest doğrulanıyor.', 'Yayın onayı ve Windows test kanıtı denetleniyor.',
         'Yayın geçmişi ve mevcut GitHub taslağı yeniden denetleniyor.',
         'GitHub yayın durumu güncelleniyor.', 'Yayımlanan dosyalar uzaktan doğrulanıyor.'))
    return descriptions[current['number'] - 1]
