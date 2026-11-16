"""Read-only build-stage preview. Hints are never execution or build evidence."""


def build_context(profile, *, application='', version='', job_status='', packager='',
                  source_version=None, target_version=None):
    """Return display values, preserving unknowns instead of inventing a recipe."""
    profile = profile if isinstance(profile, dict) else {}
    def known(value, unknown='Kaynakta algılanmadı'):
        return str(value).strip() if value is not None and str(value).strip() else unknown
    recipe = known(profile.get('recipe'), '')
    technology = known(profile.get('technology'), '')
    if recipe:
        recipe = 'Özel tarif · ' + recipe
    elif packager:
        recipe = 'Standart akış · ' + packager
    elif technology:
        recipe = 'Standart akış · ' + technology
        if technology == 'Python':
            recipe += ' / PyInstaller'
    else:
        recipe = 'Kaynak incelendiğinde belirlenir'
    return {
        'Uygulama': known(profile.get('name') or application, 'Uygulama seçilmedi'),
        # Legacy field remains for consumers outside the Expert Mode page.
        'Proje sürümü': known(profile.get('version') or version, 'Sürüm belirlenmedi'),
        'Kaynak sürümü': known(profile.get('version') if source_version is None else source_version,
                              'Kaynak sürümü algılanmadı'),
        'Hedef paket sürümü': known(target_version, 'Hedef sürüm doğrulanmadı'),
        'Teknoloji': known(profile.get('technology')),
        'Giriş dosyası': known(profile.get('entry')),
        'Derleme tarifi': recipe,
        # A saved job reference or profile hint is not a successful build.
        'Derleme durumu': known(job_status, 'Derleme kanıtı henüz doğrulanmadı'),
    }
