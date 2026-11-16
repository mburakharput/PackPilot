"""Read declarative Electron layouts; never execute JS configs or build scripts."""
import json
from pathlib import Path, PurePosixPath
import re


def relative(value):
    if not isinstance(value,str) or not value or '\\' in value or ':' in value:
        raise ValueError('Electron kaynak yolu güvenli göreli yol olmalı.')
    path = PurePosixPath(value)
    if path.is_absolute() or '..' in path.parts:
        raise ValueError('Electron kaynak yolu proje dışına çıkamaz.')
    return path.as_posix()


def next_display_name(names, read, product_name):
    """Use a literal Next.js page title when it names the same product."""
    import unicodedata

    def normalized(value):
        value = unicodedata.normalize('NFKD', value.casefold().replace('ı', 'i'))
        return ''.join(c for c in value if c.isalnum())

    for path in ('app/layout.tsx', 'src/app/layout.tsx', 'app/layout.js', 'src/app/layout.js'):
        if path not in names:
            continue
        try:
            text = read(path).decode('utf-8-sig')
        except (OSError, ValueError, KeyError):
            continue
        found = re.search(
            r"""(?m)^export[ \t]+const[ \t]+metadata(?:[ \t]*:[ \t]*Metadata)?[ \t]*=[ \t]*\{\s*title[ \t]*:[ \t]*(["'])([^"'\r\n]{1,128})\1""",
            text)
        if found and normalized(found[2]) == normalized(product_name):
            return found[2].strip()
    return ''


def inspect_reader(names, read):
    configs = sorted(n for n in names if n.rsplit('/',1)[-1] in (
        'electron-builder.yml','electron-builder.yaml','electron-builder.json')
        and len(PurePosixPath(n).parts) <= 3)
    results = []
    for name in configs:
        if name.endswith('.json'):
            data = json.loads(read(name).decode('utf-8-sig'))
        else:
            import yaml
            data = yaml.safe_load(read(name).decode('utf-8-sig'))
        if not isinstance(data,dict): continue
        directories = data.get('directories', {})
        if not isinstance(directories,dict): continue
        app_dir = relative(directories.get('app','.'))
        package_name = ('' if app_dir == '.' else app_dir + '/') + 'package.json'
        if package_name not in names: continue
        package = json.loads(read(package_name).decode('utf-8-sig'))
        if not isinstance(package,dict) or not isinstance(package.get('main'),str): continue
        main = relative(package['main'])
        entry = ('' if app_dir == '.' else app_dir + '/') + main
        if entry not in names: continue
        root_package = json.loads(read('package.json').decode('utf-8-sig')) if 'package.json' in names else {}
        deps = {key for group in ('dependencies','devDependencies') for key in (root_package.get(group,{}) if isinstance(root_package.get(group,{}),dict) else {})}
        author = package.get('author', root_package.get('author',''))
        if isinstance(author,dict): author = author.get('name','')
        url = package.get('homepage') or root_package.get('homepage','')
        repository = package.get('repository') or root_package.get('repository')
        if not url and repository:
            url = repository.get('url','') if isinstance(repository,dict) else repository
            if isinstance(url,str): url = url.removeprefix('git+').removesuffix('.git')
        if not url and 'README.md' in names:
            urls = set(re.findall(r'https://github.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', read('README.md').decode('utf-8-sig')))
            if len(urls) == 1: url = next(iter(urls))
        github_owner = re.fullmatch(r'https://github\.com/([A-Za-z0-9][A-Za-z0-9-]*)/[A-Za-z0-9_.-]+/?', url) if isinstance(url,str) else None
        if github_owner:
            author = github_owner[1]
        product_name = data.get('productName') or package.get('productName') or package.get('name')
        display_name = (next_display_name(names, read, product_name)
                        if 'next' in deps and isinstance(product_name, str) else '')
        results.append({'config':name, 'app_dir':app_dir, 'entry':entry, 'config_data':data,
                        'name': product_name, 'display_name': display_name,
                        'version':package.get('version'), 'publisher':author if isinstance(author,str) else '',
                        'app_id':data.get('appId',''), 'url':url,
                        'nextjs': 'next' in deps, 'electron_locked': 'electron' in deps,
                        'builder_locked': 'electron-builder' in deps})
    if len(results) > 1:
        raise ValueError('Birden fazla Electron masaüstü tarifi var; açık seçim gerekli.')
    return results[0] if results else None


def inspect_project(source):
    root = Path(source)
    from local_source_prepare import _path_has_link_component
    names = []
    for path in [root/'package.json', *root.glob('electron-builder.*'), *root.glob('*/electron-builder.*'), *root.glob('*/*/electron-builder.*')]:
        if path.is_file() and not _path_has_link_component(path): names.append(path.relative_to(root).as_posix())
    # Only read paths requested by a validated declarative configuration.
    class Names:
        def __iter__(self): return iter(names)
        def __contains__(self, name):
            path = root / relative(name)
            return path.is_file() and not _path_has_link_component(path)
    def read(name):
        path = root / relative(name)
        if _path_has_link_component(path) or path.stat().st_size > 128*1024:
            raise ValueError('Electron metaverisi güvenli sınırı aşıyor.')
        return path.read_bytes()
    return inspect_reader(Names(), read)
