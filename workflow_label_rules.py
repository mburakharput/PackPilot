"""Pure stage captions shared by local and Actions build modes."""

def workflow_stage_labels(extension, execution_mode):
    if extension:
        return {
            0: 'Hazırlık',
            1: 'GitHub kaynak ve sürüm',
            3: 'Eklenti ZIP oluşturma',
            4: 'Yerel ZIP ve manifest doğrulama',
            6: 'Mağaza yükleme hazırlığı',
        }
    if execution_mode == 'actions':
        return {
            0: 'Hazırlık',
            1: 'GitHub kaynak ve sürüm',
            2: 'GitHub Actions / Runner',
            4: 'Artifact ve test kanıtı',
            5: 'Güvenli imzalama',
            6: 'GitHub Release hazırlığı',
        }
    return {
        0: 'Hazırlık',
        1: 'GitHub kaynak ve sürüm',
        3: 'Yerel EXE / Setup derleme ve test',
        4: 'Paket ve derleme kanıtı',
        5: 'Güvenli imzalama',
        6: 'GitHub Release hazırlığı',
    }
