import importlib.util
from pathlib import Path
from unittest.mock import Mock, patch
import numpy as np
import pytest

# Column order recorded in the 2024 MLP, independent of the API implementation.
TRAINING_COLUMNS = (
    'Store', 'Dept', 'isHoliday', 'Size', 'Temperature', 'MarkDown1', 'MarkDown2',
    'MarkDown4', 'MarkDown5', 'Type_A', 'Type_B', 'Type_C', 'Day', 'Month',
)


@pytest.fixture
def api():
    path = Path(__file__).resolve().parents[1] / 'flask_model_server.py'
    spec = importlib.util.spec_from_file_location('sales_server', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.model = Mock(feature_names_in_=np.array(TRAINING_COLUMNS),
                        predict=Mock(return_value=np.array([123.8])))
    module.app.config.update(TESTING=True, MAIL_SUPPRESS_SEND=True)
    return module, module.app.test_client()


def features():
    return dict(Store=23, Dept=7, Temperature=61.5, MarkDown1=35, MarkDown2=150,
                MarkDown4=850, MarkDown5=7, Size=132456, Type_A=0, Type_B=1,
                Type_C=0, Month=11, Day=25, isHoliday=1)


@pytest.mark.parametrize('columns', [TRAINING_COLUMNS, TRAINING_COLUMNS[::-1]])
def test_valid_prediction_preserves_feature_order(api, columns):
    module, client = api
    module.model.feature_names_in_ = np.array(columns)
    response = client.post('/predict', json=features())
    assert response.status_code == 200
    assert response.json == {'prediction': 123}
    row = module.model.predict.call_args.args[0]
    assert tuple(row.columns) == columns
    assert row.to_dict('records') == [features()]


@pytest.mark.parametrize('columns', [
    None, TRAINING_COLUMNS[:-1], TRAINING_COLUMNS + ('CPI',),
    TRAINING_COLUMNS[:-1] + ('Day',), TRAINING_COLUMNS[:-1] + ('Week',),
])
def test_incompatible_estimator_never_predicts(api, columns):
    module, client = api
    module.model.feature_names_in_ = columns
    assert client.post('/predict', json=features()).status_code == 503
    module.model.predict.assert_not_called()


def test_changed_model_file_is_rejected_before_loading(api, tmp_path, monkeypatch):
    module, client = api
    bad_model = tmp_path / 'changed.pkl'
    bad_model.write_bytes(b'not the original estimator')
    monkeypatch.setattr(module, 'model_path', bad_model)
    module.model = None
    with patch.object(module.joblib, 'load') as load:
        assert client.post('/predict', json=features()).status_code == 503
        load.assert_not_called()


@pytest.mark.parametrize('payload', [
    {}, [], {'Store': 1}, dict(features(), Type_A=1), dict(features(), isHoliday=2),
    dict(features(), Month=13), dict(features(), Temperature='nan'), dict(features(), Extra=0),
])
def test_invalid_prediction_returns_400_without_model_call(api, payload):
    module, client = api
    response = client.post('/predict', json=payload)
    assert response.status_code == 400
    assert 'error' in response.json
    module.model.predict.assert_not_called()


def test_inventory_is_independent_of_working_directory(api,tmp_path,monkeypatch):
    _,client=api
    monkeypatch.chdir(tmp_path)
    response=client.get('/get_data?store_number=1&dept_number=1')
    assert response.status_code==200
    assert isinstance(response.json,list)
    assert response.json and response.json[0]['Store']=='1'

def test_missing_inventory_selection_returns_400(api):
    _,client=api
    assert client.get('/get_data').status_code==400

@pytest.mark.parametrize('query', [
    'store_number=1.5&dept_number=1',
    'store_number=0&dept_number=1',
    'store_number=46&dept_number=1',
    'store_number=1&dept_number=abc',
    'store_number=1&dept_number=100',
])
def test_invalid_inventory_selection_returns_400(api, query):
    _, client = api
    response = client.get('/get_data?' + query)
    assert response.status_code == 400
    assert 'error' in response.json

def test_inventory_values_are_finite_numbers(api):
    _, client = api
    response = client.get('/get_data?store_number=1&dept_number=1')
    assert response.status_code == 200
    assert response.json
    assert all(isinstance(row['Last_Known_Inventory'], (int, float)) for row in response.json)

@pytest.mark.parametrize('contents', [
    'Store,Dept,Date,IsHoliday,Last_Known_Inventory\n1,1,2024-01-01,False,not-a-number\n',
    'Store,Dept,Date\n1,1,2024-01-01\n',
    'Store,Dept,Date,IsHoliday,Last_Known_Inventory\n1,1,2024-01-01,False,10,extra\n',
    'Store,Dept,Date,IsHoliday,Last_Known_Inventory\n1,1,"unterminated,False,10\n',
])
def test_malformed_inventory_csv_returns_controlled_error(api, tmp_path, monkeypatch, contents):
    module, client = api
    csv_path = tmp_path / 'inventory.csv'
    csv_path.write_text(contents, encoding='utf-8')
    monkeypatch.setattr(module, 'inventory_csv_path', csv_path)
    response = client.get('/get_data?store_number=1&dept_number=1')
    assert response.status_code == 503
    assert response.json == {'error': 'Sales data unavailable'}

def test_missing_inventory_csv_returns_controlled_error(api, tmp_path, monkeypatch):
    module, client = api
    monkeypatch.setattr(module, 'inventory_csv_path', tmp_path / 'missing.csv')
    response = client.get('/get_data?store_number=1&dept_number=1')
    assert response.status_code == 503
    assert response.json == {'error': 'Sales data unavailable'}

@pytest.mark.parametrize('path, content_type', [
    ('/', 'text/html'), ('/script.js', 'text/javascript'), ('/style.css', 'text/css')
])
def test_browser_assets_are_served_by_flask(api, path, content_type):
    _, client = api
    response = client.get(path)
    assert response.status_code == 200
    assert content_type in response.content_type

@pytest.mark.parametrize('path', ['/trained_model2.pkl', '/test_with_last_known_inventory.csv', '/.env'])
def test_private_project_files_are_not_served(api, path):
    _, client = api
    assert client.get(path).status_code == 404

@pytest.mark.parametrize('payload',[{},[],{'email':'reviewer@example.com','inventoryData':None},{'email':'reviewer@example.com','inventoryData':[{}]}])
def test_malformed_email_payload_is_rejected_without_sending(api,payload):
    module,client=api
    with patch.object(module.mail,'send') as send:
        assert client.post('/send-email',json=payload).status_code==400
        send.assert_not_called()


def configure_email(module, enabled):
    module.app.config.update(
        SMTP_ENABLED=enabled,
        MAIL_USERNAME='operator@example.com',
        MAIL_PASSWORD='test-value',
        MAIL_DEFAULT_SENDER='operator@example.com',
    )


def test_email_requires_explicit_opt_in(api):
    module, client = api
    configure_email(module, enabled=False)
    with patch.object(module.mail, 'send') as send:
        response = client.post('/send-email', json={'email': 'reader@example.com', 'inventoryData': []})
        assert response.status_code == 503
        send.assert_not_called()


def test_same_origin_email_remains_available_when_enabled(api):
    module, client = api
    configure_email(module, enabled=True)
    with patch.object(module.mail, 'send') as send:
        response = client.post(
            '/send-email', base_url='http://127.0.0.1:5000',
            headers={'Origin': 'http://127.0.0.1:5000'},
            json={'email': 'reader@example.com', 'inventoryData': []},
        )
        assert response.status_code == 200
        assert 'Access-Control-Allow-Origin' not in response.headers
        send.assert_called_once()
        assert send.call_args.args[0].recipients == ['reader@example.com']


def test_browser_post_origin_must_match_the_local_app(api):
    module, client = api
    response = client.post('/predict', json=features(), headers={'Origin': 'http://localhost:4000'})
    assert response.status_code == 403
    assert 'Access-Control-Allow-Origin' not in response.headers
    module.model.predict.assert_not_called()


def test_only_loopback_hostnames_are_accepted(api):
    _, client = api
    assert client.get('/', base_url='http://localhost:5000').status_code == 200
    assert client.get('/', base_url='http://invalid.example').status_code == 400


def test_json_request_size_is_bounded(api):
    module, client = api
    response = client.post('/predict', json={'extra': ' ' * 65536})
    assert response.status_code == 413
    module.model.predict.assert_not_called()


def test_missing_previous_sale_is_not_a_server_error(api):
    _, client = api
    response = client.get('/get_data?store_number=5&dept_number=99')
    assert response.status_code == 200
    assert response.json == []


@pytest.mark.parametrize('amount', [0, -12.75])
def test_blank_rows_do_not_hide_recorded_sales(api, tmp_path, monkeypatch, amount):
    module, client = api
    path = tmp_path / 'sales.csv'
    path.write_text(
        'Store,Dept,Date,IsHoliday,Last_Known_Inventory\n'
        '1,1,2024-01-01,False,  \n'
        f'1,1,2024-01-08,False,{amount}\n', encoding='utf-8'
    )
    monkeypatch.setattr(module, 'inventory_csv_path', path)
    response = client.get('/get_data?store_number=1&dept_number=1')
    assert response.status_code == 200
    assert [row['Last_Known_Inventory'] for row in response.json] == [amount]


def test_email_reports_previous_sale_once_without_forecast_dates(api):
    module, client = api
    configure_email(module, enabled=True)
    item = {'store': '1', 'dept': '1', 'inventory': 27390.81, 'isHoliday': 'False'}
    with patch.object(module.mail, 'send') as send:
        response = client.post('/send-email', json={
            'email': 'reader@example.com',
            'inventoryData': [dict(item, date=d) for d in ['2012-11-02', '2012-11-09']],
        })
        assert response.status_code == 200
        message = send.call_args.args[0]
        assert 'inventory' not in (message.subject + message.body).lower()
        assert '2012-' not in message.body
        assert message.body.count('$27,390.81') == 1
