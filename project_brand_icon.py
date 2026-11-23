"""Reuse a supported static React brand drawing; never import or execute the app."""
from pathlib import Path
import re


def brand_svg(source):
    from local_source_prepare import _path_has_link_component
    root = Path(source)
    def read(relative):
        path = root/relative
        if _path_has_link_component(path) or not path.is_file() or path.stat().st_size > 512*1024:
            return ''
        return path.read_text(encoding='utf-8-sig')
    # Only this static component contract is supported; ambiguous/dynamic artwork
    # falls back to the neutral default, never an unrelated menu/extension icon.
    text = read('app/components/Sidebar.tsx')
    marks = re.findall(r'<span\s+className="brand-mark"\s*>\s*<AppIcon\s+name="([\w-]+)"', text)
    if len(set(marks)) != 1:
        return None
    icon = read('app/components/AppIcon.tsx')
    paths = re.findall(r'(?m)^\s*'+re.escape(marks[0])+r':\s*"([^"]+)"',icon)
    if len(paths) != 1 or not re.fullmatch(r'[MmLlHhVvCcSsQqTtAaZz0-9., +\-]+',paths[0]):
        return None
    if 'viewBox="0 0 24 24"' not in icon or 'strokeWidth="1.8"' not in icon:
        return None
    rules = re.findall(r'\.brand-mark\s*\{([^}]+)\}',read('app/globals.css'))
    if len(rules) != 1:
        return None
    gradient = re.search(r'linear-gradient\(145deg,\s*(#[0-9a-fA-F]{6}),\s*(#[0-9a-fA-F]{6})\)',rules[0])
    if not gradient or not re.search(r'color:\s*white\s*;',rules[0]):
        return None
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 46 46">'
            f'<defs><linearGradient id="b" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{gradient[1]}"/><stop offset="1" stop-color="{gradient[2]}"/></linearGradient></defs>'
            '<rect width="46" height="46" rx="16" fill="url(#b)"/>'
            f'<path transform="translate(11 11)" d="{paths[0]}" fill="none" stroke="white" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def prepare_automatic_icon(source, work):
    from windows_icon import prepare_icon
    # The project's actual EXE/installer icon takes precedence over a React
    # brand-mark. Never replace a verified source icon with a generated symbol.
    from project_icon_discovery import local_icon
    candidate = local_icon(source)
    if candidate is not None:
        work = Path(work)
        result = prepare_icon(candidate, work/'automatic-application-icon.ico')
        print('APPLICATION_ICON_ORIGIN=project-source-artwork', flush=True)
        return result
    svg = brand_svg(source)
    origin = 'project-static-brand' if svg else 'neutral-default'
    if svg is None:
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256">'
               '<rect x="8" y="8" width="240" height="240" rx="52" fill="#3775b9"/>'
               '<path d="M64 87l64-33 64 33v82l-64 33-64-33z M64 87l64 34 64-34 M128 121v81 M96 70l64 34" fill="none" stroke="white" stroke-width="10" stroke-linejoin="round"/></svg>')
    work = Path(work)
    artwork = work/'automatic-application-icon.svg'
    artwork.write_text(svg,encoding='utf-8')
    result = prepare_icon(artwork,work/'automatic-application-icon.ico')
    print('APPLICATION_ICON_ORIGIN='+origin,flush=True)
    return result
