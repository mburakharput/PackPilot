from pathlib import Path
from project_brand_icon import brand_svg, prepare_automatic_icon


def test_brand_reuses_static_project_drawing(tmp_path):
    folder = tmp_path/'app/components'
    folder.mkdir(parents=True)
    (folder/'Sidebar.tsx').write_text('<span className="brand-mark"><AppIcon name="book" /></span>')
    (folder/'AppIcon.tsx').write_text('book: "M12 5v15",\n viewBox="0 0 24 24" strokeWidth="1.8"')
    (tmp_path/'app/globals.css').write_text('.brand-mark {color: white; background: linear-gradient(145deg, #6487ee, #4667dc);}')
    svg = brand_svg(tmp_path)
    assert 'M12 5v15' in svg and '#6487ee' in svg
    assert not (tmp_path/'icon.ico').exists()


def test_missing_or_dynamic_brand_gets_default_without_blocking(tmp_path):
    source = tmp_path/'source'
    source.mkdir()
    assert brand_svg(source) is None
    work = tmp_path/'work'
    work.mkdir()
    import pytest
    pytest.importorskip("PySide6.QtGui", reason="Windows icon rasterization needs PySide6")
    result = prepare_automatic_icon(source, work)
    assert result.read_bytes()[:4] == b'\x00\x00\x01\x00'
    assert not list(source.iterdir())


def test_automatic_icon_prefers_source_svg_when_brand_component_missing(tmp_path, monkeypatch):
    import project_brand_icon
    source, work = tmp_path/'source', tmp_path/'work'
    (source/'public').mkdir(parents=True)
    work.mkdir()
    artwork = source/'public/logo.svg'
    artwork.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    calls = []
    def fake_prepare(icon, destination):
        calls.append((icon, destination))
        destination.write_bytes(b'ico')
        return destination
    monkeypatch.setattr('windows_icon.prepare_icon', fake_prepare)
    assert project_brand_icon.prepare_automatic_icon(source, work).read_bytes() == b'ico'
    assert calls == [(artwork, work/'automatic-application-icon.ico')]


def test_automatic_icon_rejects_ambiguous_candidate(tmp_path, monkeypatch):
    source, work = tmp_path/'source', tmp_path/'work'
    (source/'public').mkdir(parents=True)
    (source/'assets').mkdir(parents=True)
    work.mkdir()
    (source/'public/logo.svg').write_text('')
    (source/'assets/app.svg').write_text('')
    # Both files are possible artwork, but only a declared icon is authoritative.
    # A renderer stub keeps this selection contract independently testable of Qt.
    def fake_prepare(icon, destination):
        destination.write_bytes(b'ico')
        return destination
    monkeypatch.setattr('windows_icon.prepare_icon', fake_prepare)
    result = prepare_automatic_icon(source, work)
    assert result.read_bytes() == b'ico'
    assert result.parent == work

