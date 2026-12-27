import pytest


@pytest.fixture(autouse=True)
def example_repository(monkeypatch):
    from github_sync import REPOSITORIES
    monkeypatch.setitem(REPOSITORIES, "gh-test-owner-test-app", "test-owner/test-app")
