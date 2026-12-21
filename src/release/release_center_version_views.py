"""Pure list presentation logic. A count must always describe the visible rows."""


def filtered_versions(records, mode):
    if mode not in (0, 1, 2):
        raise ValueError('Unknown version list mode')
    return [record for record in records if
            mode == 0 or (mode == 1 and record['draft']) or
            (mode == 2 and not record['draft'])]


def version_count_label(records, mode):
    labels = {0: 'Tüm sürümler', 1: 'Taslaklar', 2: 'Yayımlanmış sürümler'}
    visible = filtered_versions(records, mode)
    count = len(visible)
    text = f'{labels[mode]}: {count} kayıt.'
    if mode == 2 and not count and records:
        drafts = len(filtered_versions(records, 1))
        if drafts:
            text += f' GitHub’da {drafts} taslak var; yayımlanmış sürüm yok.'
    if mode == 1 and not count and records:
        published = len(filtered_versions(records, 2))
        if published:
            text += f' GitHub’da {published} yayımlanmış sürüm var; taslak yok.'
    if not count and not records:
        text += ' Seçilen uygulama için GitHub sürüm kaydı bulunamadı.'
    return text
