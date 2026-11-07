"""Uygulama kategorileri ve güvenli paketleme yetenekleri."""
SELF_APP = 'package-pilotage'

CATEGORIES = {
    'Chrome / Edge Eklentileri': {
        'İzrota': 'izrota',
        'E-Okul Yardımcısı': 'e-okul-yardimcisi',
    },
    'Windows Uygulamaları': {
        'Package Pilotage': SELF_APP,
        'RunDows': 'rundows',
        'ParaNoya': 'paranoya',
        'MediAsist': 'mediasist',
        'Öğretmen Asistanı': 'ogretmen-asistani',
        'Video Rip Studio': 'video-rip-studio',
        'Playlist Studio': 'playlist-studio',
        'Kanalizasyon': 'kanalizasyon',
        'Mizansen': 'mizansen',
    },
}
APPLICATIONS = {name: slug for group in CATEGORIES.values() for name, slug in group.items()}
VERIFIED_BUILD = {SELF_APP, 'rundows', 'paranoya', 'izrota', 'e-okul-yardimcisi', 'mediasist', 'ogretmen-asistani', 'playlist-studio', 'kanalizasyon', 'mizansen'}

