# coding: utf-8
import base64
import json
from unittest.mock import patch

import pytest
import app as app_module
import config
from services import custom_providers as custom
from services.request_utils import normalize_analyzer
from services import professional_jobs, spu_jobs, image_translation


@pytest.fixture
def registry(tmp_path, monkeypatch):
    path = tmp_path / 'settings.json'
    path.write_text(json.dumps({'unrelated_old_service': {'api_key': 'preserve'}}), encoding='utf-8')
    monkeypatch.setattr(config, 'SETTINGS_PATH', str(path))
    monkeypatch.setattr(app_module, 'SETTINGS_PATH', str(path))
    app_module.app.config['TESTING'] = True
    return app_module.app.test_client(), path


def entry(kind='llm', protocol='responses', identifier='custom_1234567890123456'):
    return {'id': identifier, 'kind': kind, 'protocol': protocol, 'name': '测试接口',
            'base_url': 'https://example.test/v1', 'model': 'test-model', 'api_key': 'secret-value'}


def test_profile_roundtrip_preserves_key_and_unrelated_settings(registry):
    client, path = registry
    assert client.post('/api/settings', json={'custom_providers': [entry()]}).status_code == 200
    returned = next(p for p in client.get('/api/settings').get_json()['custom_providers'] if p['id'] == entry()['id'])
    assert returned['has_key'] and 'api_key' not in returned
    returned.update(name='更新名称', api_key='')
    assert client.post('/api/settings', json={'custom_providers': [returned]}).status_code == 200
    saved = json.loads(path.read_text(encoding='utf-8'))
    assert next(p for p in saved['custom_providers'] if p['id'] == entry()['id'])['api_key'] == 'secret-value'
    assert saved['unrelated_old_service']['api_key'] == 'preserve'
    assert normalize_analyzer(returned['id']) == returned['id']
    assert client.post('/api/settings', json={'custom_providers': []}).status_code == 200
    assert normalize_analyzer(returned['id']) is None


def test_invalid_profile_does_not_change_file(registry):
    client, path = registry
    before = path.read_text(encoding='utf-8')
    item = entry(); item['base_url'] = 'file:///local'
    assert client.post('/api/settings', json={'custom_providers': [item]}).status_code == 400
    assert path.read_text(encoding='utf-8') == before


class Response:
    ok = True
    status_code = 200
    def __init__(self, payload): self.payload = payload
    def json(self): return self.payload
    def raise_for_status(self): pass


@pytest.mark.parametrize('protocol', ['chat', 'responses'])
def test_text_protocol_payload_and_vision(protocol):
    payload = {'choices': [{'message': {'content': 'done'}}]} if protocol == 'chat' else {'output': [{'role': 'assistant', 'content': [{'type':'output_text','text':'done'}]}]}
    with patch.object(custom, 'request_without_env_proxy', return_value=Response(payload)) as call:
        result = custom.post_text('key', 'https://example.test/v1', 'model', 'system', ['data:image/png;base64,abc'], 'hello', protocol=protocol)
    assert result == 'done'
    args, kwargs = call.call_args
    assert args[1].endswith('/responses' if protocol == 'responses' else '/chat/completions')
    contents = kwargs['json']['input' if protocol == 'responses' else 'messages'][1]['content']
    assert contents[0]['type'] == ('input_image' if protocol == 'responses' else 'image_url')


def test_image_url_base64_and_multipart():
    data = base64.b64encode(b'\x89PNG\r\n\x1a\nfixture').decode('ascii')
    with patch.object(custom, 'request_without_env_proxy', return_value=Response({'data': [{'b64_json': data}]})) as call:
        result = custom.submit_image(data, 'prompt', 'key', model='m', base_url='https://example.test/v1', image_b64_list=[data, data])
    assert result['b64'] == data and result['extension'] == 'png'
    assert call.call_args.args[1].endswith('/images/edits')
    assert len(call.call_args.kwargs['files']) == 2
    with patch.object(custom, 'request_without_env_proxy', return_value=Response({'data': [{'url': 'https://example.test/image.png'}]})) as call:
        result = custom.submit_image('', 'prompt', 'key', model='m', base_url='https://example.test/v1')
    assert result['urls'] == ['https://example.test/image.png']
    assert call.call_args.args[1].endswith('/images/generations')
    assert not custom.image_result(Response({'task_id': 'unpollable'}))['success']
    assert not custom.image_result(Response({'data': [{'b64_json': '???'}]}))['success']


def test_routes_accept_custom_provider_in_all_modes(registry):
    client, path = registry
    llm, image = entry(), entry('image', 'images', 'custom_1234567890123457')
    assert client.post('/api/settings', json={'custom_providers': [llm, image]}).status_code == 200
    assert app_module._analysis_backend({'analyzer': llm['id']})['name'] == llm['id']
    from professional_routes import _professional_backend
    from spu_routes import _spu_backend
    assert _professional_backend(llm['id'])['name'] == llm['id']
    assert _spu_backend(llm['id'])['name'] == llm['id']
    assert image_translation.normalize_options({'analyzer': llm['id'], 'provider': image['id']})['provider'] == image['id']
    # Both job functions must resolve the custom provider before starting a job.
    with patch.object(professional_jobs.threading.Thread, 'start'), patch.object(spu_jobs.threading.Thread, 'start'):
        p = professional_jobs.submit_professional_generation({'base64': 'aGVsbG8=', 'prompts': ['x'], 'provider': image['id']})
        assert p['job_id']
        q = spu_jobs.submit_spu_generation({'base64': 'aGVsbG8=', 'prompts': ['x'], 'provider': image['id']})
        assert q['job_id']
        response = client.post('/api/generate', json={'mode': 'free', 'prompts': ['x'], 'provider': image['id']})
        assert response.status_code == 200


def test_llm_connection_test_uses_saved_protocol(registry):
    client, path = registry
    llm = entry()
    assert client.post('/api/settings', json={'custom_providers': [llm]}).status_code == 200
    with patch.object(custom, 'post_text', return_value='OK') as post:
        assert client.post('/api/custom-providers/' + llm['id'] + '/test').get_json()['ok']
        assert post.call_args.kwargs['protocol'] == 'responses'
    assert client.post('/api/custom-providers/nonexistent/test').status_code == 404


def test_default_deepseek_requires_only_key(registry):
    client, path = registry
    providers = client.get('/api/settings').get_json()['custom_providers']
    default = providers[0]
    assert default['id'] == custom.DEEPSEEK_ID
    assert default['base_url'] == 'https://api.deepseek.com'
    assert default['model'] == 'deepseek-flash'
    default['api_key'] = 'deepseek-secret'
    assert client.post('/api/settings', json={'custom_providers': [default]}).status_code == 200
    assert custom.get_provider(custom.DEEPSEEK_ID, 'llm')['api_key'] == 'deepseek-secret'
    assert app_module._analysis_backend({'analyzer': custom.DEEPSEEK_ID})['model'] == 'deepseek-flash'
    assert 'deepseek-secret' not in str(client.get('/api/settings').get_json())


def test_model_discovery_unsaved_key_and_saved_key(registry):
    client, path = registry
    profile = entry()
    payload = {'data': [{'id': 'model-a', 'input_modalities': ['text', 'image']}, {'id': 'model-b'}, {'id': 'model-a'}]}
    with patch.object(custom, 'request_without_env_proxy', return_value=Response(payload)) as request:
        result = client.post('/api/custom-providers/models', json=profile)
        assert [m['id'] for m in result.get_json()['models']] == ['model-a', 'model-b']
        assert request.call_args.args[1] == 'https://example.test/v1/models'
        assert request.call_args.kwargs['allow_redirects'] is False
    assert client.post('/api/settings', json={'custom_providers': [profile]}).status_code == 200
    with patch.object(custom, 'request_without_env_proxy', return_value=Response(payload)) as request:
        profile['api_key'] = ''
        assert client.post('/api/custom-providers/models', json=profile).status_code == 200
        assert request.call_args.kwargs['headers']['Authorization'] == 'Bearer secret-value'
        profile['base_url'] = 'https://other.example/v1'
        assert client.post('/api/custom-providers/models', json=profile).status_code == 400
        assert request.call_count == 1


def test_model_discovery_fails_cleanly(registry):
    client, path = registry
    profile = entry()
    with patch.object(custom, 'request_without_env_proxy', return_value=Response({'data': []})):
        response = client.post('/api/custom-providers/models', json=profile)
        assert response.status_code == 400
        assert 'secret-value' not in response.get_data(as_text=True)
    redirect = Response({}); redirect.status_code = 302
    with patch.object(custom, 'request_without_env_proxy', return_value=redirect):
        assert client.post('/api/custom-providers/models', json=profile).status_code == 400


def test_model_discovery_html_error_is_explained(registry):
    client, _ = registry
    class HtmlResponse(Response):
        def json(self):
            raise ValueError("invalid JSON")
    with patch.object(custom, 'request_without_env_proxy', return_value=HtmlResponse({})):
        response = client.post('/api/custom-providers/models', json=entry())
    assert response.status_code == 400
    assert '非 JSON' in response.get_json()['error']


def test_model_discovery_reports_connection_without_leaking_key(registry):
    import requests
    client, _ = registry
    with patch.object(custom, 'request_without_env_proxy', side_effect=requests.exceptions.ConnectionError('secret-value')):
        response = client.post('/api/custom-providers/models', json=entry())
    assert response.status_code == 502
    message = response.get_json()['error']
    assert '连接' in message and '未收到' in message
    assert 'secret-value' not in message


def test_model_catalog_migrates_and_preserves_enabled_choices(registry):
    client, path = registry
    profile = entry()
    assert client.post('/api/settings', json={'custom_providers': [profile]}).status_code == 200
    saved = next(p for p in client.get('/api/settings').get_json()['custom_providers'] if p['id'] == profile['id'])
    assert saved['models'] == ['test-model'] and saved['enabled_models'] == ['test-model']
    saved['models'] = ['test-model', 'model-two', 'model-three']
    saved['enabled_models'] = ['model-two', 'model-three']
    assert client.post('/api/settings', json={'custom_providers': [saved]}).status_code == 200
    p = custom.get_provider(profile['id'])
    assert p['models'] == ['test-model', 'model-two', 'model-three']
    assert p['enabled_models'] == ['model-two', 'model-three']
    assert p['api_key'] == 'secret-value' and p['model'] == 'model-two'
    assert custom.selected_model(p, 'model-three') == 'model-three'
    with pytest.raises(custom.ModelSelectionError): custom.selected_model(p, 'test-model')
    saved['enabled_models'] = ['not-listed']
    assert client.post('/api/settings', json={'custom_providers': [saved]}).status_code == 400
    assert custom.get_provider(profile['id'])['enabled_models'] == ['model-two', 'model-three']


def test_selected_model_is_routed_to_all_workflows(registry):
    client, path = registry
    llm, image = entry(), entry('image', 'images', 'custom_1234567890123457')
    for profile in (llm, image):
        profile['models'] = ['test-model', 'second']
        profile['enabled_models'] = ['test-model', 'second']
    assert client.post('/api/settings', json={'custom_providers': [llm, image]}).status_code == 200
    assert app_module._analysis_backend({'analyzer': llm['id'], 'analyzer_model': 'second'})['model'] == 'second'
    from professional_routes import _professional_backend
    from spu_routes import _spu_backend
    assert _professional_backend(llm['id'], 'second')['model'] == 'second'
    assert _spu_backend(llm['id'], 'second')['model'] == 'second'
    options = image_translation.normalize_options({'analyzer': llm['id'], 'analyzer_model': 'second',
                                                    'provider': image['id'], 'image_model': 'second'})
    assert options['analyzer_model'] == options['image_model'] == 'second'
    with patch.object(professional_jobs.threading.Thread, 'start'), patch.object(spu_jobs.threading.Thread, 'start'):
        assert professional_jobs.submit_professional_generation({'base64': 'aGVsbG8=', 'prompts': ['x'], 'provider': image['id'], 'image_model': 'second'})['job_id']
        assert spu_jobs.submit_spu_generation({'base64': 'aGVsbG8=', 'prompts': ['x'], 'provider': image['id'], 'image_model': 'second'})['job_id']
        r = client.post('/api/generate', json={'mode': 'free', 'prompts': ['x'], 'provider': image['id'], 'image_model': 'invalid'})
        assert r.status_code == 400


def test_all_models_can_be_disabled_without_losing_catalog(registry):
    client, _ = registry
    profile = entry()
    profile['models'] = ['test-model', 'second']; profile['enabled_models'] = []
    assert client.post('/api/settings', json={'custom_providers': [profile]}).status_code == 200
    p = custom.get_provider(profile['id'])
    assert p['models'] == ['test-model', 'second'] and p['enabled_models'] == []
    with pytest.raises(custom.ModelSelectionError): custom.selected_model(p)


def test_selected_image_model_reaches_background_jobs(registry):
    client, _ = registry
    profile = entry('image', 'images', 'custom_1234567890123457')
    profile['models'] = ['test-model', 'second']; profile['enabled_models'] = profile['models'][:]
    assert client.post('/api/settings', json={'custom_providers': [profile]}).status_code == 200
    payload = {'base64': 'aGVsbG8=', 'prompts': ['x'], 'provider': profile['id'], 'image_model': 'second'}
    with patch('threading.Thread') as thread:
        professional_jobs.submit_professional_generation(payload)
        assert thread.call_args.kwargs['args'][7]['model'] == 'second'
        spu_jobs.submit_spu_generation(payload)
        assert thread.call_args.kwargs['args'][9]['model'] == 'second'
        response = client.post('/api/generate', json={**payload, 'mode': 'free'})
        assert response.status_code == 200
        assert thread.call_args.kwargs['args'][7]['model'] == 'second'


def test_translation_uses_selected_analysis_model(registry):
    client, _ = registry
    profile = entry(); profile['models'] = ['test-model', 'second']; profile['enabled_models'] = profile['models'][:]
    assert client.post('/api/settings', json={'custom_providers': [profile]}).status_code == 200
    options = image_translation.normalize_options({'analyzer': profile['id'], 'analyzer_model': 'second'})
    with patch.object(image_translation, 'post_text', return_value='{"lines": []}') as call:
        assert image_translation.analyze_image('data:image/png;base64,aGVsbG8=', options) == []
    assert call.call_args.args[2] == 'second'


def test_saved_key_cannot_move_to_another_origin_without_explicit_key(registry):
    client, path = registry
    profile = entry()
    assert client.post('/api/settings', json={'custom_providers': [profile]}).status_code == 200
    edit = next(p for p in client.get('/api/settings').get_json()['custom_providers'] if p['id'] == profile['id'])
    edit['base_url'] = 'https://other.example/v1'
    before = path.read_bytes()
    response = client.post('/api/settings', json={'custom_providers': [edit]})
    assert response.status_code == 400
    assert path.read_bytes() == before
    edit['api_key'] = 'new-key'
    assert client.post('/api/settings', json={'custom_providers': [edit]}).status_code == 200
    assert custom.get_provider(profile['id'])['api_key'] == 'new-key'


def test_saved_key_can_be_retained_when_changing_path_on_same_origin(registry):
    client, _ = registry
    profile = entry()
    assert client.post('/api/settings', json={'custom_providers': [profile]}).status_code == 200
    edit = next(p for p in client.get('/api/settings').get_json()['custom_providers'] if p['id'] == profile['id'])
    edit['base_url'] = 'https://example.test/another-path'
    assert client.post('/api/settings', json={'custom_providers': [edit]}).status_code == 200
    assert custom.get_provider(profile['id'])['api_key'] == 'secret-value'


def test_missing_and_bom_settings_return_all_four_default_presets(tmp_path, monkeypatch):
    missing_path = tmp_path / 'does_not_exist.json'
    monkeypatch.setattr(config, 'SETTINGS_PATH', str(missing_path))
    monkeypatch.setattr(app_module, 'SETTINGS_PATH', str(missing_path))
    app_module.app.config['TESTING'] = True
    client = app_module.app.test_client()

    expected_ids = [custom.DEEPSEEK_ID, custom.YOUKOU_ID, custom.SYNVOW_ID, custom.JINBEIBEI_ID]
    loaded = custom.load_providers()
    assert [p['id'] for p in loaded] == expected_ids
    assert all(p['api_key'] == '' for p in loaded)

    resp_providers = client.get('/api/settings').get_json()['custom_providers']
    assert [p['id'] for p in resp_providers] == expected_ids
    assert all(p['has_key'] is False and 'api_key' not in p for p in resp_providers)

    bom_path = tmp_path / 'bom_settings.json'
    bom_payload = {
        'custom_providers': [
            {**custom.DEEPSEEK_DEFAULT, 'api_key': 'bom-test-key'},
        ]
    }
    bom_path.write_bytes(b'\xef\xbb\xbf' + json.dumps(bom_payload, ensure_ascii=False).encode('utf-8'))
    monkeypatch.setattr(config, 'SETTINGS_PATH', str(bom_path))
    monkeypatch.setattr(app_module, 'SETTINGS_PATH', str(bom_path))

    bom_loaded = custom.load_providers()
    assert [p['id'] for p in bom_loaded] == expected_ids
    assert bom_loaded[0]['api_key'] == 'bom-test-key'
    assert all(p['api_key'] == '' for p in bom_loaded[1:])
    bom_resp = client.get('/api/settings').get_json()['custom_providers']
    assert [p['id'] for p in bom_resp] == expected_ids
    assert bom_resp[0]['has_key'] is True

