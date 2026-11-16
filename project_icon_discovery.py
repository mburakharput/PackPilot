"""Read bounded declarative icon paths across supported project technologies."""
import json
import re
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath

FORMATS = {'.ico', '.png', '.svg'}


def discover(names, read, desktop=None):
    names = set(names)
    def valid(value, parent=''):
        if not isinstance(value,str) or not value or '\\' in value or ':' in value or '$' in value:
            return None
        path=PurePosixPath(parent)/value
        if path.is_absolute() or path.suffix.lower() not in FORMATS:
            return None
        parts=[]
        for part in path.parts:
            if part == '..':
                if not parts:return None
                parts.pop()
            elif part != '.':parts.append(part)
        normalized=PurePosixPath(*parts).as_posix()
        return normalized if normalized in names else None
    # An explicit delivery declaration wins over technology defaults.
    if 'packpilot-package.json' in names or 'pilotage-package.json' in names:
        data=json.loads(read('packpilot-package.json' if 'packpilot-package.json' in names else 'pilotage-package.json').decode('utf-8-sig'))
        candidate=valid(data.get('icon')) if isinstance(data,dict) else None
        if candidate:return candidate
    configs=[]
    if desktop:
        configs.append(desktop.get('config_data',{}))
    if 'package.json' in names:
        package=json.loads(read('package.json').decode('utf-8-sig'))
        if isinstance(package,dict) and isinstance(package.get('build'),dict):configs.append(package['build'])
    for config in configs:
        win=config.get('win',{})
        value=win.get('icon') if isinstance(win,dict) else None
        candidate=valid(value)
        if candidate:return candidate
        dirs=config.get('directories',{})
        folder=dirs.get('buildResources','build') if isinstance(dirs,dict) else 'build'
        candidate=valid(value,folder) if isinstance(folder,str) else None
        if candidate:return candidate
    declared=set()
    for name in sorted(names):
        if name.endswith(('.csproj','.fsproj')):
            try:
                tree=ET.fromstring(read(name).decode('utf-8-sig'))
            except ET.ParseError:continue
            for node in tree.iter():
                if node.tag.rsplit('}',1)[-1]=='ApplicationIcon' and node.text:
                    value=node.text.strip().replace('\\','/')
                    candidate=valid(value,PurePosixPath(name).parent.as_posix())
                    if candidate:declared.add(candidate)
        elif name.lower().endswith('.rc'):
            text=read(name).decode('utf-8-sig')
            for value in re.findall(r'(?im)^\s*\w+\s+ICON\s+(?:DISCARDABLE\s+)?"([^"\r\n]+)"',text):
                candidate=valid(value.replace('\\','/'),PurePosixPath(name).parent.as_posix())
                if candidate:declared.add(candidate)
    if len(declared)==1:return next(iter(declared))
    if len(declared)>1:
        raise ValueError('Birden fazla tanımlı uygulama simgesi var; Simge seç alanından seçim gerekli.')
    for folder in ('','assets/','build/','desktop/','resources/','src/main/resources/'):
        for stem in ('app','icon','logo'):
            for suffix in ('.ico','.png','.svg'):
                value=folder+stem+suffix
                if value in names:return value
    if 'assets/packpilot.ico' in names:return 'assets/packpilot.ico'
    return None


def local_icon(source):
    from pathlib import Path
    from local_source_prepare import _path_has_link_component
    from electron_project import inspect_project
    root=Path(source)
    names=set()
    excluded={'.git','node_modules','.next','bin','obj','dist','build-output','__pycache__'}
    import os
    for current,dirs,files in os.walk(root,followlinks=False):
        dirs[:]=[name for name in dirs if name not in excluded and not _path_has_link_component(Path(current)/name)]
        for name in files:
            path=Path(current)/name
            if not _path_has_link_component(path):names.add(path.relative_to(root).as_posix())
        if len(names)>20000:raise ValueError('Simge kaynak taraması 20.000 dosyayı aşıyor.')
    def read(name):
        path=root/name
        if path.stat().st_size>512*1024:raise ValueError('Simge tarifi dosyası çok büyük.')
        return path.read_bytes()
    result=discover(names,read,inspect_project(root))
    return root/result if result else None
