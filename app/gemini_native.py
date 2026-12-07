"""Gemini Developer API native transport. No secret in URLs or error messages."""
from __future__ import annotations
import re
import random
import time
import httpx

BASE = 'https://generativelanguage.googleapis.com/v1beta'
# Only documented Flash-Lite text models; never silently route to another provider.
LITE_MODELS = ('gemini-3.5-flash-lite', 'gemini-3.1-flash-lite')
RETRYABLE = {500, 502, 503, 504}

def _generate(client, model, headers, payload, pause):
    models = [model] + [m for m in LITE_MODELS if m != model][:1] if model in LITE_MODELS else [model]
    last = None
    for index, active in enumerate(models):
        for attempt in range(2):
            response = client.post(f'{BASE}/models/{active}:generateContent', headers=headers, json=payload)
            if response.status_code == 200:
                return active, response
            # Do not retry authentication, invalid requests or exhausted quota.
            if response.status_code not in RETRYABLE and response.status_code != 404:
                return active, response
            if response.status_code == 404:
                if last is None: last = (active, response)
                break
            last = (active, response)
            if attempt == 0:
                # Honor a short provider Retry-After, without an unbounded request wait.
                try: retry_after = float(response.headers.get('Retry-After', '0'))
                except (ValueError, TypeError): retry_after = 0
                pause(max(3, min(15, retry_after)) + random.uniform(0, .5))
        if index + 1 < len(models): pause(4 + random.uniform(0, .5))
    return last



def is_gemini(settings):
    # Old installations using the Google OpenAI-compatible URL migrate automatically.
    return settings.openai_api_style == 'gemini_native' or (
        settings.openai_model.startswith('gemini-') and
        settings.openai_base_url.rstrip('/') in (BASE, BASE + '/openai'))


def _error(response):
    status = response.status_code
    try:
        data = response.json().get('error', {})
    except (ValueError, AttributeError):
        data = {}
    if not isinstance(data, dict): data = {}
    # Only allow safe machine codes, not raw provider text or request bodies.
    reason = data.get('status', '')
    details = data.get('details', [])
    if isinstance(details, list):
        for d in details:
            if isinstance(d, dict) and isinstance(d.get('reason'), str):
                reason = d['reason']; break
    if not isinstance(reason, str) or not re.fullmatch(r'[A-Z0-9_]{1,100}', reason): reason = 'UNKNOWN'
    if status in (401, 403) or reason in ('API_KEY_INVALID','API_KEY_SERVICE_BLOCKED','API_KEY_EXPIRED','ACCESS_TOKEN_TYPE_UNSUPPORTED'):
        code = 'AUTHENTICATION_FAILED'
    elif status == 429: code = 'RATE_LIMITED'
    elif status in (400,404,422): code = 'BAD_REQUEST'
    elif status in (408,504): code = 'TIMEOUT'
    else: code = 'API_ERROR'
    return code, f'Gemini HTTP {status} · {reason}'


def analyze(email, settings, *, transport=None, pause=time.sleep):
    from app.analyzer import (SYSTEM_PROMPT, RESPONSE_SCHEMA, build_user_message,
                              _failure, _parse_output, MAX_OUTPUT_TOKENS)
    model = settings.openai_model
    if not re.fullmatch(r'gemini-[a-zA-Z0-9.-]+', model):
        return _failure('CONFIGURATION_MISSING','Gemini model identifier is invalid',model=model)
    key = settings.openai_api_key.strip()
    if not key or any(c.isspace() for c in key):
        return _failure('AUTHENTICATION_FAILED','Gemini key is empty or contains whitespace',model=model)
    headers = {'x-goog-api-key': key, 'Content-Type':'application/json'}
    # Native responseJsonSchema, with local validation unchanged. The null enum
    # is expressed as a union because Gemini string enums accept strings only.
    import copy
    schema = copy.deepcopy(RESPONSE_SCHEMA)
    schema['properties']['status'] = {'anyOf':[{'type':'string','enum':['CONFIRMED','REJECTED','PARTIAL','NEEDS_REVIEW']},{'type':'null'}]}
    payload = {'systemInstruction':{'parts':[{'text':SYSTEM_PROMPT}]},
               'contents':[{'role':'user','parts':[{'text':build_user_message(email)}]}],
               'generationConfig':{'responseMimeType':'application/json','responseJsonSchema':schema,
                                   'maxOutputTokens':MAX_OUTPUT_TOKENS}}
    try:
        with httpx.Client(timeout=90, follow_redirects=False, transport=transport) as client:
            model, response = _generate(client, model, headers, payload, pause)
            if response.status_code != 200:
                code,detail=_error(response)
                return _failure(code,detail,model=model)
            data=response.json()
    except httpx.TimeoutException:
        return _failure('TIMEOUT','Gemini request timed out',model=model)
    except httpx.RequestError:
        return _failure('CONNECTION_ERROR','Gemini DNS/network/TLS connection failed',model=model)
    except ValueError:
        return _failure('INVALID_OUTPUT','Gemini returned invalid JSON envelope',model=model)
    if not isinstance(data,dict): return _failure('INVALID_OUTPUT','Invalid Gemini envelope',model=model)
    candidates=data.get('candidates')
    if not isinstance(candidates,list) or not candidates or not isinstance(candidates[0],dict):
        code='REFUSED' if data.get('promptFeedback') else 'INVALID_OUTPUT'
        return _failure(code,'Gemini returned no usable candidate',model=model)
    candidate=candidates[0]
    finish=candidate.get('finishReason')
    if finish == 'MAX_TOKENS': return _failure('INCOMPLETE','Gemini output token limit',model=model)
    if finish != 'STOP': return _failure('REFUSED','Gemini response did not complete normally',model=model)
    content=candidate.get('content') or {}
    parts=content.get('parts',[]) if isinstance(content,dict) else []
    text=''.join(p['text'] for p in parts if isinstance(p,dict) and not p.get('thought') and isinstance(p.get('text'),str)) if isinstance(parts,list) else ''
    return _parse_output(text,model=model,request_id=None)


def user_message(result):
    hints={'AUTHENTICATION_FAILED':'Açar rədd edildi. Google AI Studio-da yeni Gemini açarı yaradın və Setup-Gemini.cmd ilə daxil edin.',
           'RATE_LIMITED':'Gemini kvotası və ya sorğu limiti aşılıb. AI Studio usage və billing bölməsini yoxlayın.',
           'BAD_REQUEST':'Gemini model və ya sorğu formatını qəbul etmədi. Modelin hesabınızda əlçatanlığını yoxlayın.',
           'CONNECTION_ERROR':'Google serverinə bağlantı qurulmadı. İnternet, DNS, proxy və firewall-u yoxlayın.',
           'TIMEOUT':'Google vaxtında cavab vermədi. Yenidən yoxlayın.',
           'API_ERROR':'Gemini xidməti cavab vermədi. Avtomatik təkrar sorğular və uyğun ehtiyat model də nəticə vermədi. AI Studio xidmətini yoxlayın; offline demo ayrıca işləyir.',
           'INVALID_OUTPUT':'Gemini cavabı tələb olunan JSON sxeminə uyğun olmadı.',
           'CONFIGURATION_MISSING':'Gemini açarı və modeli konfiqurasiya edilməlidir.'}
    detail=result.error_detail or ''
    safe=detail if re.fullmatch(r'Gemini HTTP \d{3} · [A-Z0-9_]{1,100}',detail) else ''
    return hints.get(result.error_code,'Gemini analizi uğursuz oldu: '+str(result.error_code)) + (' ('+safe+')' if safe else '')
