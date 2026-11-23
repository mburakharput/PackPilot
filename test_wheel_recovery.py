"""Read-only local wheel lookup and isolated, explicitly experimental wheel repair.

Never execute setup scripts. A repaired wheel belongs solely to a disposable test
venv. It is not a release artifact and MUST NOT be used for publishing.
"""
import base64
import csv
import hashlib
import io
from pathlib import Path
import re
import zipfile

from packaging.utils import parse_wheel_filename, canonicalize_name
from packaging.version import Version

_MAX_WHEEL = 100 * 1024 * 1024
_SCAN_DIRS = ('', 'dist', 'wheelhouse', 'wheels', 'vendor', 'vendor/wheels', 'packages', 'third_party')


def wheel_candidates(source, name, version):
    """Locate only matching wheel files beneath explicit bounded source paths."""
    root = Path(source).resolve()
    found = []
    for dirname in _SCAN_DIRS:
        parent = root / dirname
        if not parent.is_dir() or parent.is_symlink() or parent.is_junction():
            continue
        for file in sorted(parent.glob('*.whl'))[:150]:
            if file.is_symlink() or file.is_junction() or not file.is_file() or file.stat().st_size > _MAX_WHEEL:
                continue
            try:
                parsed_name, parsed_version, _build, _tags = parse_wheel_filename(file.name)
            except ValueError:
                continue
            if parsed_name == canonicalize_name(name) and parsed_version == Version(version):
                found.append(file)
    return found


def safe_wheel_metadata(source, expected_name=None, expected_version=None):
    path = Path(source)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > _MAX_WHEEL:
        raise ValueError('Wheel dosyası güvenli değil')
    parsed_name, parsed_version, _, _ = parse_wheel_filename(path.name)
    if expected_name and parsed_name != canonicalize_name(expected_name):
        raise ValueError('Wheel paket kimliği uyuşmuyor')
    if expected_version and parsed_version != Version(expected_version):
        raise ValueError('Wheel sürümü uyuşmuyor')
    with zipfile.ZipFile(path) as archive:
        members = archive.namelist()
        if any(p.startswith('/') or '..' in Path(p).parts or '\\' in p for p in members):
            raise ValueError('Wheel içinde güvensiz yol')
        meta = [p for p in members if re.fullmatch(r'[^/]+\.dist-info/METADATA', p)]
        if len(meta) != 1:
            raise ValueError('Wheel metadata bulunamadı veya belirsiz')
        content = archive.read(meta[0]).decode('utf-8')
        name = re.search(r'(?m)^Name:\s*(\S+)\s*$', content)
        version = re.search(r'(?m)^Version:\s*(\S+)\s*$', content)
        if not name or not version or canonicalize_name(name.group(1)) != parsed_name or Version(version.group(1)) != parsed_version:
            raise ValueError('Wheel dosya adı ile metadata uyuşmuyor')
        return {'name': name.group(1), 'version': version.group(1), 'requires': re.findall(r'(?m)^Requires-Dist:\s*(.+)$', content)}


def rewrite_wheel_requirement(wheel, output_folder, package, old, new):
    """Patch one exact Requires-Dist pin and regenerate RECORD in a test-only copy.

    Never touches the supplied wheel. Dynamic markers and complex expressions
    are deliberately rejected instead of inferring their semantics.
    """
    from packaging.requirements import Requirement
    from packaging.specifiers import SpecifierSet
    source = Path(wheel)
    safe_wheel_metadata(source)
    output = Path(output_folder)
    output.mkdir(parents=True, exist_ok=True)
    target = output / source.name
    if source.resolve() == target.resolve():
        raise ValueError('Orijinal wheel değiştirilemez')
    with zipfile.ZipFile(source) as src:
        names = src.namelist()
        metadata = next(p for p in names if re.fullmatch(r'[^/]+\.dist-info/METADATA', p))
        record = next((p for p in names if re.fullmatch(r'[^/]+\.dist-info/RECORD', p)), None)
        if not record:
            raise ValueError('Wheel RECORD eksik')
        original = src.read(metadata).decode('utf-8')
        changed = 0
        rewritten = []
        for line in original.splitlines(keepends=True):
            if line.startswith('Requires-Dist: '):
                requirement = Requirement(line[len('Requires-Dist: '):].strip())
                if canonicalize_name(requirement.name) == canonicalize_name(package):
                    if requirement.marker or requirement.extras or str(requirement.specifier) != '==' + old or changed:
                        raise ValueError('Dolaylı bağımlılık koşulu kesin ve tekil değil')
                    line = f'Requires-Dist: {requirement.name}=={new}\n'
                    changed += 1
            rewritten.append(line)
        if changed != 1:
            raise ValueError('Dolaylı bağımlılık wheel metadata içinde bulunamadı')
        data = {name: (''.join(rewritten).encode('utf-8') if name == metadata else src.read(name))
                for name in names if name != record}
    # RECORD hashes follow wheel standard; every changed archive entry is audited.
    rows = []
    for name, raw in data.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b'=').decode('ascii')
        rows.append((name, 'sha256=' + digest, str(len(raw))))
    rows.append((record, '', ''))
    output_buffer = io.StringIO()
    writer = csv.writer(output_buffer, lineterminator='\n')
    writer.writerows(rows)
    data[record] = output_buffer.getvalue().encode('utf-8')
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as dst:
        for name in names:
            dst.writestr(name, data[name])
    safe_wheel_metadata(target)
    return target
