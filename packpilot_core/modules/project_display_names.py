"""Repository-independent, display-only application name resolution.

Repository slugs remain immutable source identifiers.  This helper never
uses guessed names as publishing, signing or update authority.
"""
import re
import unicodedata


def turkish_sort_key(value):
    alphabet = 'abcçdefgğhıijklmnoöprsştuüvyz'
    normalized = unicodedata.normalize('NFC', value).translate(str.maketrans('Iİ', 'ıi')).lower()
    positions = {letter: index for index, letter in enumerate(alphabet)}
    return tuple(positions.get(letter, len(alphabet) + ord(letter)) for letter in normalized)


# Only vocabulary-level Turkish conversions; never a repository-specific alias.
# A technical identifier cannot reliably reconstruct arbitrary Turkish letters.
_WORD_ENDINGS = frozenset({
    'app', 'application', 'assistant', 'asistan', 'asistani', 'studio',
    'manager', 'editor', 'client', 'pilot', 'tool', 'tools', 'center',
    'merkezi', 'yonetimi', 'uygulamasi', 'yardimcisi', 'player',
    'downloader', 'browser', 'viewer', 'tracker', 'helper', 'system',
    'project', 'service', 'server', 'portal', 'desktop', 'mobile',
})
_TURKISH_WORDS = {
    'ogretmen': 'Öğretmen', 'asistani': 'Asistanı', 'asistan': 'Asistan',
    'yardimcisi': 'Yardımcısı', 'uygulamasi': 'Uygulaması',
    'turkce': 'Türkçe', 'ogrenci': 'Öğrenci', 'sinif': 'Sınıf',
    'yonetimi': 'Yönetimi', 'guncelleme': 'Güncelleme',
}


_BRAND_HYPHEN_RE = re.compile(r'[a-zçğıöşü]{1,2}-[A-ZÇĞİÖŞÜ][^\s-]+')


def is_hyphenated_brand_name(value):
    """Return True for authored hyphenated brand names like 'e-Okul+' or 'e-Devlet'."""
    name = str(value or '').strip()
    return '-' in name and '_' not in name and bool(_BRAND_HYPHEN_RE.fullmatch(name))


def readable_name(value):
    """Display-only humanization; technical IDs and user-authored text remain intact.

    Spacing uses general camel-case/acronym/separator boundaries. Turkish
    letters are preserved when already authored. A small *word* vocabulary
    can restore unambiguous ASCII Turkish spellings; unknown spellings are
    never guessed, and literal multiword names are never rewritten.
    """
    if not isinstance(value, str):
        return ''
    name = ' '.join(value.strip().split())[:100]
    if not name:
        return ''
    if any(char.isspace() for char in name):
        return name
    if is_hyphenated_brand_name(name):
        return name
    separated = '_' in name or '-' in name
    name = re.sub(r'[_-]+', ' ', name)
    if not separated:
        candidate = re.sub(r'(?<=[a-zçğıöşü0-9])(?=[A-ZÇĞİÖŞÜ])', ' ', name)
        candidate = re.sub(r'(?<=[A-ZÇĞİÖŞÜ])(?=[A-ZÇĞİÖŞÜ][a-zçğıöşü])', ' ', candidate)
        parts = candidate.split()
        # Two-piece CamelCase might instead be an intentionally stylized
        # one-word brand (RunDows, ParaNoya, etc.). Only divide when the
        # second part is an identifiable *general* word or both parts are
        # Turkish vocabulary. A declared multiword name is always preferred.
        if len(parts) != 2 or parts[-1].casefold() in _WORD_ENDINGS or (
                all(w.casefold() in _TURKISH_WORDS for w in parts)):
            name = candidate
    words = name.split()
    return ' '.join(_TURKISH_WORDS.get(word.casefold(), (word[:1].upper() + word[1:] if separated else word))
                    for word in words)


def project_visible_name(project):
    """Use the detected product label where it belongs to this registered source.

    Never modify persisted names, update IDs, release tags or repository URLs.
    Respect explicitly customized labels and only use fresh source facts for
    automatically named catalog entries.
    """
    if not isinstance(project, dict):
        return ''
    stored = project.get('name', '')
    if project.get('name_customized') is True:
        return stored.strip() if isinstance(stored, str) else ''
    facts = project.get('source_facts') or {}
    if automatic_name_allowed(project) and isinstance(facts, dict) and facts.get('name'):
        fact_name = str(facts['name']).strip()
        repo = project.get('repository', '')
        slug = repo.rsplit('/', 1)[-1] if isinstance(repo, str) and '/' in repo else ''
        if slug and fact_name.casefold() == slug.casefold() and fact_name.islower() and not slug.islower():
            return readable_name(slug)
        return readable_name(fact_name)
    return readable_name(stored)


def automatic_name_allowed(project):
    """Upgrade old slug-named records, not user-customized application labels."""
    if project.get('name_customized') is True:
        return False
    if project.get('auto_name') is True:
        return True
    repository = project.get('repository', '')
    if not isinstance(repository, str) or '/' not in repository:
        return False
    slug = repository.rsplit('/', 1)[-1]
    stored = project.get('name', '')
    return isinstance(stored, str) and stored.casefold() in {
        slug.casefold(), readable_name(slug).casefold(), repository.casefold()}


def sourced_name(project, facts, existing=()):
    """Resolve an automatically detected name without producing duplicates."""
    if not automatic_name_allowed(project) or not isinstance(facts, dict):
        return None
    proposed = readable_name(facts.get('name'))
    if not proposed:
        return None
    if proposed.casefold() == project.get('name', '').casefold():
        return None
    names = {name.casefold() for name in existing if isinstance(name, str)}
    if proposed.casefold() in names:
        # Multiple unrelated owners may ship applications with the same name.
        # Do not replace an existing app's identity with a duplicate label.
        return None
    return proposed
