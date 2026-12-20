"""Read-only Rust source-boundary checks; never expand a user-selected root."""
import os
import re
from pathlib import Path, PurePosixPath, PureWindowsPath

from packpilot_core.modules.path_safety import reject_reparse_path, validate_upload_relative_path

TAURI_NAMES = ('tauri.conf.json', 'tauri.conf.json5', 'Tauri.toml')
# Tokenize common Rust literals/comments instead of matching macro names inside
# ordinary strings. Dynamic macro arguments (concat!, env!, etc.) are not guessed.
MACRO_HEADS = {tuple((name, "!", bracket)) for name in ("include_str", "include_bytes", "include") for bracket in ("(", "[", "{")}
CHAR_LITERAL = r"(?:b)?'(?:\\(?:u\{[0-9a-fA-F_]+\}|x[0-9a-fA-F]{2}|[^\n])|[^'\\\n\r])'"
COMMENT_TOKEN = re.compile(r"/\*|\*/")
TOKEN = re.compile(CHAR_LITERAL + r'|//[^\n]*|/\*|(?:br|cr|r)(?P<hash>\#{0,255})"(?P<raw>.*?)"(?P=hash)|(?:b|c)?"(?:\\.|[^"\\])*"|\b(?:include_str|include_bytes|include)\b|[^\s]', re.S)


def _decode_string(token):
    """Decode Rust's normal string literal escapes, including Windows paths."""
    text = token[1:-1]
    out = []
    i = 0
    escapes = {'n': '\n', 'r': '\r', 't': '\t', '0': '\0', '\\': '\\', '"': '"', "'": "'"}
    while i < len(text):
        char = text[i]
        i += 1
        if char != '\\':
            out.append(char)
            continue
        if i == len(text):
            return None
        char = text[i]
        i += 1
        if char in escapes:
            out.append(escapes[char])
        elif char == 'x' and re.fullmatch(r'[0-9a-fA-F]{2}', text[i:i+2]):
            value = int(text[i:i+2], 16)
            if value > 127:
                return None
            out.append(chr(value))
            i += 2
        elif char == 'u':
            match = re.match(r'\{([0-9a-fA-F_]+)\}', text[i:])
            if not match:
                return None
            try:
                value = int(match.group(1).replace('_', ''), 16)
                if 0xD800 <= value <= 0xDFFF:
                    return None
                out.append(chr(value))
            except ValueError:
                return None
            i += match.end()
        elif char in '\r\n':
            while i < len(text) and text[i].isspace():
                i += 1
        else:
            return None
    return ''.join(out)


def literal_includes(text):
    pos, history = 0, []
    while (match := TOKEN.search(text, pos)) is not None:
        pos = match.end()
        token = match.group()
        if token.startswith('//'):
            continue
        if token == '/*':
            depth = 1
            while depth and (comment := COMMENT_TOKEN.search(text, pos)):
                depth += 1 if comment.group() == '/*' else -1
                pos = comment.end()
            if depth:
                return
            continue
        if tuple(history) in MACRO_HEADS:
            value = match.group('raw') if token.startswith('r') else _decode_string(token) if token.startswith('"') and token.endswith('"') else None
            if value is not None:
                # A plain single literal is the only expression we classify.
                tail = text[pos:]
                if re.match(r'\s*,?\s*[)\]}]', tail):
                    yield value, text.count('\n', 0, match.start()) + 1
        history = (history + [token])[-3:]


def choose_manifest(paths, settings):
    """Same bounded manifest selection for local and ZIP inventories."""
    names = set(paths)
    explicit = settings.get('manifest')
    if explicit is not None:
        if not isinstance(explicit, str) or '\\' in explicit or PurePosixPath(explicit).name != 'Cargo.toml':
            raise ValueError('rust.manifest kaynak köküne göre Cargo.toml yolu olmalı.')
        validate_upload_relative_path(explicit)
        if explicit not in names:
            raise ValueError('rust.manifest kaynakta bulunamadı: ' + explicit)
        # Do not change existing root Cargo workspace semantics.
        if 'Cargo.toml' in names and explicit != 'Cargo.toml':
            raise ValueError('Kök Cargo workspace için mevcut hedef seçimini kullanın.')
        return explicit
    if 'Cargo.toml' in names:
        return 'Cargo.toml'
    if 'src-tauri/Cargo.toml' in names:
        return 'src-tauri/Cargo.toml'
    candidates = sorted(n for n in names if n.endswith('/Cargo.toml') and any(
        str(PurePosixPath(n).with_name(cfg)) in names for cfg in TAURI_NAMES))
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        raise ValueError('Birden fazla iç içe Tauri projesi var; rust.manifest ile açık hedef seçin.')
    return None


def manifest_for_root(root, settings):
    from technology_detection import _project_files
    root = Path(root).absolute()
    # Ordinary root projects need no recursive inventory.
    if settings.get('manifest') is None:
        for relative in ('Cargo.toml', 'src-tauri/Cargo.toml'):
            candidate = root / relative
            if candidate.is_file():
                reject_reparse_path(candidate)
                return candidate
    paths = []
    for p in _project_files(root):
        if p.name == 'Cargo.toml' or p.name in TAURI_NAMES:
            paths.append(p.relative_to(root).as_posix())
            if len(paths) > 512:
                raise ValueError('Rust manifest keşif sınırı aşıldı.')
    selected = choose_manifest(paths, settings)
    if selected:
        from local_source_prepare import _is_excluded
        validate_upload_relative_path(selected)
        if any(_is_excluded(part) for part in PurePosixPath(selected).parts):
            raise ValueError('Rust manifesti kaynak kopyasına alınmayan dizinde.')
        return reject_reparse_path(root / selected)
    return None


def inspect_includes(root, sources):
    """Return source-contained literal inputs and conservative diagnostics.

    Outside-root paths are never opened or even probed. Dynamic expressions,
    generated outputs and cfg evaluation are left to the real Rust compiler.
    """
    from local_source_prepare import _is_excluded
    root = Path(root).absolute()
    inputs, issues = set(), []
    for path in sorted(set(sources)):
        path = Path(path).absolute()
        if not path.is_relative_to(root):
            raise ValueError('Rust kaynak dosyası seçilen kökün dışında.')
        reject_reparse_path(path)
        if path.stat().st_size > 2 * 1024 * 1024:
            continue
        try:
            content = path.read_text(encoding='utf-8-sig')
        except UnicodeError:
            continue
        for raw, line in literal_includes(content):
            location = f'{path.relative_to(root).as_posix()}:{line}'
            win = PureWindowsPath(raw)
            parts = PurePosixPath(raw.replace('\\', '/'))
            if win.drive or win.root or parts.is_absolute() or '\x00' in raw:
                issues.append((location, raw, 'outside'))
                continue
            # Process parent segments lexically; do not resolve any outside path.
            stack = list(path.parent.relative_to(root).parts)
            for part in parts.parts:
                if part == '..':
                    if not stack:
                        break
                    stack.pop()
                else:
                    stack.append(part)
            else:
                relative = '/'.join(stack)
                try:
                    validate_upload_relative_path(relative)
                    if any(_is_excluded(p) for p in stack):
                        raise ValueError('excluded')
                    target = reject_reparse_path(root / relative, allow_missing=True)
                except ValueError:
                    issues.append((location, raw, 'unsafe'))
                    continue
                if target.is_file():
                    inputs.add(target)
                else:
                    issues.append((location, raw, 'missing'))
                continue
            issues.append((location, raw, 'outside'))
    return inputs, issues


def check_includes(root, sources):
    inputs, issues = inspect_includes(root, sources)
    # Missing in-root literals may be disabled by cfg or generated later. Cargo
    # remains authoritative. Outside/unsafe literals cannot be copied safely.
    blocked = [row for row in issues if row[2] != 'missing']
    if blocked:
        details = '; '.join(f'{loc} -> {raw}' for loc, raw, _ in blocked[:12])
        raise ValueError('Rust include! kaynak sınırı aşılıyor veya yol güvenli değil. '
                         'Yalnız Cargo alt klasörünü değil, ortak dosyaları içeren tam proje kökünü seçin. '
                         'Kök dışından otomatik dosya alınmaz. ' + details)
    return inputs
