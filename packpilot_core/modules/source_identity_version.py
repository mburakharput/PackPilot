"""Read-only display labels for an Expert source's version provenance.

A GitHub release tag is a hint about the latest published release, not the
version of the inspected commit, and must never be used as build evidence.
"""


def display_version(profile, *, pending=False, error=False):
    if pending:
        return 'Kaynak inceleniyor…'
    if error:
        return 'Sürüm doğrulanamadı'
    declared = str(profile.get('version') or '').strip()
    if declared:
        return declared
    release = str(profile.get('_release_version') or '').strip()
    if release:
        return release + ' (son GitHub yayını)'
    return 'Sürüm kaynakta belirtilmemiş'
