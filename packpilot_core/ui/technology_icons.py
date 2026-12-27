"""Crisp inline SVG technology & sub-technology icons + inline badge row.

Zero external files or network calls. Supports composite labels rendered as:
    [icon] Python  +  [icon] FastAPI  +  [icon] PySide6
"""
from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QWidget


def _badge_svg(bg, stroke, inner, *, stroke_opacity=0.55):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        f'<rect x="1" y="1" width="22" height="22" rx="5" fill="{bg}" '
        f'stroke="{stroke}" stroke-opacity="{stroke_opacity}" stroke-width="1"/>'
        f'{inner}</svg>'
    )


def _text_badge(bg, stroke, text, *, color='#FFFFFF', size=9.2, y=15.6, weight=800):
    return _badge_svg(
        bg, stroke,
        f'<text x="12" y="{y}" text-anchor="middle" '
        f'font-family="Segoe UI,Arial,sans-serif" font-size="{size}" '
        f'font-weight="{weight}" fill="{color}">{text}</text>',
    )


_SVGS = {
    # Python & sub-technologies
    'python': _badge_svg(
        '#23456E', '#6FA8DC',
        '<path d="M12 4.3c-3 0-2.9 1.3-2.9 2.8v2h5.8v.9H7.3C5.5 10 4.2 11.3 4.2 13.5s1.3 3.4 3 3.4h1.3v-1.8c0-1.5 1.3-2.8 2.9-2.8h4.5c1.1 0 2.1-.9 2.1-2.1V7.1c0-1.7-2-2.8-6-2.8zm-1.6 1.7a.85.85 0 1 1 0 1.7.85.85 0 0 1 0-1.7z" fill="#4B8BBE"/>'
        '<path d="M12 19.7c3 0 2.9-1.3 2.9-2.8v-2H9.1V14h7.6c1.8 0 3.1-1.3 3.1-3.5s-1.3-3.4-3-3.4h-1.3v1.8c0 1.5-1.3 2.8-2.9 2.8H8.1c-1.1 0-2.1.9-2.1 2.1v3.1c0 1.7 2 2.8 6 2.8zm1.6-1.7a.85.85 0 1 1 0-1.7.85.85 0 0 1 0 1.7z" fill="#FFD43B"/>',
    ),
    'qt': _text_badge('#1F6F3D', '#6EE7B7', 'Qt', size=10.2, y=15.8),
    'fastapi': _badge_svg(
        '#009688', '#99F6E4',
        '<polygon points="13.2,4.5 7,13 11.4,13 10.4,19.5 17,10.8 12.6,10.8" fill="#FFFFFF"/>',
    ),
    'django': _text_badge('#092E20', '#44B78B', 'dj', size=9.8, y=15.6),
    'flask': _badge_svg(
        '#1E293B', '#CBD5E1',
        '<path d="M10 5.5h4M10.5 5.5v4.2L6.8 16.8a1.4 1.4 0 0 0 1.2 2h8a1.4 1.4 0 0 0 1.2-2l-3.7-7.1V5.5" '
        'fill="none" stroke="#F8FAFC" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
    ),
    'streamlit': _badge_svg(
        '#3D1219', '#FF4B4B',
        '<polygon points="12,5.5 18,17.5 12,14.5 6,17.5" fill="#FF4B4B"/>',
    ),
    'pyinstaller': _badge_svg(
        '#2B3F54', '#FCD34D',
        '<path d="M12 5.5 18 8.8v6.4L12 18.5l-6-3.3V8.8L12 5.5z" fill="none" stroke="#FCD34D" stroke-width="1.6" stroke-linejoin="round"/>'
        '<path d="M6 8.8 12 12l6-3.2M12 12v6.5" fill="none" stroke="#93C5FD" stroke-width="1.4"/>',
    ),
    'nuitka': _text_badge('#243B55', '#93C5FD', 'Nu', size=9.5, y=15.6),
    'cx_freeze': _text_badge('#1E3A5F', '#7DD3FC', 'cx', size=9.8, y=15.4),
    'briefcase': _badge_svg(
        '#3B2F1E', '#FBBF24',
        '<rect x="5.5" y="8.5" width="13" height="9" rx="1.5" fill="none" stroke="#FBBF24" stroke-width="1.6"/>'
        '<path d="M9 8.5V7a1.5 1.5 0 0 1 1.5-1.5h3A1.5 1.5 0 0 1 15 7v1.5" fill="none" stroke="#FBBF24" stroke-width="1.5"/>',
    ),
    'tkinter': _text_badge('#334155', '#93C5FD', 'Tk', size=9.8, y=15.6),
    'kivy': _text_badge('#2E3A40', '#A7F3D0', 'Kv', size=9.5, y=15.6),
    'flet': _text_badge('#2A1F4D', '#C4B5FD', 'Fl', size=9.6, y=15.6),
    'wxpython': _text_badge('#1E3A5F', '#FDE68A', 'wx', size=9.6, y=15.4),

    # JavaScript / TypeScript / Web
    'js': _text_badge('#F7DF1E', '#FEF08A', 'JS', color='#111827', size=10.6, y=16.2),
    'ts': _text_badge('#3178C6', '#93C5FD', 'TS', size=10.0, y=15.8),
    'node': _text_badge('#1B4332', '#68A063', 'Nd', size=9.6, y=15.6),
    'electron': _badge_svg(
        '#1B3A4B', '#9FEAF9',
        '<ellipse cx="12" cy="12" rx="7.8" ry="3.2" fill="none" stroke="#9FEAF9" stroke-width="1.4"/>'
        '<ellipse cx="12" cy="12" rx="7.8" ry="3.2" transform="rotate(60 12 12)" fill="none" stroke="#9FEAF9" stroke-width="1.4"/>'
        '<ellipse cx="12" cy="12" rx="7.8" ry="3.2" transform="rotate(-60 12 12)" fill="none" stroke="#9FEAF9" stroke-width="1.4"/>'
        '<circle cx="12" cy="12" r="1.6" fill="#9FEAF9"/>',
    ),
    'nextjs': _badge_svg(
        '#182235', '#94A3B8',
        '<circle cx="12" cy="12" r="7.2" fill="none" stroke="#F8FAFC" stroke-width="1.5"/>'
        '<path d="M9 15.5V8.5l7 8M15 8.5v4.5" fill="none" stroke="#F8FAFC" stroke-width="1.5" stroke-linecap="round"/>',
    ),
    'react': _badge_svg(
        '#162B3A', '#61DAFB',
        '<ellipse cx="12" cy="12" rx="7.5" ry="2.8" fill="none" stroke="#61DAFB" stroke-width="1.3"/>'
        '<ellipse cx="12" cy="12" rx="7.5" ry="2.8" transform="rotate(60 12 12)" fill="none" stroke="#61DAFB" stroke-width="1.3"/>'
        '<ellipse cx="12" cy="12" rx="7.5" ry="2.8" transform="rotate(-60 12 12)" fill="none" stroke="#61DAFB" stroke-width="1.3"/>'
        '<circle cx="12" cy="12" r="1.5" fill="#61DAFB"/>',
    ),
    'vue': _badge_svg(
        '#153B2F', '#42B883',
        '<polygon points="5,6.5 9,6.5 12,12 15,6.5 19,6.5 12,18.5" fill="#42B883"/>'
        '<polygon points="9,6.5 11.2,6.5 12,8.1 12.8,6.5 15,6.5 12,12" fill="#35495E"/>',
    ),
    'angular': _badge_svg(
        '#4A1219', '#F87171',
        '<polygon points="12,4.5 18.5,7 17.3,16 12,19 6.7,16 5.5,7" fill="#DD0031"/>'
        '<path d="M12 7.5 8.8 15.2M12 7.5l3.2 7.7M9.8 13.2h4.4" fill="none" stroke="#FFFFFF" stroke-width="1.5" stroke-linecap="round"/>',
    ),
    'svelte': _badge_svg(
        '#4D1E12', '#FF3E00',
        '<path d="M15.2 6.8c-1.3-1-3.3-.8-4.7.4L7.8 9.4c-1.4 1.2-1.7 3.1-.7 4.4.3.4.7.7 1.1.9-.3.7-.2 1.5.3 2.1 1.2 1.2 3.3 1.2 4.8 0l2.7-2.2c1.4-1.1 1.7-3 .7-4.3-.3-.4-.7-.7-1.1-.9.3-.7.2-1.5-.4-2.6z" fill="#FF3E00"/>',
    ),
    'vite': _badge_svg(
        '#2C1E57', '#A78BFA',
        '<polygon points="12,18.5 6.2,7 12,8.5 17.8,7" fill="#646CFF"/>'
        '<polygon points="13.5,5 10.2,12 12.5,11.6 11.4,16.5 15.8,9.8 13.2,10.2" fill="#FFD62E"/>',
    ),

    # Rust & sub-technologies
    'rust': _badge_svg(
        '#4B2B18', '#DEA584',
        '<circle cx="12" cy="12" r="7.2" fill="none" stroke="#DEA584" stroke-width="1.9"/>'
        '<text x="12" y="15.5" text-anchor="middle" font-family="Segoe UI,Arial,sans-serif" font-size="10.2" font-weight="800" fill="#FDE6D8">R</text>',
    ),
    'tauri': _badge_svg(
        '#154052', '#24C8DB',
        '<circle cx="14.5" cy="9.5" r="3.4" fill="none" stroke="#FFC131" stroke-width="1.9"/>'
        '<circle cx="9.5" cy="14.5" r="3.4" fill="none" stroke="#24C8DB" stroke-width="1.9"/>'
        '<circle cx="14.5" cy="9.5" r="1.2" fill="#FFC131"/>'
        '<circle cx="9.5" cy="14.5" r="1.2" fill="#24C8DB"/>',
    ),
    'slint': _text_badge('#2379F4', '#93C5FD', 'Sl', size=9.6, y=15.6),
    'egui': _text_badge('#3F2E21', '#FDBA74', 'eg', size=9.6, y=15.4),
    'iced': _text_badge('#1D3B53', '#7DD3FC', 'Ic', size=9.6, y=15.6),
    'dioxus': _text_badge('#2D2A4A', '#FCA5A5', 'Dx', size=9.4, y=15.6),
    'gtk': _text_badge('#1E4036', '#86EFAC', 'GTK', size=7.4, y=15.0),
    'fltk': _text_badge('#2D3748', '#CBD5E1', 'FL', size=9.0, y=15.5),
    'bevy': _text_badge('#232326', '#E4E4E7', 'Bv', size=9.6, y=15.6),
    'axum': _text_badge('#312E81', '#C4B5FD', 'Ax', size=9.4, y=15.6),
    'actix': _text_badge('#1E293B', '#93C5FD', 'Ac', size=9.4, y=15.6),
    'rocket': _badge_svg(
        '#4A1525', '#FB7185',
        '<path d="M12 5c2.2 2 3.2 4.8 3.2 7.5l-1.5 2.5h-3.4l-1.5-2.5C8.8 9.8 9.8 7 12 5z" fill="#FB7185"/>'
        '<path d="M10.5 15l1.5 4 1.5-4z" fill="#FDE047"/>',
    ),
    'wasm': _text_badge('#4F46E5', '#C7D2FE', 'WA', size=8.6, y=15.5),

    # .NET / C#
    'dotnet': _text_badge('#512BD4', '#C4B5FD', '.NET', size=7.8, y=15.2),
    'wpf': _text_badge('#3B2A8F', '#A5B4FC', 'WPF', size=7.2, y=15.0),
    'winforms': _text_badge('#1E3A8A', '#93C5FD', 'WF', size=8.8, y=15.4),
    'avalonia': _text_badge('#1E3A5F', '#F9A8D4', 'Av', size=9.4, y=15.6),
    'maui': _text_badge('#4C1D95', '#DDD6FE', 'MA', size=8.6, y=15.4),
    'aspnet': _text_badge('#3730A3', '#93C5FD', 'ASP', size=7.2, y=15.0),
    'fsharp': _text_badge('#378BBA', '#BAE6FD', 'F#', size=9.6, y=15.6),
    'vbnet': _text_badge('#1E40AF', '#93C5FD', 'VB', size=9.2, y=15.6),

    # C / C++
    'cpp': _text_badge('#00599C', '#93C5FD', 'C++', size=8.8, y=15.4),
    'cmake': _badge_svg(
        '#1A2E44', '#60A5FA',
        '<polygon points="12,5 18.5,18 12,15" fill="#DC2626"/>'
        '<polygon points="12,5 5.5,18 12,15" fill="#2563EB"/>'
        '<polygon points="5.5,18 18.5,18 12,15" fill="#22C55E"/>',
    ),
    'meson': _text_badge('#1F3A52', '#93C5FD', 'Ms', size=9.2, y=15.6),
    'ninja': _text_badge('#27272A', '#FCA5A5', 'Nj', size=9.4, y=15.6),
    'msbuild': _text_badge('#4C1D95', '#C4B5FD', 'MS', size=8.6, y=15.4),
    'qmake': _text_badge('#1F6F3D', '#86EFAC', 'qm', size=8.8, y=15.4),

    # Java / Kotlin
    'java': _badge_svg(
        '#4A2419', '#EA8C6E',
        '<path d="M8 12h7v3.4a3 3 0 0 1-3 3h-1a3 3 0 0 1-3-3V12z" fill="#EA2D2E"/>'
        '<path d="M15 13h1.3a1.5 1.5 0 0 1 0 3H15" fill="none" stroke="#EA2D2E" stroke-width="1.3"/>'
        '<path d="M10.5 6.5c1 1.1-1 2 0 3.1M13.5 6c1 1.1-1 2 0 3.1" fill="none" stroke="#60A5FA" stroke-width="1.3" stroke-linecap="round"/>',
    ),
    'kotlin': _badge_svg(
        '#2E1A47', '#C084FC',
        '<polygon points="5.5,5.5 18.5,5.5 12,12 18.5,18.5 5.5,18.5" fill="#A855F7"/>',
    ),
    'gradle': _text_badge('#02303A', '#5EEAD4', 'Gr', size=9.6, y=15.6),
    'maven': _text_badge('#7C2D12', '#FDBA74', 'Mv', size=9.0, y=15.6),
    'javafx': _text_badge('#1E3A5F', '#FDE68A', 'FX', size=9.2, y=15.6),

    # Go & sub-technologies
    'go': _text_badge('#00ADD8', '#BAE6FD', 'Go', size=9.8, y=15.7),
    'wails': _text_badge('#7F1D1D', '#FCA5A5', 'W', size=10.4, y=15.8),
    'fyne': _text_badge('#1D4ED8', '#93C5FD', 'Fy', size=9.6, y=15.6),

    # Flutter / Mobile / Apple / Extension / Games / Other
    'flutter': _badge_svg(
        '#10325C', '#54C5F8',
        '<path d="M13.8 4.8 6.6 12l2.2 2.2 9.4-9.4h-4.4z" fill="#54C5F8"/>'
        '<path d="M13.8 11.4 9.9 15.3l3.9 3.9h4.4l-3.9-3.9 3.9-3.9h-4.4z" fill="#38BDF8"/>',
    ),
    'dart': _text_badge('#01579B', '#40C4FF', 'Dt', size=9.5, y=15.6),
    'android': _badge_svg(
        '#14532D', '#86EFAC',
        '<path d="M7.5 13.5a4.5 4.5 0 0 1 9 0v3.5h-9z" fill="#3DDC84"/>'
        '<circle cx="10.2" cy="11.8" r=".8" fill="#14532D"/>'
        '<circle cx="13.8" cy="11.8" r=".8" fill="#14532D"/>',
    ),
    'apple': _text_badge('#27272A', '#E4E4E7', 'OS', size=9.2, y=15.6),
    'extension': _badge_svg(
        '#3B3796', '#A5B4FC',
        '<path d="M10 6a2 2 0 0 1 4 0v1h2.4a1 1 0 0 1 1 1v2.4h1a2 2 0 0 1 0 4h-1V17a1 1 0 0 1-1 1H6.6a1 1 0 0 1-1-1v-2.4H6a1.4 1.4 0 0 0 0-2.8h-.4V8a1 1 0 0 1 1-1H10V6z" fill="#A5B4FC"/>',
    ),
    'mv3': _text_badge('#1D4ED8', '#93C5FD', 'MV3', size=7.6, y=15.2),
    'mv2': _text_badge('#475569', '#CBD5E1', 'MV2', size=7.6, y=15.2),
    'firefox': _text_badge('#C2410C', '#FDBA74', 'Fx', size=9.8, y=15.7),
    'chrome': _badge_svg(
        '#1E293B', '#93C5FD',
        '<circle cx="12" cy="12" r="7.2" fill="#4285F4"/>'
        '<path d="M12 4.8a7.2 7.2 0 0 1 6.2 3.6H12V4.8z" fill="#EA4335"/>'
        '<path d="M12 4.8h6.2a7.2 7.2 0 0 1 .9 4.5l-3.1 2.7H12V4.8z" fill="#EA4335"/>'
        '<path d="M5.8 8.4A7.2 7.2 0 0 1 12 4.8v7.2l-6.2-3.6z" fill="#34A853"/>'
        '<path d="M12 12l6.2-3.6a7.2 7.2 0 0 1-6.2 10.8V12z" fill="#FBBC05"/>'
        '<circle cx="12" cy="12" r="3.4" fill="#FFFFFF"/>'
        '<circle cx="12" cy="12" r="2.5" fill="#4285F4"/>',
    ),
    'edge': _badge_svg(
        '#0F2A43', '#38BDF8',
        '<circle cx="12" cy="12" r="7.2" fill="#0C84D6"/>'
        '<path d="M6 12.5a6 6 0 0 1 11.4-2.6c-.8-.6-2-.9-3.2-.9-3.1 0-5.4 2.1-5.4 4.7 0 1.4.7 2.7 1.8 3.5A7.2 7.2 0 0 1 6 12.5z" fill="#34D399"/>'
        '<circle cx="13.2" cy="12.8" r="2.8" fill="#0F2A43"/>',
    ),
    'php': _text_badge('#4F5B93', '#C7D2FE', 'PHP', size=7.6, y=15.1),
    'ruby': _badge_svg(
        '#5B1212', '#F87171',
        '<polygon points="12,5 18,9.5 15.5,18.5 8.5,18.5 6,9.5" fill="#CC342D"/>',
    ),
    'zig': _badge_svg(
        '#3B2B0C', '#F7A41D',
        '<path d="M6 7h12l-7 10h7" fill="none" stroke="#F7A41D" stroke-width="2.1" stroke-linejoin="round"/>',
    ),
    'elixir': _text_badge('#3B1D5E', '#D8B4FE', 'Ex', size=9.6, y=15.6),
    'nim': _text_badge('#3A310B', '#FFE953', 'Nim', size=7.4, y=15.1),
    'haskell': _text_badge('#2E2654', '#C4B5FD', 'Hs', size=9.4, y=15.6),
    'lua': _text_badge('#000080', '#93C5FD', 'Lua', size=7.5, y=15.1),
    'delphi': _text_badge('#6B1D1D', '#FCA5A5', 'Dp', size=9.4, y=15.6),
    'lazarus': _text_badge('#1E3A5F', '#93C5FD', 'Lz', size=9.6, y=15.6),
    'godot': _badge_svg(
        '#24425C', '#60A5FA',
        '<circle cx="12" cy="12" r="6.3" fill="#478CBF"/>'
        '<circle cx="9.6" cy="11.5" r="1.2" fill="#FFFFFF"/>'
        '<circle cx="14.4" cy="11.5" r="1.2" fill="#FFFFFF"/>',
    ),
    'unity': _text_badge('#1F2937', '#E5E7EB', 'U', size=10.6, y=15.8),
    'unreal': _text_badge('#111827', '#CBD5E1', 'UE', size=8.8, y=15.5),
    'gamemaker': _text_badge('#111827', '#4ADE80', 'GM', size=8.4, y=15.4),
}


def _sub_icon_key(token):
    t = str(token or '').casefold().strip()
    if not t:
        return None
    # Specific frameworks / packagers / tools first
    checks = (
        (('pyside', 'pyqt', 'qt'), 'qt'),
        (('fastapi',), 'fastapi'),
        (('django',), 'django'),
        (('flask',), 'flask'),
        (('streamlit',), 'streamlit'),
        (('pyinstaller',), 'pyinstaller'),
        (('nuitka',), 'nuitka'),
        (('cx_freeze', 'cx-freeze'), 'cx_freeze'),
        (('briefcase',), 'briefcase'),
        (('customtkinter', 'tkinter'), 'tkinter'),
        (('kivy',), 'kivy'),
        (('flet',), 'flet'),
        (('wxpython',), 'wxpython'),
        (('tauri',), 'tauri'),
        (('electron',), 'electron'),
        (('next.js', 'nextjs'), 'nextjs'),
        (('react',), 'react'),
        (('vue',), 'vue'),
        (('angular',), 'angular'),
        (('svelte',), 'svelte'),
        (('vite',), 'vite'),
        (('typescript',), 'ts'),
        (('javascript',), 'js'),
        (('node.js', 'nodejs'), 'node'),
        (('slint',), 'slint'),
        (('eframe', 'egui'), 'egui'),
        (('iced',), 'iced'),
        (('dioxus',), 'dioxus'),
        (('gtk4', 'gtk'), 'gtk'),
        (('fltk',), 'fltk'),
        (('bevy',), 'bevy'),
        (('axum',), 'axum'),
        (('actix',), 'actix'),
        (('rocket',), 'rocket'),
        (('wasm', 'trunk'), 'wasm'),
        (('wpf',), 'wpf'),
        (('winforms',), 'winforms'),
        (('avalonia',), 'avalonia'),
        (('maui',), 'maui'),
        (('asp.net', 'aspnet'), 'aspnet'),
        (('f#',), 'fsharp'),
        (('vb.net',), 'vbnet'),
        (('cmake',), 'cmake'),
        (('meson',), 'meson'),
        (('ninja',), 'ninja'),
        (('msbuild',), 'msbuild'),
        (('qmake',), 'qmake'),
        (('javafx',), 'javafx'),
        (('kotlin',), 'kotlin'),
        (('gradle',), 'gradle'),
        (('maven',), 'maven'),
        (('wails',), 'wails'),
        (('fyne',), 'fyne'),
        (('flutter',), 'flutter'),
        (('dart',), 'dart'),
        (('android',), 'android'),
        (('macos', 'ios', 'xcode', 'swift'), 'apple'),
        (('godot',), 'godot'),
        (('unity',), 'unity'),
        (('unreal',), 'unreal'),
        (('gamemaker',), 'gamemaker'),
        (('php',), 'php'),
        (('ruby',), 'ruby'),
        (('zig',), 'zig'),
        (('elixir',), 'elixir'),
        (('nim',), 'nim'),
        (('haskell',), 'haskell'),
        (('lua',), 'lua'),
        (('delphi',), 'delphi'),
        (('lazarus', 'pascal'), 'lazarus'),
        (('manifest v3', 'mv3'), 'mv3'),
        (('manifest v2', 'mv2'), 'mv2'),
        (('firefox', 'gecko'), 'firefox'),
        (('chrome', 'chromium'), 'chrome'),
        (('edge',), 'edge'),
        (('eklenti', 'extension'), 'extension'),
        (('python',), 'python'),
        (('rust',), 'rust'),
        (('.net', 'c#'), 'dotnet'),
        (('c/c++', 'c++'), 'cpp'),
        (('java',), 'java'),
    )
    for keywords, key in checks:
        if any(k in t for k in keywords):
            return key
    if t == 'go' or t.startswith('go '):
        return 'go'
    return None


def technology_icon_key(label):
    """Return primary icon key for a technology label."""
    keys = technology_icon_keys(label, max_icons=1)
    return keys[0] if keys else None


def technology_icon_keys(label, max_icons=4):
    """Return ordered unique SVG keys for a label like 'Python + FastAPI + PySide6'."""
    text = str(label or '').strip()
    if not text or 'belirlenmedi' in text.casefold():
        return ()
    keys = []
    for part in text.split('+'):
        key = _sub_icon_key(part)
        if key and key not in keys:
            keys.append(key)
        if len(keys) >= max_icons:
            break
    return tuple(keys)


def _render_svg_key(key, size=18):
    svg = _SVGS[key].encode('utf-8')
    renderer = QSvgRenderer(QByteArray(svg))
    pixmap = QPixmap(QSize(size * 2, size * 2))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2.0)
    return pixmap


def technology_pixmap(label, size=18):
    """Return a crisp DPR-aware QPixmap for known technologies, else None."""
    key = technology_icon_key(label)
    if key is None:
        return None
    return _render_svg_key(key, size=size)


def technology_pixmaps(label, size=18, max_icons=4):
    """Return side-by-side crisp pixmaps for composite technology labels."""
    return tuple(_render_svg_key(k, size=size) for k in technology_icon_keys(label, max_icons=max_icons))


def technology_icon(label, size=18):
    pixmap = technology_pixmap(label, size=size)
    return QIcon(pixmap) if pixmap is not None else QIcon()


def populate_technology_row(container, label, *, size=16, prefix='', max_parts=3, label_object_name=''):
    """Populate a transparent horizontal widget as: [icon] Tech + [icon] SubTech.

    Safe to call repeatedly when source_facts refresh.
    """
    layout = container.layout()
    if layout is None:
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
    else:
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()

    container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    container.setStyleSheet('QWidget { background: transparent; border: none; } QLabel { background: transparent; border: none; }')

    def _make_label(text):
        lbl = QLabel(text, container)
        if label_object_name:
            lbl.setObjectName(label_object_name)
        lbl.setTextFormat(Qt.TextFormat.PlainText)
        lbl.setMinimumWidth(0)
        lbl.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        return lbl

    container.setMinimumWidth(0)
    container.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    raw = str(label or '').strip()
    if not raw or raw == '—' or 'belirlenmedi' in raw.casefold():
        layout.addWidget(_make_label(prefix + (raw or '—')))
        layout.addStretch(1)
        return

    if prefix:
        p_lbl = _make_label(prefix)
        layout.addWidget(p_lbl)
        layout.addSpacing(2)

    parts = [p.strip() for p in raw.split('+') if p.strip()][:max_parts]
    for index, part in enumerate(parts):
        if index > 0:
            plus = _make_label('+')
            layout.addWidget(plus)
        key = _sub_icon_key(part)
        if key is not None:
            icon_lbl = QLabel(container)
            icon_lbl.setFixedSize(size, size)
            icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon_lbl.setPixmap(_render_svg_key(key, size=size))
            layout.addWidget(icon_lbl)
        layout.addWidget(_make_label(part))
    layout.addStretch(1)
