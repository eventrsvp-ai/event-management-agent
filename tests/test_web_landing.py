"""Product landing route does not replace the legacy API root."""
from fastapi.testclient import TestClient
from app.web.server import app
from app.api.main import create_app

def test_landing_served_at_root():
    with TestClient(app,base_url='http://localhost') as client:
        response=client.get('/')
        assert response.status_code==200
        assert 'text/html' in response.headers['content-type']
        assert 'Dəvətlərdən' in response.text
        assert 'href="/workspace/"' in response.text
        assert 'Nümunə məlumatlar' in response.text

def test_workspace_assets_and_return_link():
    with TestClient(app,base_url='http://localhost') as client:
        for path in ['/site/landing.css','/site/landing.js','/site/mark.svg','/workspace/style.css','/workspace/app.js']:
            assert client.get(path).status_code==200
        response=client.get('/workspace/')
        assert response.status_code==200
        assert 'class="home-link" href="/"' in response.text
        assert client.get('/ui',follow_redirects=False).headers['location']=='/workspace/'

def test_legacy_api_root_still_json():
    with TestClient(create_app(),base_url='http://localhost') as client:
        assert client.get('/').json()['docs']=='/docs'
