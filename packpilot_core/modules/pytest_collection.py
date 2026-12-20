"""One real pytest collection for safely filtering isolated GUI test files.

A filename is not proof that pytest can collect tests from it.  Preserve the
whole-suite discovery semantics and never treat a missing expected case as a
successful (empty) run.
"""
import re
from pathlib import Path


_NODE = re.compile(r'^(?P<path>(?:tests|update_tests)/[^\s:]+\.py)::[^\r\n]+$')
_SUMMARY = re.compile(r'\b(\d+)\s+tests?\s+collected\b')


def discover_isolated_commands(root, recipe, env, emit, runner):
    """Return only files actually collected, in original declared order.

    The runner is the existing cancellation-aware subprocess transport. A
    nonzero collection outcome, missing/ambiguous coverage, or drift fails
    closed. Collection is executed once rather than per candidate file.
    """
    original = recipe['commands']
    if not original:
        raise ValueError('Boş pytest dosya listesi')
    source = Path(root)
    available = {str(command[-1]).replace('\\', '/'): command for command in original}
    suites = [name for name in ('tests', 'update_tests') if (source / name).is_dir()]
    cmd = [str(original[0][0]), '-m', 'pytest', '--collect-only', '-q', *suites]
    found = set()
    counts = {}
    collected = []
    output = []

    def take(line):
        line = line.strip()
        output.append(line)
        if len(output) > 100:
            output.pop(0)
        match = _NODE.fullmatch(line.replace('\\', '/'))
        if match:
            collected.append(line)
            found.add(match.group('path'))
            counts[match.group('path')] = counts.get(match.group('path'), 0) + 1

    emit('Test keşfi başlatıldı: proje testleri bir kez toplanıyor')
    result = runner(cmd, cwd=str(root), env=env, on_line=take)
    if result.returncode:
        emit('Test keşfi başarısız: pytest çıkış kodu ' + str(result.returncode))
        raise RuntimeError('pytest test keşfi başarısız (kod ' + str(result.returncode) + '): ' +
                           '; '.join(output[-5:])[:700])
    summary = next((int(match.group(1)) for line in reversed(output)
                    if (match := _SUMMARY.search(line))), None)
    if not collected or not summary:
        raise RuntimeError('pytest keşfi doğrulanamadı; test atlamak yasak')
    if summary != len(collected):
        raise RuntimeError('pytest keşfinde kapsam sayısı uyuşmuyor: ' +
                           str(len(collected)) + '/' + str(summary))
    unexpected = found - available.keys()
    if unexpected:
        raise RuntimeError('Test keşfi tarifte bulunmayan dosya içeriyor: ' +
                           ', '.join(sorted(unexpected)[:4]))
    kept = [command for command in original if str(command[-1]).replace('\\', '/') in found]
    if not kept:
        raise RuntimeError('pytest keşfinde çalıştırılabilir test dosyası yok')
    skipped = sorted(available.keys() - found)
    if skipped:
        emit('Yardımcı/test içermeyen dosyalar pytest keşfiyle ayrıldı: ' + str(len(skipped)))
    emit('TEST_COLLECTION_COVERAGE=' + __import__('json').dumps({
        'items': summary, 'test_files': len(kept), 'non_test_files': len(skipped),
        'source': 'pytest --collect-only -q'
    }, ensure_ascii=False))
    return kept, summary, counts
