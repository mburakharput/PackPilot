"""Human labels for detected technology, separate from the actual packager."""
import json
from pathlib import Path


def label(technology, *, desktop=None, package=None):
    package=package if isinstance(package,dict) else {}
    deps={name for group in ('dependencies','devDependencies')
          for name in (package.get(group,{}) if isinstance(package.get(group,{}),dict) else {})}
    if technology=='electron':
        return 'Next.js + Electron' if (desktop or {}).get('nextjs') or 'next' in deps else 'Electron'
    if technology in {'web','node','nextjs'} and 'next' in deps:return 'Next.js'
    return {'python':'Python','dotnet':'.NET','cpp':'C/C++','java':'Java','node':'Node.js',
            'web':'Web','nextjs':'Next.js','browser-extension':'Tarayıcı eklentisi',
            'rust':'Rust','go':'Go','flutter':'Flutter / Dart',
            'multiple':'Birden fazla teknoloji'}.get(technology,'Teknoloji belirlenemedi')


def _bounded_package(source):
    """Read declarative Node metadata only; malformed manifests are not UI failures."""
    path = Path(source) / 'package.json'
    try:
        if not path.is_file() or path.stat().st_size > 128 * 1024:
            return {}
        parsed = json.loads(path.read_text(encoding='utf-8-sig'))
        return parsed if isinstance(parsed, dict) else {}
    except (OSError, UnicodeError, ValueError, TypeError):
        return {}


def local_label(source, technology):
    root = Path(source)
    if technology=='unknown' and any(root.glob('*.py')):
        technology='python'
    from electron_project import inspect_project
    package = _bounded_package(root)
    if technology=='rust':
        from rust_windows_adapter import is_tauri
        if is_tauri(root.absolute()):
            return 'Rust + Tauri'
        from rust_special_adapter import try_detect
        mode = try_detect(root.absolute())
        if mode:
            return {'trunk':'Rust + Trunk', 'maturin':'Rust + Maturin', 'napi':'Rust + NAPI-RS', 'neon':'Rust + Neon', 'dioxus-web':'Rust + Dioxus', 'leptos-ssr':'Rust + Leptos'}.get(mode, 'Rust')
        cargo = root / 'Cargo.toml'
        if cargo.is_file() and not cargo.is_symlink() and cargo.stat().st_size <= 128 * 1024:
            ctext = cargo.read_text(encoding='utf-8-sig', errors='ignore').casefold()
            for token, sub in (
                ('slint', 'Slint'), ('eframe', 'egui/eframe'), ('egui', 'egui'),
                ('iced', 'Iced'), ('dioxus', 'Dioxus'), ('gtk4', 'GTK4'),
                ('fltk', 'FLTK'), ('bevy', 'Bevy'), ('axum', 'Axum'),
                ('actix-web', 'Actix Web'), ('rocket', 'Rocket'),
            ):
                if token in ctext:
                    return 'Rust + ' + sub
    if technology=='electron':
        from rust_electron_adapter import try_selected
        if try_selected(root):
            return 'Rust + Electron'
    if technology=='python':
        from local_source_prepare import _project_dependencies
        deps={name.lower() for name in _project_dependencies(root,scan_dotnet=False)}
        for framework in (
            'PySide6', 'PyQt6', 'PyQt5', 'CustomTkinter', 'Tkinter',
            'Kivy', 'Flet', 'wxPython', 'FastAPI', 'Django', 'Flask', 'Streamlit',
        ):
            if framework.lower() in deps:
                return 'Python + ' + framework
        for packager in ('Nuitka', 'Briefcase', 'cx_Freeze'):
            if packager.lower() in deps:
                return 'Python + ' + packager
    if technology in {'web', 'node', 'nextjs'}:
        deps = {name.lower() for group in ('dependencies', 'devDependencies')
                for name in (package.get(group, {}) if isinstance(package.get(group, {}), dict) else {})}
        for dep, sub in (
            ('next', 'Next.js'), ('react', 'React'), ('vue', 'Vue'),
            ('@angular/core', 'Angular'), ('svelte', 'Svelte'), ('vite', 'Vite'),
        ):
            if dep in deps:
                return sub
    if technology == 'dotnet':
        for pattern, sub in (('*.fsproj', 'F#'), ('*.vbproj', 'VB.NET')):
            if any(p.is_file() and not p.is_symlink() for p in root.glob(pattern)):
                return '.NET + ' + sub
        for csproj in sorted(root.glob('*.csproj')):
            if csproj.is_file() and not csproj.is_symlink() and csproj.stat().st_size <= 128 * 1024:
                text = csproj.read_text(encoding='utf-8-sig', errors='ignore').casefold()
                for token, sub in (
                    ('usewpf>true', 'WPF'), ('usewindowsforms>true', 'WinForms'),
                    ('avalonia', 'Avalonia'), ('usemaui>true', 'MAUI'),
                    ('microsoft.net.sdk.web', 'ASP.NET Core'),
                ):
                    if token in text:
                        return '.NET + ' + sub
    if technology == 'cpp':
        for fname, sub in (
            ('CMakeLists.txt', 'CMake'), ('meson.build', 'Meson'),
            ('build.ninja', 'Ninja'),
        ):
            if (root / fname).is_file() and not (root / fname).is_symlink():
                return 'C/C++ + ' + sub
        if any(p.is_file() and not p.is_symlink() for p in root.glob('*.pro')):
            return 'C/C++ + qmake'
        if any(p.is_file() and not p.is_symlink() for p in root.glob('*.vcxproj')):
            return 'C/C++ + MSBuild'
        for sln in sorted(root.glob('*.sln')):
            if sln.is_file() and not sln.is_symlink() and sln.stat().st_size <= 256 * 1024:
                stext = sln.read_text(encoding='utf-8-sig', errors='ignore').casefold()
                if any(ext in stext for ext in ('.csproj', '.fsproj', '.vbproj')):
                    return '.NET'
                if '.vcxproj' in stext:
                    return 'C/C++ + MSBuild'
    if technology == 'java':
        if (root / 'build.gradle.kts').is_file():
            return 'Java / Kotlin + Gradle'
        if (root / 'build.gradle').is_file():
            return 'Java + Gradle'
        if (root / 'pom.xml').is_file():
            return 'Java + Maven'
    if technology == 'go':
        if (root / 'wails.json').is_file():
            return 'Go + Wails'
        gomod = root / 'go.mod'
        if (root / 'FyneApp.toml').is_file() or (
            gomod.is_file() and not gomod.is_symlink()
            and 'fyne.io/fyne' in gomod.read_text(encoding='utf-8-sig', errors='ignore').casefold()
        ):
            return 'Go + Fyne'
    if technology == 'flutter' and (root / 'windows').is_dir():
        return 'Flutter Windows'
    return label(technology,desktop=inspect_project(root) if technology=='electron' else None,package=package)


def electron_packager(source):
    from electron_project import inspect_project
    desktop=inspect_project(source)
    config=desktop['config_data'] if desktop else {}
    if not config:
        config = _bounded_package(source).get('build', {})
    win=config.get('win',{}) if isinstance(config,dict) else {}
    targets=win.get('target',[]) if isinstance(win,dict) else []
    if isinstance(targets,str):targets=[targets]
    if not isinstance(targets,list):return 'Proje kurulum tarifi'
    values=[item.get('target') if isinstance(item,dict) else item for item in targets if isinstance(item,(str,dict))]
    names={value for value in values if isinstance(value,str)}
    labels={'nsis':'NSIS','nsis-web':'NSIS Web','msi':'MSI','squirrel':'Squirrel.Windows'}
    known={labels[name] for name in names if isinstance(name,str) and name in labels}
    return next(iter(known)) if len(known)==1 else 'Proje kurulum tarifi'
