"""Bounded static source hints. Never execute source or claim installed EXE trust."""
from pathlib import Path
import re


def scan(source):
    source = Path(source).resolve()
    results = []
    for path in source.rglob('*.py'):
        if path.is_symlink() or not path.resolve().is_relative_to(source) or path.stat().st_size > 2_000_000:
            continue
        for number, line in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
            if re.search(r'Ed25519|load_pem_public_key|TRUSTED_PUBLIC|PUBLIC_KEY', line):
                results.append({'file': str(path.relative_to(source)), 'line': number})
    return {'hints': results, 'installed_trust_proven': False, 'release_authorized': False}
