"""Regression: account check and repository enumeration must be independent."""
import json
import subprocess
from unittest.mock import patch

import pytest

from github_project_catalog import available_repositories


def test_existing_login_not_blocked_by_auth_status():
    commands = []
    def invoke(cmd, **kwargs):
        commands.append(cmd)
        if cmd[1:3] == ['api', 'user']:
            return subprocess.CompletedProcess(cmd, 0, 'example\n', '')
        return subprocess.CompletedProcess(cmd, 0, json.dumps([[{
            'full_name': 'example/App', 'name': 'App', 'private': True}]]), '')
    with patch('github_project_catalog.shutil.which', return_value='gh'), \
         patch('github_project_catalog.subprocess.run', side_effect=invoke):
        result = available_repositories()
    assert result[0]['repository'] == 'example/App'
    assert all('auth' not in cmd for cmd in commands)
    assert result[0]['owned'] is True


@pytest.mark.parametrize('stderr, expected', [
    ('HTTP 401: Bad credentials', 'oturumu geçersiz'),
    ('HTTP 403: Resource not accessible', 'erişim yetkisi'),
    ('API rate limit exceeded', 'istek sınırına'),
    ('Could not resolve host', 'ağ bağlantısı'),
])
def test_list_error_is_not_generic_login_error(stderr, expected):
    calls = [
        subprocess.CompletedProcess([], 0, 'example\n', ''),
        subprocess.CompletedProcess([], 1, '', stderr),
    ]
    with patch('github_project_catalog.shutil.which', return_value='gh'), \
         patch('github_project_catalog.subprocess.run', side_effect=calls):
        with pytest.raises(ValueError, match=expected):
            available_repositories()
