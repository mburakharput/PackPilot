"""Git diff inspection and automatic Python/Qt contract test generation.

Extracted from generic_exe.py into packpilot_core/adapters for modular ownership.
"""
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import shutil
from packpilot_core.services.source_archive_service import checked_file

def local_git_changes(source):
    """Read tracked and untracked paths scoped to the selected local folder."""
    git = shutil.which('git')
    if git is None:
        return None
    commands = (
        ['diff', '--no-ext-diff', '--no-textconv', '--name-only', '--relative', '-z', 'HEAD', '--', '.'],
        ['ls-files', '--others', '--exclude-standard', '-z', '--', '.'],
    )
    paths = set()
    try:
        for command in commands:
            result = subprocess.run([git, '--no-optional-locks', *command], cwd=source,
                                    capture_output=True, check=True, timeout=10)
            paths.update(name for name in result.stdout.decode('utf-8', errors='replace').split('\0')
                         if name)
    except (OSError, subprocess.SubprocessError):
        return None
    return paths


def infer_qt_window_cases(source, entry):
    import ast

    # Importing an entry as a module must use the same project root.
    if entry.parent != source or not entry.stem.isidentifier():
        return []
    syntax = ast.parse(entry.read_bytes(), filename=str(entry))
    widget_types = {'QWidget', 'QMainWindow', 'QDialog'}
    annotations = {alias.asname or alias.name for node in syntax.body
                   if isinstance(node, ast.ImportFrom) and node.module == 'PySide6.QtWidgets'
                   for alias in node.names if alias.name in widget_types}
    return [{'name': node.name, 'module': entry.stem, 'function': node.name,
             'args': [], 'qt': True, 'expected': {}}
            for node in syntax.body if isinstance(node, ast.FunctionDef)
            and node.name.startswith(('create_', 'build_', 'make_'))
            and isinstance(node.returns, ast.Name) and node.returns.id in annotations
            and not node.decorator_list
            and not (node.args.posonlyargs or node.args.args or node.args.kwonlyargs)]


def generate_python_contract_test(source, entry, work, changed):
    filename = 'pilotage-behavior.json'
    explicit = (source / filename).exists()
    if explicit:
        config = json.loads(checked_file(source, filename).read_text(encoding='utf-8-sig'))
    else:
        cases = infer_qt_window_cases(source, entry)
        if not cases:
            return None
        filename = entry.relative_to(source).as_posix()
        config = {'cases': cases[:32]}
    if not isinstance(config, dict) or config.keys() != {'cases'}:
        raise ValueError('Yalnızca cases alanı bekleniyor.')
    cases = config['cases']
    if not isinstance(cases, list) or not 1 <= len(cases) <= 32:
        raise ValueError('1–32 davranış senaryosu gerekli.')
    names = set()
    for case in cases:
        fields = {'name', 'module', 'function', 'args', 'expected'}
        if not isinstance(case, dict) or case.keys() - {'qt', 'click', 'actions'} != fields:
            raise ValueError('Her senaryo name, module, function, args ve expected alanlarını içermeli.')
        if type(case.get('qt', False)) is not bool:
            raise ValueError('qt alanı true veya false olmalı.')
        if 'click' in case and (not case.get('qt') or not isinstance(case['click'], str)
                                or not case['click'].strip()):
            raise ValueError('click alanı Qt senaryosundaki düğmenin objectName değeri olmalı.')
        if 'actions' in case:
            actions = case['actions']
            if (not case.get('qt') or 'click' in case or not isinstance(actions, list)
                    or not 1 <= len(actions) <= 16):
                raise ValueError('Qt senaryosunda click veya 1–16 actions adımı kullanılabilir.')
            for action in actions:
                if (not isinstance(action, dict) or action.keys() not in ({'click'}, {'input', 'text'})
                        or any(not isinstance(value, str) or len(value) > 1024 or '\x00' in value
                               for value in action.values())
                        or not (action.get('click') or action.get('input'))):
                    raise ValueError('Qt adımı click veya input ve text alanlarını içermeli.')
        if case.get('qt'):
            expected = case['expected']
            if (not isinstance(expected, dict) or expected.keys() - {'title', 'labels'}
                    or (explicit and not isinstance(expected.get('title'), str))
                    or not isinstance(expected.get('labels', {}), dict)
                    or any(not name or not isinstance(text, str)
                           for name, text in expected.get('labels', {}).items())):
                raise ValueError('Qt senaryosunda expected.title ve isteğe bağlı expected.labels gerekli.')
        name, module, function = case['name'], case['module'], case['function']
        if (not isinstance(name, str) or not name.strip() or name in names
                or not isinstance(module, str) or not module.isidentifier()
                or not isinstance(function, str) or not function.isidentifier()
                or not isinstance(case['args'], list)):
            raise ValueError('Senaryo adı, modül, işlev veya argümanlar geçersiz.')
        checked_file(source, module + '.py')
        names.add(name)
    cases.sort(key=lambda case: case['module'] + '.py' not in changed)
    generated = work / 'pilotage_generated_behavior.py'
    generated.write_text(
        'import importlib\nimport json\nimport os\nimport sys\nimport unittest\n'
        'from pathlib import Path\n'
        f'ROOT = Path({str(source)!r})\n'
        'sys.path.insert(0, str(ROOT))\n'
        f'CASES = json.loads({json.dumps(cases, ensure_ascii=True, allow_nan=False)!r})\n'
        'class BehaviorChecks(unittest.TestCase):\n'
        '    def test_cases(self):\n'
        '        for case in CASES:\n'
        '            with self.subTest(case=case["name"]):\n'
        '                module = importlib.import_module(case["module"])\n'
        '                self.assertEqual(Path(module.__file__).resolve(), ROOT / (case["module"] + ".py"))\n'
        '                factory = getattr(module, case["function"])\n'
        '                if case.get("qt"):\n'
        '                    self.check_qt_window(factory, case)\n'
        '                else:\n'
        '                    result = factory(*case["args"])\n'
        '                    self.assertEqual(json.dumps(result, sort_keys=True, allow_nan=False),\n'
        '                                     json.dumps(case["expected"], sort_keys=True, allow_nan=False))\n'
        '    def check_qt_window(self, factory, case):\n'
        '        os.environ["QT_QPA_PLATFORM"] = "offscreen"\n'
        '        from PySide6.QtTest import QTest\n'
        '        from PySide6.QtCore import Qt\n'
        '        from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton, QWidget\n'
        '        app = QApplication.instance() or QApplication([])\n'
        '        window = factory(*case["args"])\n'
        '        self.assertIsInstance(window, QWidget)\n'
        '        try:\n'
        '            window.show()\n'
        '            app.processEvents()\n'
        '            self.assertTrue(window.isVisible())\n'
        '            actions = case.get("actions", [])\n'
        '            if "click" in case:\n'
        '                actions = [{"click": case["click"]}]\n'
        '            for action in actions:\n'
        '                if "click" in action:\n'
        '                    name = action["click"]\n'
        '                    button = window.findChild(QPushButton, name)\n'
        '                    self.assertIsNotNone(button, name)\n'
        '                    self.assertTrue(button.isVisible() and button.isEnabled(), name)\n'
        '                    QTest.mouseClick(button, Qt.MouseButton.LeftButton)\n'
        '                else:\n'
        '                    name = action["input"]\n'
        '                    field = window.findChild(QLineEdit, name)\n'
        '                    self.assertIsNotNone(field, name)\n'
        '                    self.assertTrue(field.isVisible() and field.isEnabled() and not field.isReadOnly(), name)\n'
        '                    field.setFocus()\n'
        '                    field.selectAll()\n'
        '                    field.insert(action["text"])\n'
        '                    self.assertEqual(field.text(), action["text"], name)\n'
        '                app.processEvents()\n'
        '            if "title" in case["expected"]:\n'
        '                self.assertEqual(window.windowTitle(), case["expected"]["title"])\n'
        '            for name, text in case["expected"].get("labels", {}).items():\n'
        '                label = window.findChild(QLabel, name)\n'
        '                self.assertIsNotNone(label, name)\n'
        '                self.assertTrue(label.isVisible(), name)\n'
        '                self.assertEqual(label.text(), text)\n'
        '        finally:\n'
        '            window.close()\n'
        'if __name__ == "__main__":\n'
        '    unittest.main()\n',
        encoding='utf-8',
    )
    return filename, generated
