import pytest
from runner_workflow_policy import validate_workflow_text

BASE = '''name: Manual build
on:
  workflow_dispatch:
permissions:
  contents: read
jobs:
  build:
    runs-on: [self-hosted, Windows, X64, paketleme-merkezi]
    steps:
      - run: echo ok
'''


def test_safe_manual_workflow():
    assert validate_workflow_text(BASE)['approved_for_manual_review']


@pytest.mark.parametrize('fragment', ['push:', 'pull_request:', 'pull_request_target:', 'schedule:'])
def test_reject_extra_trigger(fragment):
    with pytest.raises(ValueError, match='workflow_dispatch'):
        validate_workflow_text(BASE.replace('  workflow_dispatch:', '  workflow_dispatch:\n  ' + fragment))


def test_reject_github_hosted_runner():
    with pytest.raises(ValueError, match='runner'):
        validate_workflow_text(BASE.replace('[self-hosted, Windows, X64, paketleme-merkezi]', 'windows-latest'))


def test_reject_write_permissions():
    with pytest.raises(ValueError, match='yetki'):
        validate_workflow_text(BASE.replace('contents: read', 'contents: write'))


def test_reject_unspecified_permissions():
    with pytest.raises(ValueError, match='yetki'):
        validate_workflow_text(BASE.replace('permissions:\n  contents: read\n', ''))


def test_reject_bad_yaml():
    with pytest.raises(ValueError):
        validate_workflow_text('[[[')
