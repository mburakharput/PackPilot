"""r238 safe optional logo choices and bounded family contract regressions."""
import io
import zipfile
import pytest
from pathlib import Path

from source_logo_selection import available_icons, reconcile_icon_choice, apply_icon_choice
from source_intelligence_catalog import catalogue

PNG = b'\x89PNG\r\n\x1a\n' + b'abc\x00'  # signature checked, not a UI rendering claim


def snapshot(*paths):
    return {'icon_candidates': list(paths), 'icon_ambiguous': True, 'execution_authorized': False}


def test_logo_scope_rejects_unlisted_and_traversal():
    evidence = snapshot('assets/app.png', '../evil.ico', '/abs/app.ico', 'app.svg', 'other\\bad.png')
    assert available_icons(evidence) == ['assets/app.png', 'app.svg']
    assert reconcile_icon_choice(evidence, 'other/app.ico') is None
    assert reconcile_icon_choice(evidence, '../evil.ico') is None


def test_logo_from_local_folder_only_if_valid_image(tmp_path):
    (tmp_path / 'assets').mkdir()
    (tmp_path / 'assets/app.png').write_bytes(PNG)
    data = {'name': 'Demo', '_source_intelligence': snapshot('assets/app.png')}
    result = apply_icon_choice(data, source=str(tmp_path), mode='computer', choice='assets/app.png')
    assert result['_icon_bytes'] == PNG and result['icon'] == 'assets/app.png'
    assert result['_explicit_icon_choice'] is True
    assert result['name'] == 'Demo'


def test_logo_not_loaded_through_symlink(tmp_path):
    outside = tmp_path / 'outside.png'
    outside.write_bytes(PNG)
    root = tmp_path / 'project'
    root.mkdir()
    try:
        (root / 'app.png').symlink_to(outside)
    except (OSError, NotImplementedError):
        return
    result = apply_icon_choice({'_source_intelligence': snapshot('app.png')},
                               source=str(root), mode='computer', choice='app.png')
    assert not result.get('_icon_bytes')


def test_archive_choice_duplicate_member_is_not_accepted(tmp_path):
    source = tmp_path / 'app.zip'
    with zipfile.ZipFile(source, 'w') as archive:
        archive.writestr('app.png', PNG)
        with pytest.warns(UserWarning, match=r"Duplicate name: 'app\.png'"):
            archive.writestr('app.png', PNG)
    result = apply_icon_choice({'name': 'Demo', '_source_intelligence': snapshot('app.png')},
                               source=str(source), mode='computer', choice='app.png')
    assert result['name'] == 'Demo'
    assert result.get('icon') == '' and not result.get('_icon_bytes')


def test_archive_valid_logo_selected(tmp_path):
    source = tmp_path / 'app.zip'
    with zipfile.ZipFile(source, 'w') as archive:
        archive.writestr('app.png', PNG)
    result = apply_icon_choice({'_source_intelligence': snapshot('app.png')},
                               source=str(source), mode='computer', choice='app.png')
    assert result.get('_icon_bytes') == PNG


def test_unknown_choice_leaves_identity_untouched(tmp_path):
    result = {'name': 'Real App', 'icon': 'configured.ico',
              '_source_intelligence': snapshot('app.png')}
    assert apply_icon_choice(result, source=str(tmp_path), mode='computer', choice='fake.ico') == result
    assert result['icon'] == 'configured.ico'


def test_family_contracts_are_candidate_only():
    paths = {'Cargo.toml', 'deny.toml', 'dist-workspace.toml',
             'go.mod', 'go.sum', 'NuGet.Config', 'test.csproj',
             'CMakeLists.txt', 'vcpkg-configuration.json',
             'pom.xml', 'gradle/verification-metadata.xml'}
    rows = catalogue(paths, lambda _: {})
    groups = rows['groups'] if 'groups' in rows else rows
    flattened = [r for entries in groups.values() for r in entries if isinstance(r, dict)]
    assert any(r['rule'] == 'cargo.deny' and r['confidence'] == 'candidate' for r in flattened)
    assert any(r['rule'] == 'vcpkg.registries' and r['confidence'] == 'candidate' for r in flattened)
    assert any(r['rule'] == 'gradle.verification' and r['confidence'] == 'candidate' for r in flattened)
    assert all(r.get('confidence') != 'verified' for r in flattened)


def test_three_views_logo_chooser_hidden_until_ambiguous(monkeypatch):
    from tests.integration.test_component_sync import _controller, Host, Chooser
    import types
    controller = _controller(monkeypatch)
    host = Host(controller)
    host.automatic_logo_choice = Chooser()
    host.expert_logo_choice = Chooser()
    host.release_center_panel.logo_choice = Chooser()
    host._source_intelligence_context = host.context
    host._source_intelligence_current = snapshot('assets/app.png', 'assets/logo.png')
    host.current_source_intelligence = lambda: host._source_intelligence_current
    controller._refresh_source_logo_controls(host)
    widgets = (host.automatic_logo_choice, host.expert_logo_choice, host.release_center_panel.logo_choice)
    assert all(w.visible and len(w.items) == 3 for w in widgets)
    host._source_logo_selection = None
    host.sender = lambda: host.automatic_logo_choice
    controller._select_source_logo(host, 1)
    assert host._source_logo_selection == ((host.context, None), 'assets/app.png')
    assert host.refreshes == [True]
    controller._refresh_source_logo_controls(host)
    assert all(w.index == 1 for w in widgets)
    controller._select_source_logo(host, 1)
    assert host.refreshes == [True]
    host._source_intelligence_current = snapshot('assets/app.png')
    controller._refresh_source_logo_controls(host)
    assert all(not w.visible for w in widgets)
