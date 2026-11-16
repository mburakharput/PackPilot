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
    result = prepare_automatic_icon(source, work)
    assert result.read_bytes()[:4] == b'\x00\x00\x01\x00'
    assert not list(source.iterdir())
