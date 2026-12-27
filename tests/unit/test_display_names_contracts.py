"""General display-only name formatting; IDs and registry data stay unchanged."""
from project_display_names import readable_name, project_visible_name
from registered_project_sync import project_display
from project_registry import validate


def test_general_word_boundaries_and_turkish_vocabulary():
    assert readable_name('PlaylistStudio') == 'Playlist Studio'
    assert readable_name('OgretmenAsistani') == 'Öğretmen Asistanı'
    assert readable_name('MyHTTPSClient') == 'My HTTPS Client'
    assert readable_name('My-Custom_App') == 'My Custom App'
    assert readable_name('RunDows') == 'RunDows'
    assert readable_name('ParaNoya') == 'ParaNoya'
    assert readable_name('MediAsist') == 'MediAsist'
    assert readable_name('e-Okul+') == 'e-Okul+'
    assert readable_name('e-Devlet') == 'e-Devlet'
    assert readable_name('Öğretmen Asistanı') == 'Öğretmen Asistanı'
    assert readable_name('Türkçe Ders Planı') == 'Türkçe Ders Planı'


def test_registered_source_name_wins_only_without_user_override():
    base = {'name': 'OgretmenAsistani', 'repository': 'owner/OgretmenAsistani',
            'source_facts': {'name': 'Öğretmen Asistanı'}, 'kind': 'windows'}
    assert project_visible_name(base) == 'Öğretmen Asistanı'
    assert project_display(base)['name'] == 'Öğretmen Asistanı'
    assert project_visible_name({**base, 'name': 'Kendi Özel Adım', 'name_customized': True}) == 'Kendi Özel Adım'
    assert project_visible_name({**base, 'source_facts': {'name': ''}}) == 'Öğretmen Asistanı'


def test_persisted_name_and_identity_never_changed():
    original = {'id': 'ogretmen-asistani', 'name': 'OgretmenAsistani',
                'repository': 'owner/OgretmenAsistani', 'kind': 'windows'}
    record = validate(original)
    assert record['name'] == original['name']
    assert project_display(record)['name'] == 'Öğretmen Asistanı'
    assert record['id'] == original['id']
    assert record['repository'] == original['repository']


def test_explicit_stored_multiword_labels_are_preserved():
    project = {'name': 'Türkçe Öğretmen Asistanı', 'name_customized': True}
    assert project_visible_name(project) == 'Türkçe Öğretmen Asistanı'
