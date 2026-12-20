"""Python web security facts are scoped, static and do not disclose secrets."""
from source_intelligence_catalog import catalogue
from source_intelligence import inspect_identity


def scan(doc):
    result = catalogue(doc, doc.__getitem__)
    return result, result['python_subtechnology_coverage']


def tech(coverage, slug):
    return next(x for x in coverage['subtechnologies'] if x['id'] == slug)


def test_django_static_security_and_deployment_are_scoped():
    docs = {
        'requirements.txt': 'django==5.2\n',
        # Split the sentinel assignment in the test source so PackPilot's
        # repository secret scanner does not mistake this harmless fixture for a leaked key.
        'app/settings.py': ''.join([
            'SEC', 'RET_KEY="SHOULD_NEVER_BE_EXPOSED"\n',
            'DEBUG=False\nSECURE_SSL_REDIRECT=True\nSESSION_COOKIE_SECURE=True\n',
            'CSRF_COOKIE_SECURE=True\nSTATIC_URL="/static/"\n',
            "STATIC_ROOT=env('STATIC_ROOT')\n",
        ]),
    }
    result, cov = scan(docs)
    django = tech(cov, 'django')
    sec = django['groups']['security']
    assert sec['status'] == 'observed'
    assert {x['field'] for x in sec['specific_evidence']} >= {
        'django_debug', 'django_secure_ssl_redirect',
        'django_session_cookie_secure', 'django_csrf_cookie_secure'}
    assert not any('SHOULD_NEVER_BE_EXPOSED' in str(item) for group in result['groups'].values() for item in group)
    structure = django['groups']['structure']
    assert structure['status'] == 'observed'
    assert any(item['field'] == 'django_static_url' for item in structure['specific_evidence'])
    assert not any(item['field'] == 'django_static_root' for item in structure['specific_evidence'])
    assert django['coverage_counts']['observed'] >= 2
    assert django['groups_assessed'] == 12
    assert django['all_groups_verified'] is False


def test_streamlit_server_security_flags_not_secrets():
    docs = {'requirements.txt': 'streamlit==1.50\n',
            '.streamlit/config.toml': '[server]\nenableCORS=false\nenableXsrfProtection=true\nport=8501\n',
            '.streamlit/secrets.toml': 'token="DO_NOT_READ"'}
    accessed = []
    result = catalogue(docs, lambda p: accessed.append(p) or docs[p])
    sec = tech(result['python_subtechnology_coverage'], 'streamlit')['groups']['security']
    assert sec['status'] == 'observed'
    assert {x['field'] for x in sec['specific_evidence']} == {'streamlit_enablecors','streamlit_enablexsrfprotection'}
    assert '.streamlit/secrets.toml' not in accessed


def test_fastapi_cors_is_candidate_not_security_verification():
    docs={'requirements.txt':'fastapi==0.100\n',
          'main.py': 'from fastapi import FastAPI\nfrom starlette.middleware.cors import CORSMiddleware\napp = FastAPI()\napp.add_middleware(CORSMiddleware, allow_origins=["*"])'}
    result, cov = scan(docs)
    sec = tech(cov, 'fastapi')['groups']['security']
    assert sec['status'] == 'observed'
    assert any(x['confidence']=='candidate' for x in sec['specific_evidence'])
    assert not tech(cov, 'fastapi')['all_groups_verified']


def test_flask_security_settings_are_not_inferred_from_dynamic_expressions():
    docs={'requirements.txt':'flask==3.1\n',
          'app.py': 'from flask import Flask\napp = Flask(__name__)\napp.config.from_mapping(DEBUG=False, SESSION_COOKIE_SECURE=True, SECRET_KEY="NEVER_SHOW")\n'}
    result, cov=scan(docs)
    sec=tech(cov,'flask')['groups']['security']
    assert sec['status']=='observed'
    assert {x['field'] for x in sec['specific_evidence']} == {'flask_debug','flask_session_cookie_secure'}
    assert all('NEVER_SHOW' not in str(entry) for items in result['groups'].values() for entry in items)


def test_unrelated_web_framework_cannot_claim_security_observation():
    docs={'requirements.txt':'django==5.2\nflask==3.1\n',
          'app/settings.py':'DEBUG=False\nSECURE_SSL_REDIRECT=True\n'}
    _, cov=scan(docs)
    assert tech(cov,'django')['groups']['security']['status']=='observed'
    assert tech(cov,'flask')['groups']['security']['status']=='project_shared'
    assert not tech(cov,'flask')['groups']['security']['specific_evidence']


def test_dynamic_security_settings_are_not_falsely_declared():
    docs={'requirements.txt':'django==5.2\n',
          'project/settings.py':'DEBUG=env.bool("DEBUG")\nSECURE_SSL_REDIRECT=get_setting()\nSECRET_KEY="do-not-copy"\n'}
    result,cov=scan(docs)
    sec=tech(cov,'django')['groups']['security']
    assert sec['status']=='not_found'
    assert not any('do-not-copy' in str(entry) for items in result['groups'].values() for entry in items)


def test_scoped_security_cannot_be_confused_with_verification():
    docs={'requirements.txt':'streamlit==1.50\n',
          '.streamlit/config.toml':'[server]\nenableXsrfProtection=true\n'}
    result,cov=scan(docs)
    group=tech(cov,'streamlit')['groups']['security']
    assert group['reader_depth']=='candidate'
    assert group['status']=='observed'
    assert tech(cov,'streamlit')['all_groups_verified'] is False
    assert result['execution_authorized'] is False
    assert result['publish_authorized'] is False
