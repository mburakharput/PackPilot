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


def local_label(source, technology):
    if technology=='unknown' and any(Path(source).glob('*.py')):
        technology='python'
    from electron_project import inspect_project
    path=Path(source)/'package.json'
    package={}
    if path.is_file() and path.stat().st_size<=128*1024:
        package=json.loads(path.read_text(encoding='utf-8-sig'))
    if technology=='python':
        from local_source_prepare import _project_dependencies
        deps={name.lower() for name in _project_dependencies(source,scan_dotnet=False)}
        for framework in ('PySide6','PyQt6','PyQt5'):
            if framework.lower() in deps:return 'Python + '+framework
    return label(technology,desktop=inspect_project(source) if technology=='electron' else None,package=package)


def electron_packager(source):
    from electron_project import inspect_project
    desktop=inspect_project(source)
    config=desktop['config_data'] if desktop else {}
    if not config:
        path=Path(source)/'package.json'
        if path.is_file() and path.stat().st_size<=128*1024:
            config=json.loads(path.read_text(encoding='utf-8-sig')).get('build',{})
    win=config.get('win',{}) if isinstance(config,dict) else {}
    targets=win.get('target',[]) if isinstance(win,dict) else []
    if isinstance(targets,str):targets=[targets]
    if not isinstance(targets,list):return 'Proje kurulum tarifi'
    values=[item.get('target') if isinstance(item,dict) else item for item in targets if isinstance(item,(str,dict))]
    names={value for value in values if isinstance(value,str)}
    labels={'nsis':'NSIS','nsis-web':'NSIS Web','msi':'MSI','squirrel':'Squirrel.Windows'}
    known={labels[name] for name in names if isinstance(name,str) and name in labels}
    return next(iter(known)) if len(known)==1 else 'Proje kurulum tarifi'
