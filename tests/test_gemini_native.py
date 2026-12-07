from dataclasses import replace
import json
from pathlib import Path
import httpx
import pytest
from app import analyzer
from app.config import Settings
from app.gemini_native import analyze, is_gemini, user_message

S=Settings(openai_api_key='AQ.synthetic-test-only',openai_model='gemini-3.1-flash-lite',openai_api_style='gemini_native')
E=analyzer.EmailInput(subject='Synthetic',body='Our organization cannot attend the event due to workload.')
FIX=next(x['expected_ai_output'] for x in json.loads((Path(__file__).parents[1]/'data/demo/expected_results.json').read_text()) if x['expected_ai_output'] is not None)

def test_native_transport_and_validation():
    def handler(req):
        assert req.url.host=='generativelanguage.googleapis.com'
        assert req.url.path=='/v1beta/models/gemini-3.1-flash-lite:generateContent'
        assert req.headers['x-goog-api-key']==S.openai_api_key
        assert 'authorization' not in req.headers and not req.url.query
        body=json.loads(req.content)
        assert body['generationConfig']['responseMimeType']=='application/json'
        assert 'responseJsonSchema' in body['generationConfig']
        assert E.body in body['contents'][0]['parts'][0]['text']
        return httpx.Response(200,json={'candidates':[{'finishReason':'STOP','content':{'parts':[{'thought':True,'text':'ignore'},{'text':json.dumps(FIX)}]}}]})
    r=analyze(E,S,transport=httpx.MockTransport(handler)); assert r.ok and r.output==FIX

@pytest.mark.parametrize('http,reason,code',[(401,'ACCESS_TOKEN_TYPE_UNSUPPORTED','AUTHENTICATION_FAILED'),(400,'API_KEY_INVALID','AUTHENTICATION_FAILED'),(429,'RESOURCE_EXHAUSTED','RATE_LIMITED'),(404,'NOT_FOUND','BAD_REQUEST'),(503,'UNAVAILABLE','API_ERROR')])
def test_error_mapping(http,reason,code):
    def handler(req):return httpx.Response(http,json={'error':{'status':reason,'message':S.openai_api_key}})
    r=analyze(E,S,transport=httpx.MockTransport(handler),pause=lambda _:None); assert not r.ok and r.error_code==code
    assert reason in user_message(r) and S.openai_api_key not in repr(r)+user_message(r)

def test_reject_bad_json():
    def handler(req):return httpx.Response(200,json={'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':'{}'}]}}]})
    assert analyze(E,S,transport=httpx.MockTransport(handler)).error_code=='INVALID_OUTPUT'

def test_old_gemini_compatible_configuration_uses_native(monkeypatch):
    import app.gemini_native as native
    old=replace(S,openai_api_style='chat_completions',openai_base_url='https://generativelanguage.googleapis.com/v1beta/openai/')
    assert is_gemini(old)
    expected=analyzer.AnalysisResult(True,FIX,None,None,None,'native',None)
    monkeypatch.setattr(native,'analyze',lambda email,settings:expected)
    assert analyzer.analyze_email(E,settings=old)==expected

def test_no_network():
    def handler(req):raise httpx.ConnectError('fake',request=req)
    assert analyze(E,S,transport=httpx.MockTransport(handler)).error_code=='CONNECTION_ERROR'


def test_workspace_check_surfaces_safe_provider_error(monkeypatch):
    from fastapi.testclient import TestClient
    from app.web.server import app
    from app.api.dependencies import get_settings, get_analyzer
    failure=analyzer._failure('AUTHENTICATION_FAILED','Gemini HTTP 401 · ACCESS_TOKEN_TYPE_UNSUPPORTED',model=S.openai_model)
    monkeypatch.setitem(app.dependency_overrides,get_settings,lambda:S)
    monkeypatch.setitem(app.dependency_overrides,get_analyzer,lambda:lambda email,settings:failure)
    with TestClient(app,base_url='http://127.0.0.1:8501') as c:
        r=c.post('/api/v1/workspace/check-ai',json={},headers={'X-Event-Agent-Request':'1','Origin':'http://127.0.0.1:8501'})
        assert r.status_code==503 and 'ACCESS_TOKEN_TYPE_UNSUPPORTED' in r.text
        assert 'OpenAI xidmətində' not in r.text and S.openai_api_key not in r.text
        assert c.get('/api/v1/workspace/integrations').json()['ai']['provider']=='Google Gemini'

def _success():
    return httpx.Response(200,json={'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(FIX)}]}}]})

def test_503_retry_then_success():
    seen=[]; delays=[]
    def handler(req):
        seen.append(req.url.path)
        assert 'candidateCount' not in json.loads(req.content)['generationConfig']
        return httpx.Response(503,json={'error':{'status':'UNAVAILABLE'}}) if len(seen)==1 else _success()
    r=analyze(E,S,transport=httpx.MockTransport(handler),pause=delays.append)
    assert r.ok and r.model==S.openai_model and len(seen)==2 and len(delays)==1

def test_503_fallback_reports_actual_model():
    seen=[]
    def handler(req):
        seen.append(req.url.path)
        return httpx.Response(503,json={'error':{'status':'UNAVAILABLE'}}) if '3.1-flash-lite' in req.url.path else _success()
    r=analyze(E,S,transport=httpx.MockTransport(handler),pause=lambda _:None)
    assert r.ok and r.model=='gemini-3.5-flash-lite' and len(seen)==3

def test_503_all_models_fail_bounded():
    seen=[]
    def handler(req):
        seen.append(req.url.path)
        return httpx.Response(503,json={'error':{'status':'UNAVAILABLE'}})
    r=analyze(E,S,transport=httpx.MockTransport(handler),pause=lambda _:None)
    assert not r.ok and r.error_code=='API_ERROR' and len(seen)==4

def test_invalid_key_never_retries():
    seen=[]
    def handler(req):
        seen.append(req.url.path)
        return httpx.Response(403,json={'error':{'status':'PERMISSION_DENIED'}})
    r=analyze(E,S,transport=httpx.MockTransport(handler),pause=lambda _:None)
    assert not r.ok and r.error_code=='AUTHENTICATION_FAILED' and len(seen)==1

def test_evaluation_uses_native_without_openai_client(monkeypatch):
    from tests import phase8_metrics
    expected=analyzer.AnalysisResult(True,FIX,None,None,None,'gemini-3.5-flash-lite',None)
    def forbidden(*args,**kwargs): raise AssertionError('OpenAI client must not be used')
    monkeypatch.setattr(phase8_metrics,'create_client',forbidden)
    monkeypatch.setattr(phase8_metrics,'analyze_email',lambda email,settings:expected)
    adapter=phase8_metrics.LiveAnalyzer(S)
    assert adapter(E,settings=S) is expected
    assert adapter.last['model']=='gemini-3.5-flash-lite' and adapter.last['usage'] is None
