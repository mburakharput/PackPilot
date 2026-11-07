"""Offline JUnit XML review; integrity is not proof of independent origin."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from xml.etree import ElementTree as ET

from github_sync import REPOSITORIES

HEX40 = re.compile(r'[0-9a-f]{40}\Z')
HEX64 = re.compile(r'[0-9a-f]{64}\Z')
MAX_REPORT_SIZE = 4 * 1024 * 1024
MAX_TESTS = 100000


class TestReportError(ValueError):
    __test__ = False



def review_junit_report(*, app: str, commit: str, run_id: int,
                        report_path: str | Path, expected_sha256: str,
                        min_tests: int = 1) -> dict:
    """Review a separately authenticated JUnit report without executing its content.

    expected_sha256 MUST come from an independently trusted channel, not from
    the report's directory, the build runner, or another file in its artifact.
    XML results cannot themselves prove which source revision actually ran.
    """
    if (app not in REPOSITORIES or not isinstance(commit, str) or
            not HEX40.fullmatch(commit) or type(run_id) is not int or run_id < 1):
        raise TestReportError('Uygulama veya derleme kimliği geçersiz')
    if (not isinstance(expected_sha256, str) or
            not HEX64.fullmatch(expected_sha256)):
        raise TestReportError('Bağımsız rapor özeti geçersiz')
    if type(min_tests) is not int or not 1 <= min_tests <= MAX_TESTS:
        raise TestReportError('Asgari test sayısı geçersiz')
    path = Path(report_path)
    if not path.is_file() or path.is_symlink() or path.suffix.lower() != '.xml':
        raise TestReportError('Test raporu geçersiz')
    with path.open('rb') as stream:
        data = stream.read(MAX_REPORT_SIZE + 1)
    if len(data) > MAX_REPORT_SIZE:
        raise TestReportError('Test raporu çok büyük')
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected_sha256:
        raise TestReportError('Test raporunun bütünlüğü doğrulanamadı')
    # ElementTree does not fetch external DTDs, but disallow all declarations.
    if re.search(rb'<!\s*(?:DOCTYPE|ENTITY)\b', data, re.IGNORECASE):
        raise TestReportError('XML bildirimleri yasak')
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise TestReportError('JUnit XML okunamadı') from exc
    if root.tag not in {'testsuite', 'testsuites'}:
        raise TestReportError('JUnit XML kökü geçersiz')
    suites = [root] if root.tag == 'testsuite' else list(root)
    if not suites or any(s.tag != 'testsuite' for s in suites):
        raise TestReportError('JUnit test grupları geçersiz')
    total = 0
    for suite in suites:
        cases = list(suite.iter('testcase'))
        if not cases:
            raise TestReportError('Boş test grubu')
        if any(any(e.tag in {'failure', 'error', 'skipped'} for e in case) for case in cases):
            raise TestReportError('Başarısız veya atlanan test var')
        if any(x.tag not in {'testcase', 'properties', 'system-out', 'system-err'}
               for x in suite):
            raise TestReportError('Beklenmeyen JUnit içeriği')
        for key, expected in [('tests', len(cases)), ('failures', 0),
                              ('errors', 0), ('skipped', 0)]:
            try:
                number = int(suite.attrib[key])
            except (KeyError, ValueError) as exc:
                raise TestReportError('JUnit sayaçları eksik') from exc
            if number != expected:
                raise TestReportError('JUnit sayaçları gerçekle uyuşmuyor')
        total += len(cases)
        if total > MAX_TESTS:
            raise TestReportError('Aşırı test sayısı')
    if total < min_tests:
        raise TestReportError('Yetersiz test sayısı')
    return {'app': app, 'repository': REPOSITORIES[app], 'commit': commit,
            'run_id': run_id, 'report_sha256': digest, 'tests_passed': total,
            'integrity_verified': True, 'source_authenticity_verified': False,
            'runner_isolation_proven': False, 'signing_allowed': False,
            'release_eligible': False, 'published': False}
