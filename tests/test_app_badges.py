from app_badges import badge_initials, badge_color


def test_badge_initials_keep_names_short_and_readable():
    assert badge_initials('Playlist Studio') == 'PS'
    assert badge_initials('RunDows') == 'RU'
    assert badge_initials('Öğretmen Asistanı')[:1] in ('Ö', 'O')


def test_badge_color_is_stable_per_project_and_kind():
    assert badge_color('rundows', 'windows') == badge_color('rundows', 'windows')
    assert badge_color('izrota', 'extension').startswith('#')
