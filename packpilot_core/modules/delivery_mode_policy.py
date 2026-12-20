"""One fail-closed output-mode decision shared by Automatic, Expert and Publishing.

A mode request is not proof that a patch can be installed. Capabilities must be
verified against the exact previous release, the built layout and its updater.
"""

MODES = ('auto', 'portable_exe', 'delta', 'patch_exe', 'full', 'full_patch')
LABELS = (
    ('Akıllı Otomatik (varsayılan)', 'auto'),
    ('Yalnızca Çalıştırılabilir EXE (Portable)', 'portable_exe'),
    ('Yalnızca Delta Yama (ZIP)', 'delta'),
    ('Yalnızca Yama EXE', 'patch_exe'),
    ('Yalnızca Tam Setup EXE', 'full'),
    ('Tam Setup EXE + Yama', 'full_patch'),
)
MODE_DESCRIPTIONS = {
    'auto': 'Doğrulanmış yeteneklere göre en uygun çıktı yöntemini (Delta, Yama EXE veya Tam Setup) otomatik seçer.',
    'portable_exe': (
        'Uygulama doğrudan çalıştırılabilir biçimde derlenir. '
        'Kurulum paketi ve güncelleme yaması oluşturulmaz. '
        'Gerekli çalışma zamanı ve kaynak dosyaları korunur.'
    ),
    'delta': 'Doğrulanmış önceki sürüm ve güncelleyici kanıtıyla yalnızca imzalı Delta Yama (ZIP) üretir.',
    'patch_exe': 'İmzalı ve doğrulanmış ikili yama uygulayıcısı (Yama EXE) üretir; kurulum paketi oluşturmaz.',
    'full': 'Yalnızca tam Windows kurulum paketi (Setup EXE) üretir; yama dosyası oluşturmaz.',
    'full_patch': 'Hem tam Windows kurulum paketi (Setup EXE) hem de doğrulanmış güncelleme yaması üretir.',
}


def mode_description(mode):
    """Return the user-facing description for a valid delivery mode."""
    check_mode(mode)
    return MODE_DESCRIPTIONS[mode]


def is_portable_exe_mode(mode):
    return mode == 'portable_exe'


def check_mode(mode):
    if not isinstance(mode, str) or mode not in MODES:
        raise ValueError('Bilinmeyen üretim yöntemi; işlem durduruldu')
    return mode


def choose_delivery(mode, evidence):
    """Return exact requested deliverables; no unsupported silent fallback.

    Evidence booleans are provided ONLY after trusted release/layout/update
    verification. A caller cannot treat a source-file diff as updater support.
    """
    check_mode(mode)
    if (not isinstance(evidence, dict)
            or set(evidence) not in ({'full', 'delta', 'patch_exe'}, {'full', 'delta', 'patch_exe', 'portable_exe'})
            or any(type(evidence[k]) is not bool for k in evidence)):
        raise ValueError('Doğrulanmış paket üretim yetenekleri eksik')
    full, delta, patch = (evidence[key] for key in ('full', 'delta', 'patch_exe'))
    portable = evidence.get('portable_exe', False)
    if mode == 'auto':
        if delta:
            return ('delta',)
        if patch:
            return ('patch_exe',)
        if full:
            return ('full',)
        raise ValueError('Güvenli bir üretim yöntemi bulunamadı')
    if mode == 'portable_exe':
        if not portable:
            raise ValueError('Yalnızca Çalıştırılabilir EXE (Portable) seçildi; doğrulanmış taşınabilir derleme altyapısı gerekli. Kurulum veya yama otomatik üretilmeyecek')
        return ('portable_exe',)
    if mode == 'delta':
        if not delta:
            raise ValueError('Yalnızca Delta seçildi; doğrulanmış eski sürüm ve delta uygulayıcısı gerekli. Tam Setup otomatik üretilmeyecek')
        return ('delta',)
    if mode == 'patch_exe':
        if not patch:
            raise ValueError('Yalnızca Yama EXE seçildi; imzalı ve doğrulanmış yama uygulayıcısı gerekli. Tam Setup otomatik üretilmeyecek')
        return ('patch_exe',)
    if mode == 'full':
        if not full:
            raise ValueError('Tam Setup derleme altyapısı doğrulanamadı')
        return ('full',)
    if not full or not (delta or patch):
        raise ValueError('Tam + Yama seçildi; hem tam Setup hem de en az bir doğrulanmış yama yöntemi gerekli')
    return ('full', 'delta' if delta else 'patch_exe')


def current_generic_capabilities():
    """The generic_exe backend builds full installers and direct portable EXEs, not patches."""
    return {'full': True, 'delta': False, 'patch_exe': False, 'portable_exe': True}


def saved_mode(config, application=None):
    if not isinstance(config, dict):
        return 'auto'
    profiles = config.get('package_delivery_modes', {})
    if application and isinstance(profiles, dict):
        specific = profiles.get(application)
        if specific in MODES:
            return specific
    general = config.get('package_delivery_default', 'auto')
    return general if general in MODES else 'auto'


def store_mode(config, mode, application=None):
    check_mode(mode)
    if not isinstance(config, dict):
        raise ValueError('Uygulama ayarları geçersiz')
    if application:
        configs = config.setdefault('package_delivery_modes', {})
        if not isinstance(configs, dict):
            raise ValueError('Uygulama üretim tercihleri geçersiz')
        configs[application] = mode
    else:
        config['package_delivery_default'] = mode
