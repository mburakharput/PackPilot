"""Pure, Qt-independent labels for the compact r88 operation journal.

Keep presentation decisions here; the actual row widgets, percent models and
fixed-height journal remain owned by MainWindow.
"""


STAGE_SYMBOLS = {
    'Tamamlandı': '✓',
    'Çalışıyor': '◉',
    'Bekliyor': '○',
    'Başarısız': '×',
    'Durduruldu': '!',
    'Atlandı': '—',
}


def stage_percentage_label(state, number, measured_stage):
    """Preserve r88 semantics: no fabricated percentage for unmeasured work."""
    active_number, measured_percent = measured_stage
    if state == 'Tamamlandı':
        percent = 100
    elif state == 'Bekliyor':
        percent = 0
    elif state != 'Atlandı' and number == active_number:
        percent = measured_percent
    else:
        percent = None
    return f'%{percent}' if percent is not None else '—'


def stage_summary_line(number, title, state):
    """Plain-text stage summary mirrors compact journal rows."""
    return f"{STAGE_SYMBOLS.get(state, '○')} {number:02d}  {title}  ·  {state}"
