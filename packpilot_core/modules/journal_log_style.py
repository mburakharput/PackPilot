"""Readable, deterministic statuses for the detailed operation log."""
import re


def line_style(line):
    """Return (foreground, bold). Color only explicit evidence, never guesses."""
    text = str(line).strip()
    lowered = text.casefold()
    if (re.search(r'\b(başarısız|hata|failed|error|traceback|durduruldu)\b', lowered)
            or text.startswith(('PAKET_HATASI=', 'PROJECT_TESTS_FAILED='))):
        return '#e65e6d', True
    if (re.search(r'\b(tamamlandı|başarılı|doğrulandı|passed|success|completed)\b', lowered)
            or text.startswith(('PROJECT_TESTS_PASSED=', 'FINAL_OUTPUT_VERIFIED='))):
        return '#2eb875', True
    if re.match(r'^\[\d+(?:/\d+)?\]\s+', text) or re.search(r'\b(çalışıyor|devam ediyor|running)\b', lowered):
        return '#e3b447', True
    return None, False
