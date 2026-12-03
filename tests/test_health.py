from datetime import date
import sqlite3

from openpyxl import load_workbook

from backend.data.sources import SimulationPolicy, TrainingAPI, TrainingExcel, DataSourceError
from backend.engines.health import CHECKS, HealthCheck, date_window, filters_match
from backend.exports.health import export_health
from backend.persistence import LocalStore
from training_data.generate import generate


def test_date_presets_and_filter_precedence():
    today = date(2026, 11, 26)
    assert date_window('last_week', today) == (date(2026, 11, 16), date(2026, 11, 22))
    assert date_window('last_month', today) == (date(2026, 10, 1), date(2026, 10, 31))
    assert date_window('last_3_months', today) == (date(2026, 8, 1), date(2026, 10, 31))
    assert date_window('since_previous', today, previous_end='2026-11-20') == (date(2026, 11, 21), today)
    account = {'name': 'Alpha', 'account_type': 'Prospect', 'billing_city': 'Exampletown'}
    filters = [{'field': 'name', 'condition': 'equals', 'value': 'Alpha'},
               {'field': 'account_type', 'condition': 'equals', 'value': 'Live', 'operator': 'AND'},
               {'field': 'billing_city', 'condition': 'equals', 'value': 'Exampletown', 'operator': 'OR'}]
    assert filters_match(account, filters)
    filters[-1]['value'] = 'Elsewhere'
    assert not filters_match(account, filters)


def test_health_scenarios_registry_and_exports(tmp_path):
    generate(tmp_path)
    source = TrainingAPI(tmp_path / 'training.db')
    engine = HealthCheck(source, tmp_path / 'fictional_npi_registry.json', date(2026, 11, 26))
    result = engine.run({'preset': 'custom', 'start': '2026-01-01', 'end': '2026-11-26',
                         'filters': [{'field': 'id', 'condition': 'starts with', 'value': 'ACC000000003'}]})
    by_id = {item['account']['id']: item for item in result['accounts'] if int(item['account']['id'][3:]) >= 3001}
    assert len(by_id) == 500
    assert all(len(item['checks']) == 14 for item in by_id.values())
    assert set(check['name'] for check in result['accounts'][0]['checks']) == set(CHECKS)
    assert all(not item['flagged'] for number, item in enumerate(by_id.values()) if number % 10 == 0)
    assert all(item['flagged'] for number, item in enumerate(by_id.values()) if number % 10 != 0)
    assert any(item['name'] == 'Reported NPI Number' and item['status'] == 'Flagged'
               for row in result['accounts'] for item in row['checks'])
    csv_path = tmp_path / 'health.csv'
    assert export_health(csv_path, result, True) == result['summary']['flagged']
    assert len(csv_path.read_text(encoding='utf-8-sig').splitlines()) == result['summary']['flagged'] + 1
    xlsx_path = tmp_path / 'health.xlsx'
    assert export_health(xlsx_path, result) == result['summary']['pulled']
    workbook = load_workbook(xlsx_path)
    assert workbook.sheetnames == ['Summary', 'Accounts', 'Findings']
    assert len(workbook['Summary']._charts) == 1
    assert workbook['Findings'].max_row == result['summary']['pulled'] * 14 + 1
    workbook.close()


def test_mandatory_exclusion_data_failure(tmp_path):
    generate(tmp_path)
    source = TrainingAPI(tmp_path / 'training.db', SimulationPolicy(denied_objects=frozenset({'User'})))
    engine = HealthCheck(source, tmp_path / 'fictional_npi_registry.json', date(2026, 11, 26))
    try:
        engine.run({'preset': 'last_month'})
    except DataSourceError as error:
        assert 'permission denied' in str(error).lower()
    else:
        assert False, 'Missing mandatory exclusion data must stop the run'


def test_health_api_excel_parity_and_registry_uncertainty(tmp_path):
    generate(tmp_path)
    request = {'preset': 'custom', 'start': '2026-11-20', 'end': '2026-11-25'}
    registry = tmp_path / 'fictional_npi_registry.json'
    api = HealthCheck(TrainingAPI(tmp_path / 'training.db'), registry, date(2026, 11, 26)).run(request)
    excel = HealthCheck(TrainingExcel(tmp_path / 'Salesforce_Objects_Training.xlsx', tmp_path / 'cache'),
                        registry, date(2026, 11, 26)).run(request)
    assert api == excel
    assert api['summary']['pulled'] > 0
    assert all(len(item['checks']) == 14 for item in api['accounts'])

    import json
    entries = json.loads(registry.read_text(encoding='utf-8'))
    chosen = next(item for item in api['accounts'] if item['account'].get('reported_npi'))
    npi = chosen['account']['reported_npi']
    entries[npi] = {'account_id': 'ACC000000009999', 'name': 'Different Fictional Clinic'}
    registry.write_text(json.dumps(entries), encoding='utf-8')
    mismatched = HealthCheck(TrainingAPI(tmp_path / 'training.db'), registry, date(2026, 11, 26)).run(request)
    row = next(item for item in mismatched['accounts'] if item['account']['id'] == chosen['account']['id'])
    assert row['checks'][13]['status'] == 'Flagged'
    del entries[npi]
    registry.write_text(json.dumps(entries), encoding='utf-8')
    unavailable = HealthCheck(TrainingAPI(tmp_path / 'training.db'), registry, date(2026, 11, 26)).run(request)
    row = next(item for item in unavailable['accounts'] if item['account']['id'] == chosen['account']['id'])
    assert row['checks'][13]['status'] == 'Not checked'


def test_health_history_and_reviews(tmp_path):
    store = LocalStore(tmp_path / 'reviews.db')
    result = {'start': '2026-11-01', 'end': '2026-11-20', 'completed': True,
              'summary': {'pulled': 1, 'flagged': 1}, 'accounts': []}
    run_id = store.save_health_run(result, 'api')
    assert store.health_run(run_id) == result
    assert store.previous_health_end() == '2026-11-20'
    assert store.health_history()[0]['summary']['flagged'] == 1
    assert store.save_health_review('ACC000000003001', True, 'Verify street')['reviewed']
    assert store.get_health_review('ACC000000003001')['notes'] == 'Verify street'
    assert len(store.get_health_review('ACC000000003001')['history']) == 1


def test_mandatory_exclusions_do_not_exclude_by_creator(tmp_path):
    generate(tmp_path)
    database = tmp_path / 'training.db'
    ids = [f'ACC{number:012d}' for number in range(3001, 3005)]
    with sqlite3.connect(database) as connection:
        records = [connection.execute('SELECT owner_id, created_by_id FROM Account WHERE id = ?', (aid,)).fetchone()
                   for aid in ids]
        connection.execute('UPDATE Account SET name = ? WHERE id = ?', ('Test Account Example', ids[0]))
        connection.execute('UPDATE User SET role = ? WHERE id = ?', ('System Admin', records[1][0]))
        archived = connection.execute('SELECT id FROM RecordType WHERE name = ?', ('Archived',)).fetchone()[0]
        connection.execute('UPDATE Account SET record_type_id = ? WHERE id = ?', (archived, ids[2]))
        connection.execute('UPDATE User SET role = ? WHERE id = ?', ('System Admin', records[3][1]))
    filters = [{'field': 'id', 'condition': 'equals', 'value': aid, 'operator': 'OR'} for aid in ids]
    result = HealthCheck(TrainingAPI(database), tmp_path / 'fictional_npi_registry.json',
                         date(2026, 11, 26)).run({'preset': 'custom', 'start': '2026-01-01',
                                                   'end': '2026-11-26', 'filters': filters})
    assert [item['account']['id'] for item in result['accounts']] == [ids[3]]


def test_owner_signoff_and_unknown_opportunity_access(tmp_path):
    generate(tmp_path)
    database = tmp_path / 'training.db'
    ids = [f'ACC{number:012d}' for number in range(3001, 3004)]
    with sqlite3.connect(database) as connection:
        connection.execute('UPDATE Account SET account_type = ? WHERE id = ?', ('Live', ids[0]))
        connection.execute('UPDATE Account SET account_type = ? WHERE id IN (?, ?)', ('Prospect', ids[1], ids[2]))
        connection.execute('INSERT INTO Opportunity VALUES (?, ?, ?, ?, ?)',
                           ('OPP999999999999', ids[1], 'Fictional Open Opportunity', 'Open', '1000'))
    request = {'preset': 'custom', 'start': '2026-01-01', 'end': '2026-11-26',
               'filters': [{'field': 'id', 'condition': 'equals', 'value': aid, 'operator': 'OR'} for aid in ids]}
    registry = tmp_path / 'fictional_npi_registry.json'
    result = HealthCheck(TrainingAPI(database), registry, date(2026, 11, 26)).run(request)
    rows = {item['account']['id']: item for item in result['accounts']}
    assert rows[ids[0]]['signoff'] == 'Needs owner sign-off before editing'
    assert rows[ids[1]]['signoff'] == 'Needs owner sign-off before editing'
    assert rows[ids[2]]['signoff'] == 'No'
    assert rows[ids[2]]['checks'][9]['status'] == 'Flagged'
    denied = TrainingAPI(database, SimulationPolicy(denied_objects=frozenset({'Opportunity'})))
    unknown = HealthCheck(denied, registry, date(2026, 11, 26)).run(request)
    prospect = next(item for item in unknown['accounts'] if item['account']['id'] == ids[2])
    assert prospect['signoff'] == 'Unknown'
    assert prospect['checks'][9]['status'] == 'Not checked'
