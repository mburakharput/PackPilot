from source_intelligence_catalog import catalogue


def scan(files):
    return catalogue(files, files.__getitem__)


def entries(result, group, key):
    return [v for v in result['groups'][group] if v['field'] == key]


def test_fastapi_app_and_router():
    data = {
        'requirements.txt': 'fastapi>=0.100\n',
        'main.py': 'from fastapi import FastAPI, APIRouter\napp=FastAPI(title="Öğretmen API", version="2.1", docs_url="/docs")\nrouter=APIRouter()\n',
    }
    result = scan(data)
    assert entries(result, 'architecture', 'fastapi_title')[0]['value'] == 'Öğretmen API'
    assert entries(result, 'architecture', 'fastapi_version')[0]['value'] == '2.1'
    assert entries(result, 'architecture', 'fastapi_router')
    assert not entries(result, 'architecture', 'flask_flask')


def test_django_settings_without_direct_import():
    data = {
        'requirements.txt': 'Django>=5\n',
        'config/settings.py': 'INSTALLED_APPS=["django.contrib.auth","home"]\nROOT_URLCONF="config.urls"\nALLOWED_HOSTS=["example.org"]\n',
    }
    result = scan(data)
    assert entries(result, 'architecture', 'django_root_urlconf')[0]['value'] == 'config.urls'
    assert {x['value'] for x in entries(result, 'dependencies', 'django_installed_app')} == {'django.contrib.auth', 'home'}


def test_flask_blueprint_and_streamlit_two_frameworks():
    data = {
        'requirements.txt': 'flask==3.0\nstreamlit==1.30\n',
        'app.py': 'from flask import Flask, Blueprint\napp=Flask(__name__)\napi=Blueprint("api", __name__)\n',
        'streamlit_app.py': 'import streamlit as st\nst.set_page_config(page_title="İş Takibi", page_icon="assets/app.ico")\n',
        'config/.streamlit/config.toml': '[server]\nheadless=true\n[theme]\nbase="dark"\n',
    }
    result = scan(data)
    assert entries(result, 'architecture', 'flask_blueprint_name')[0]['value'] == 'api'
    assert entries(result, 'architecture', 'streamlit_page_title')[0]['value'] == 'İş Takibi'
    assert entries(result, 'visuals', 'streamlit_page_icon_candidate')[0]['value'] == 'assets/app.ico'
    assert entries(result, 'architecture', 'streamlit_server_headless')[0]['value'] == 'True'


def test_inactive_reader_never_opens_scripts():
    data = {'pyproject.toml': '[project]\nname="plain"\nversion="1.0"\n',
            'main.py': 'from fastapi import FastAPI\nFastAPI(title="Should not inspect")\n'}
    reads = []
    catalogue(data, lambda path: reads.append(path) or data[path])
    assert not entries(catalogue(data, data.__getitem__), 'architecture', 'fastapi_title')


def test_dynamic_expressions_not_evaluated():
    data = {'requirements.txt': 'fastapi\n',
            'main.py': 'from fastapi import FastAPI\napp=FastAPI(title=compute_title())\n'}
    result = scan(data)
    assert not entries(result, 'architecture', 'fastapi_title')


def test_oversized_and_malformed_sources_are_bounded():
    data = {'requirements.txt': 'flask\n',
            'app.py': 'x' * (129 * 1024), 'server.py': 'from flask import Flask\napp=Flask(\n'}
    assert not entries(scan(data), 'architecture', 'flask_flask')


def test_web_evidence_is_not_build_permission():
    data = {'requirements.txt': 'fastapi\n', 'app.py': 'from fastapi import FastAPI\na=FastAPI()\n'}
    result = scan(data)
    assert result['execution_authorized'] is False
    assert result['publish_authorized'] is False


def test_framework_specific_coverage_not_wrongly_shared():
    data = {'requirements.txt': 'fastapi\nflask\n',
            'app.py': 'from flask import Flask\napp=Flask(__name__)\n',
            'main.py': 'from fastapi import FastAPI\napp=FastAPI(title="API")\n'}
    coverage = scan(data)['python_subtechnology_coverage']
    by_id = {item['id']: item for item in coverage['subtechnologies']}
    fastapi = by_id['fastapi']['groups']['architecture']['specific_evidence']
    flask = by_id['flask']['groups']['architecture']['specific_evidence']
    assert any(x['rule'] == 'fastapi.ast.argument' for x in fastapi)
    assert not any(x['rule'] == 'flask.ast.constructor' for x in fastapi)
    assert any(x['rule'] == 'flask.ast.constructor' for x in flask)
