"""Live journal descriptions for Release Center source/PR operations.

Presentation only. Stage completion is derived from observed backend markers,
not from selecting a UI step or acknowledging a confirmation dialog.
"""


def stage_footer(stages, *, outcome=None, description=''):
    """Select the currently active verified event or the last observed result."""
    stages = tuple(stages or ())
    if not stages:
        return description or 'İşlem başlatılmayı bekliyor.'
    current = next((item for item in stages if item.get('status') in
                    ('Çalışıyor', 'İşlem bekleniyor')), None)
    if current is not None:
        return current['title'] + (' · kullanıcı onayı bekleniyor' if
                current['status'] == 'İşlem bekleniyor' else ' · devam ediyor')
    failed = next((item for item in stages if item.get('status') in
                   ('Başarısız', 'Durduruldu')), None)
    if failed is not None:
        return failed['title'] + (' · iptal edildi' if failed['status'] == 'Durduruldu'
                                   else ' · başarısız')
    last = next((item for item in reversed(stages)
                 if item.get('status') == 'Tamamlandı'), None)
    if last is not None:
        return last['title'] + (' · tamamlandı' if outcome is None
                                 else ' · başarıyla tamamlandı')
    return 'İlk alt işlem bekleniyor: ' + stages[0]['title']


def source_pr_step_for_worker(stage, *, uploading):
    """Map source worker stages to Release Center's separate 6-step timeline."""
    if not isinstance(stage, int) or not 1 <= stage <= (3 if uploading else 4):
        return None
    # Draft: one visible revalidation, branch preparation, remote PR receipt.
    # Preview: source checks (1/2), comparison and planned changes (3/4).
    if uploading:
        return 2 if stage == 1 else 4
    return 2 if stage <= 2 else 3
