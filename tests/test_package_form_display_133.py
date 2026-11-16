from package_form_display import display_name, technology_description


def test_turkish_project_name_preserved_and_machine_name_humanized():
    assert display_name('Öğretmen Asistanı') == 'Öğretmen Asistanı'
    assert display_name('OgretmenAsistani') == 'Öğretmen Asistanı'
    assert display_name('Ogretmen-Asistani') == 'Öğretmen Asistanı'
    assert display_name('MyCustomApp') == 'My Custom App'
    assert display_name('Türkçe Uygulama') == 'Türkçe Uygulama'


def test_composite_technology_is_explained_for_everyday_users():
    text = technology_description('Next.js + Electron')
    assert all(x in text for x in ('Next.js', 'Electron', 'web', 'masaüstü'))


def test_local_explicit_turkish_display_name(tmp_path):
    import json
    from package_form_metadata import preview_fields
    (tmp_path / 'main.py').write_text('print(1)', encoding='utf8')
    (tmp_path / 'pilotage-package.json').write_text(json.dumps({
        'display_name': 'Öğretmen Asistanı', 'owner': 'mburakharput',
        'url': 'https://github.com/mburakharput/Ogretmen-Asistani'}), encoding='utf8')
    data = preview_fields(str(tmp_path))
    assert data['name'] == 'Öğretmen Asistanı'
    assert data['publisher'] == 'mburakharput'


def test_archive_explicit_display_name_without_extraction(tmp_path):
    import json
    from zipfile import ZipFile
    from archive_metadata import preview_archive
    source = tmp_path / 'example.zip'
    with ZipFile(source, 'w') as zip_file:
        zip_file.writestr('subdir/package.json', json.dumps({'name': 'ogretmen-asistani', 'version': '1.0.3'}))
        zip_file.writestr('subdir/pilotage-package.json', json.dumps({'display_name': 'Öğretmen Asistanı'}))
    data=preview_archive(source)
    assert data['name'] == 'Öğretmen Asistanı'
    assert data['version'] == '1.0.3'
