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
    from automatic_release_journal import verified_universal_stage
    if not verified_universal_stage(messages, app=app, version=version,
                                    draft=draft, target=target):
        return None
    return {
        'heading': 'GitHub taslağı doğrulandı' if draft else 'Sürüm yayımlandı ve doğrulandı',
        'stages': [{'number': n, 'title': title, 'status': 'Tamamlandı'}
                   for n, title in enumerate(stages, 1)],
    }
