from source_components import application_component_choices, discover_components

TAURI = '{"productName":"x"}'


def choices(paths):
    return application_component_choices(paths, discover_components(paths))


def test_sibling_frontend_and_src_tauri_are_one_application():
    paths = ['desk/frontend/package.json', 'desk/src-tauri/Cargo.toml', 'desk/src-tauri/tauri.conf.json']
    assert len(choices(paths)) <= 1


def test_two_tauri_products_stay_distinct_with_their_frontends():
    paths = []
    for app in ('apps/a', 'apps/b'):
        paths += [app + '/ui/package.json', app + '/src-tauri/Cargo.toml', app + '/src-tauri/tauri.conf.json']
    assert choices(paths) == ['apps/a', 'apps/b']
