"""Optional project-test deadline. No implicit 15-minute full-suite cutoff."""
import os

MAX_TEST_TIMEOUT_SECONDS = 86400


def test_timeout_seconds(environment=None):
    """No default cutoff; allow an explicit operator-selected deadline only."""
    environment = os.environ if environment is None else environment
    raw = str(environment.get('PILOTAGE_PROJECT_TEST_TIMEOUT', '')).strip()
    if not raw:
        return None
    if not raw.isdecimal():
        raise ValueError('Proje testi süre sınırı pozitif tam saniye olmalı.')
    value = int(raw)
    if not 1 <= value <= MAX_TEST_TIMEOUT_SECONDS:
        raise ValueError('Proje testi süre sınırı 1–86400 saniye arasında olmalı.')
    return value
