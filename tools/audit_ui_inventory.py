"""Produce a repeatable source-level UI map; references are not runtime proof."""
import ast
from pathlib import Path

root = Path(__file__).resolve().parents[1]
lines = ['# UI bağlantı envanteri', '',
         'Statik kaynak envanteri. Test referansı çalışırlık kanıtı değildir; canlı Qt testi yalnız bağlantı ve gezinmeyi sınar.', '']
tests = {p.name: p.read_text(encoding='utf-8') for p in (root / 'tests').glob('test_*.py')}
ui_files = sorted(p.name for p in root.glob('*.py') if 'PySide6' in p.read_text(encoding='utf-8'))
for filename in ui_files:
    tree = ast.parse((root / filename).read_text(encoding='utf-8'))
    methods = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    lines += [f'## {filename}', '', '| Satır | UI / sinyal veya menü öğesi | Bağlantı | Backend dosyaları | Test referansları |', '|---|---|---|---|---|']
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and ast.unparse(node.value.func) in {'QPushButton', 'QToolButton'}:
            label = ast.unparse(node.value.args[0]) if node.value.args else '(ikon / dinamik metin)'
            lines.append(f'| {node.lineno} | {label.replace(chr(10), " ").replace("|", "/")} | {ast.unparse(node.targets[0])} | Buton oluşturma | Bağlantı aşağıda |')
    for node in ast.walk(tree):
        value = None
        handler = ''
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'connect':
            value = ast.unparse(node.func.value)
            handler = ast.unparse(node.args[0]) if node.args else ''
        elif isinstance(node, ast.Tuple) and len(node.elts) == 2 and isinstance(node.elts[0], ast.Constant) and isinstance(node.elts[0].value, str):
            value = node.elts[0].value
            handler = ast.unparse(node.elts[1])
        if value is None:
            continue
        name = handler.removeprefix('self.')
        method = methods.get(name)
        backend = sorted({n.value for n in ast.walk(method or node) if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.endswith('.py')})
        refs = [n for n, text in tests.items() if name and name in text][:5]
        clean = lambda s: str(s).replace('|', '/').replace('\n', ' ')
        lines.append(f'| {node.lineno} | {clean(value)} | {clean(handler)} | {", ".join(backend) or "Doğrudan Python / aşağıdaki yöntem"} | {", ".join(refs) or "Ayrı davranış testi eşlenmedi"} |')
    lines += ['', '### Diyaloglar ve işlem yöntemleri', '', '| Yöntem | Satır | Diyalog / gerçek işlem çağrıları |', '|---|---|---|']
    for name, node in methods.items():
        calls = sorted({ast.unparse(n.func) for n in ast.walk(node) if isinstance(n, ast.Call)
                        and any(x in ast.unparse(n.func) for x in ('QFileDialog', 'QMessageBox', 'QInputDialog', '_launch', 'save', 'remove', 'write', 'sign', 'verify'))})
        if calls:
            lines.append(f'| {name} | {node.lineno} | {", ".join(calls)} |')
output = root / 'docs' / 'UI_AUDIT_INVENTORY.md'
output.parent.mkdir(exist_ok=True)
output.write_text('\n'.join(lines) + '\n', encoding='utf-8')
