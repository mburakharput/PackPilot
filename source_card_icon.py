"""Strict source-neutral fallback for uniquely named product artwork.

Explicit configuration paths always win in source_profile_pipeline. This
fallback reads no files; it never guesses between multiple matching assets.
"""
from pathlib import PurePosixPath

_ASSET_DIRS = {'assets', 'resources', 'branding', 'src/assets', 'src/resources'}
_IGNORED = {'docs', 'documentation', 'tests', 'test', 'examples', 'node_modules', 'vendor', '.git', 'dist'}
_FORMATS = {'.ico', '.png', '.svg', '.webp'}


def unique_product_artwork(paths):
    candidates = set()
    for name in paths:
        if not isinstance(name, str) or '\\' in name or ':' in name:
            continue
        p = PurePosixPath(name)
        if p.is_absolute() or '..' in p.parts or p.suffix.lower() not in _FORMATS:
            continue
        if any(part.casefold() in _IGNORED for part in p.parts):
            continue
        if p.parent.as_posix().casefold() not in _ASSET_DIRS:
            continue
        stem = p.stem.casefold().replace('_', '-')
        if stem in {'app', 'icon', 'logo', 'app-icon', 'product-logo', 'application-icon'}:
            candidates.add(name)
    return next(iter(candidates)) if len(candidates) == 1 else None


def product_named_artwork(paths, product_name):
    """Unambiguous authored artwork named after the product, not a web favicon.

    Source-neutral path-only fallback. A generated Windows ICO may not be
    committed, although the SVG it is generated from is tracked.
    """
    if not isinstance(product_name, str) or not product_name.strip():
        return None
    wanted = ''.join(c for c in product_name.casefold() if c.isalnum())
    if len(wanted) < 4:
        return None
    candidates = set()
    for name in paths:
        if not isinstance(name, str) or '\\' in name or ':' in name:
            continue
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or path.suffix.lower() not in _FORMATS:
            continue
        if any(part.casefold() in _IGNORED | {'web', 'website', 'public', 'extension', 'extensions'}
               for part in path.parts[:-1]):
            continue
        if path.parent.as_posix().casefold() not in _ASSET_DIRS | {'', '.', 'build', 'desktop/assets'}:
            continue
        stem = ''.join(c for c in path.stem.casefold() if c.isalnum())
        if stem == wanted:
            candidates.add(name)
    if not candidates:
        return None
    # Prefer original ICO, then SVG, but do not choose between two equal-rank
    # assets in different product roots.
    ranking = {'.ico': 0, '.svg': 1, '.png': 2, '.webp': 3}
    best_rank = min(ranking.get(PurePosixPath(n).suffix.lower(), 9) for n in candidates)
    best = [n for n in candidates if ranking.get(PurePosixPath(n).suffix.lower(), 9) == best_rank]
    return best[0] if len(best) == 1 else None
