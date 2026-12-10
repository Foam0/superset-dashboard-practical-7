#!/usr/bin/env python3
"""Создание и проверка дашборда команды 27 через REST API Superset."""

import argparse
import getpass
import json
import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
PREFIX = 'user27'
TITLE = 'user27 — NYC Taxi: обзор поездок'
SLUG = 'user27-nyc-taxi'


def metric(label, sql):
    return {'expressionType': 'SQL', 'sqlExpression': sql,
            'label': label, 'hasCustomLabel': True,
            'optionName': 'metric_' + str(sum(map(ord, label)))}


TRIPS = metric('Поездки', 'COUNT(*)')
REVENUE = metric('Выручка', 'SUM(revenue)')
DISTANCE = metric('Средняя дистанция', 'ROUND(AVG(trip_distance), 6)')


class Client:
    def __init__(self, base, username, password):
        self.base = base.rstrip('/')
        self.session = requests.Session()
        result = self.call('POST', '/api/v1/security/login',
                           json={'username': username, 'password': password,
                                 'provider': 'db', 'refresh': True})
        token = result['access_token']
        self.session.headers['Authorization'] = 'Bearer ' + token
        csrf = self.call('GET', '/api/v1/security/csrf_token/')['result']
        self.session.headers['X-CSRFToken'] = csrf
        self.session.headers['Referer'] = self.base + '/'
        # Model API Superset 6 использует также Flask-session. Обычный вход
        # с теми же данными и CSRF связывает REST-запросы с владельцем.
        login = self.session.post(self.base + '/login/', data={
            'username': username, 'password': password, 'csrf_token': csrf}, timeout=60)
        login.raise_for_status()
        self.user = self.call('GET', '/api/v1/me/')['result']

    def call(self, method, path, **kwargs):
        response = self.session.request(method, self.base + path, timeout=60, **kwargs)
        if not response.ok:
            raise RuntimeError(f'{method} {path}: HTTP {response.status_code}; {response.text[:400]}')
        if not response.content:
            return {}
        return response.json()

    def find(self, resource, column, value):
        # Значения задаются константами проекта, а не произвольным вводом.
        value = value.replace('\\', '\\\\').replace("'", "\\'")
        query = f"(filters:!((col:{column},opr:eq,value:'{value}')),page_size:100)"
        rows = self.call('GET', f'/api/v1/{resource}/', params={'q': query})['result']
        if len(rows) > 1:
            raise RuntimeError(f'Несколько объектов {resource} с одним именем; нужна ручная проверка')
        return rows[0] if rows else None

    def assert_owned(self, resource, identifier):
        item = self.call('GET', f'/api/v1/{resource}/{identifier}')['result']
        owners = item.get('owners') or []
        owner_ids = {owner['id'] if isinstance(owner, dict) else owner for owner in owners}
        if self.user['id'] not in owner_ids:
            raise RuntimeError(f'{resource}/{identifier} принадлежит другой учётной записи; изменение остановлено')

    def upsert(self, resource, name_column, name, payload):
        item = self.find(resource, name_column, name)
        if item:
            self.assert_owned(resource, item['id'])
            update = dict(payload)
            if resource == 'dataset' and 'database' in update:
                update['database_id'] = update.pop('database')
            self.call('PUT', f'/api/v1/{resource}/{item["id"]}', json=update)
            return item['id']
        response = self.call('POST', f'/api/v1/{resource}/', json=payload)
        return response['id']


def chart_definitions(dataset):
    common = {'datasource': f'{dataset}__table', 'time_range': 'No filter',
              'adhoc_filters': [], 'row_limit': 10000,
              'color_scheme': 'supersetColors', 'show_legend': True}
    definitions = [
        ('Поездки', 'big_number_total', {'metric': TRIPS, 'y_axis_format': ',d', 'header_font_size': 0.35, 'subheader_font_size': 0.12, 'subheader': 'Все исходные строки'}, [], [TRIPS]),
        ('Выручка', 'big_number_total', {'metric': REVENUE, 'y_axis_format': ',.2f', 'header_font_size': 0.35, 'subheader_font_size': 0.12, 'subheader': 'По всем поездкам'}, [], [REVENUE]),
        ('Средняя дистанция', 'big_number_total', {'metric': DISTANCE, 'y_axis_format': '.6f', 'header_font_size': 0.35, 'subheader_font_size': 0.12, 'subheader': 'Среднее по всем поездкам'}, [], [DISTANCE]),
        ('Выручка по районам', 'echarts_timeseries_bar', {'x_axis': 'borough', 'metrics': [REVENUE], 'groupby': [], 'orientation': 'horizontal', 'show_value': True, 'y_axis_format': '.3s', 'x_axis_title': '', 'y_axis_title': 'Выручка'}, ['borough'], [REVENUE]),
        ('Поездки по поставщикам', 'pie', {'groupby': ['vendor_id'], 'metric': TRIPS, 'show_labels': True, 'label_type': 'key_percent', 'number_format': ',d', 'donut': True, 'innerRadius': 55, 'outerRadius': 70}, ['vendor_id'], [TRIPS]),
        ('Дневная витрина', 'table', {'query_mode': 'aggregate', 'groupby': ['pickup_day'], 'metrics': [TRIPS, REVENUE, DISTANCE], 'all_columns': [], 'page_length': 10, 'include_time': False, 'table_timestamp_format': '%Y-%m-%d', 'order_desc': False, 'show_cell_bars': False, 'column_config': {'Поездки': {'d3NumberFormat': ',d'}, 'Выручка': {'d3NumberFormat': ',.2f'}, 'Средняя дистанция': {'d3NumberFormat': '.6f'}}}, ['pickup_day'], [TRIPS, REVENUE, DISTANCE]),
    ]
    for title, viz, options, columns, metrics in definitions:
        params = dict(common, viz_type=viz, **options)
        yield {'title': PREFIX + ' — ' + title, 'viz': viz, 'params': params,
               'query': {'columns': columns, 'metrics': metrics,
                         'filters': [], 'extras': {'having': '', 'where': ''},
                         'time_range': 'No filter', 'row_limit': 10000,
                         'orderby': [['pickup_day', True]] if viz == 'table' else [[metrics[0], False]], 'order_desc': viz != 'table',
                         'is_timeseries': False}}


def query_context(dataset, definition, vendor=None):
    query = dict(definition['query'])
    if vendor is not None:
        query['filters'] = [{'col': 'vendor_id', 'op': 'IN', 'val': [vendor]}]
    return {'datasource': {'id': dataset, 'type': 'table'}, 'force': True,
            'queries': [query], 'form_data': definition['params'],
            'result_format': 'json', 'result_type': 'full'}


def layout(charts):
    positions = {
        'DASHBOARD_VERSION_KEY': 'v2',
        'ROOT_ID': {'id': 'ROOT_ID', 'type': 'ROOT', 'children': ['GRID_ID']},
        'GRID_ID': {'id': 'GRID_ID', 'type': 'GRID', 'children': ['ROW_KPI', 'ROW_GRAPH', 'ROW_TABLE', 'ROW_NOTE'], 'parents': ['ROOT_ID']},
        'HEADER_ID': {'id': 'HEADER_ID', 'type': 'HEADER', 'meta': {'text': TITLE}},
    }
    for row_id, indices, width, height in (
            ('ROW_KPI', [0, 1, 2], 4, 25),
            ('ROW_GRAPH', [3, 4], 6, 55),
            ('ROW_TABLE', [5], 12, 45)):
        children = []
        for index in indices:
            item = charts[index]; key = f'CHART-{item["id"]}'
            children.append(key)
            positions[key] = {'id': key, 'type': 'CHART', 'children': [],
                'parents': ['ROOT_ID', 'GRID_ID', row_id],
                'meta': {'chartId': item['id'], 'sliceName': item['title'],
                         'width': width, 'height': height}}
        positions[row_id] = {'id': row_id, 'type': 'ROW', 'children': children,
                             'parents': ['ROOT_ID', 'GRID_ID'],
                             'meta': {'background': 'BACKGROUND_TRANSPARENT'}}
    positions['ROW_NOTE'] = {'id': 'ROW_NOTE', 'type': 'ROW', 'children': ['NOTE_DATA'], 'parents': ['ROOT_ID', 'GRID_ID'], 'meta': {'background': 'BACKGROUND_TRANSPARENT'}}
    positions['NOTE_DATA'] = {'id': 'NOTE_DATA', 'type': 'MARKDOWN', 'children': [], 'parents': ['ROOT_ID', 'GRID_ID', 'ROW_NOTE'], 'meta': {'width': 12, 'height': 24, 'code': '### Источник и качество данных\nДанные семинаров и ДЗ6: `idp.team27.team27_taxi`, 100 000 поездок. Районы — справочник `public.taxi_zones`.\n\nПоказаны все исходные строки. В CSV есть 13 строк с датами вне января 2024 года и отрицательные суммы. Они сохранены. Выручка учитывает знак amount_cents; дневная таблица включает все шесть дат.'}}
    return positions


def compare_charts(checks, baseline):
    def decimal(value):
        return Decimal(str(value))

    def day(value):
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / 1000, timezone.utc).date().isoformat()
        return str(value)[:10]

    totals = baseline['totals']
    assert decimal(checks[0]['data'][0]['Поездки']) == decimal(totals['trips'])
    assert decimal(checks[1]['data'][0]['Выручка']) == decimal(totals['revenue'])
    assert decimal(checks[2]['data'][0]['Средняя дистанция']) == decimal(totals['average_distance'])
    expected_boroughs = {row['borough']: decimal(row['revenue']) for row in baseline['boroughs']}
    actual_boroughs = {row['borough']: decimal(row['Выручка']) for row in checks[3]['data']}
    assert actual_boroughs == expected_boroughs, 'Расхождение выручки по районам'
    expected_vendors = {str(row['vendor_id']): decimal(row['trips']) for row in baseline['vendors']}
    actual_vendors = {str(row['vendor_id']): decimal(row['Поездки']) for row in checks[4]['data']}
    assert actual_vendors == expected_vendors, 'Расхождение поездок по поставщикам'
    expected_daily = {row['pickup_day']: (decimal(row['trips']), decimal(row['revenue']), decimal(row['average_distance'])) for row in baseline['daily']}
    actual_daily = {day(row['pickup_day']): (decimal(row['Поездки']), decimal(row['Выручка']), decimal(row['Средняя дистанция'])) for row in checks[5]['data']}
    assert actual_daily == expected_daily, 'Расхождение дневной витрины'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default=os.environ.get('SUPERSET_URL', 'http://127.0.0.1:18089'))
    parser.add_argument('--database-id', type=int, default=os.environ.get('SUPERSET_DATABASE_ID'))
    parser.add_argument('--credentials', type=Path, help='Приватный JSON с username/password; не добавлять в Git')
    parser.add_argument('--out', type=Path, default=ROOT / 'results/dashboard.json')
    args = parser.parse_args()
    previous = json.loads(args.out.read_text()) if args.out.exists() else None
    baseline = json.loads((ROOT / 'results/sql-baseline.json').read_text())
    if baseline.get('status') != 'PASS':
        raise RuntimeError('Сначала выполните scripts/check_data.sh на учебном сервере')
    credentials = json.loads(args.credentials.read_text()) if args.credentials else {}
    username = credentials.get('username') or os.environ.get('SUPERSET_USERNAME') or input('Superset username: ')
    password = credentials.get('password') or os.environ.get('SUPERSET_PASSWORD') or getpass.getpass('Superset password: ')
    client = Client(args.url, username, password)

    database_id = args.database_id
    if database_id is None:
        databases = client.call('GET', '/api/v1/database/', params={'q': '(page_size:100)'})['result']
        candidates = [d for d in databases if any(name in d['database_name'].lower() for name in ('cloudberry', 'greenplum', 'idp'))]
        if len(candidates) != 1 and len(databases) == 1:
            candidates = databases
        if len(candidates) != 1:
            raise RuntimeError('Укажите --database-id для подключения к учебной idp; новые подключения не создаются')
        database_id = candidates[0]['id']

    dataset = client.upsert('dataset', 'table_name', 'user27_taxi', {
        'database': database_id, 'schema': 'team27', 'table_name': 'user27_taxi',
        'sql': (ROOT / 'sql/dataset.sql').read_text()})
    dashboard = client.upsert('dashboard', 'dashboard_title', TITLE, {
        'dashboard_title': TITLE, 'slug': SLUG, 'published': True})
    charts = []
    checks = []
    for definition in chart_definitions(dataset):
        context = query_context(dataset, definition)
        identifier = client.upsert('chart', 'slice_name', definition['title'], {
            'slice_name': definition['title'], 'viz_type': definition['viz'],
            'params': json.dumps(definition['params'], ensure_ascii=False),
            'query_context': json.dumps(context, ensure_ascii=False),
            'datasource_id': dataset, 'datasource_type': 'table',
            'dashboards': [dashboard]})
        charts.append({'id': identifier, **definition})
        result = client.call('POST', '/api/v1/chart/data', json=context)['result'][0]
        if result.get('error') or result.get('status') == 'failed':
            raise RuntimeError(f'Ошибка запроса {definition["title"]}: {result.get("error")}')
        checks.append({'chart_id': identifier, 'title': definition['title'],
                       'data': result['data'], 'rowcount': result.get('rowcount')})

    # Сверяются все группы и все метрики, а не только общий итог.
    compare_charts(checks, baseline)

    positions = layout(charts)
    client.call('PUT', f'/api/v1/dashboard/{dashboard}', json={
        'dashboard_title': TITLE, 'slug': SLUG, 'published': True,
        'position_json': json.dumps(positions, ensure_ascii=False),
        'json_metadata': json.dumps({'color_scheme': 'supersetColors',
                                     'refresh_frequency': 0, 'expanded_slices': {},
                                     'timed_refresh_immune_slices': [],
                                     'chart_configuration': {}}, ensure_ascii=False)})
    report = {'verified_at_utc': datetime.now(timezone.utc).isoformat(),
              'dashboard_id': dashboard, 'title': TITLE, 'slug': SLUG,
              'dashboard_path': f'/superset/dashboard/{SLUG}/',
              'dataset_id': dataset, 'database_id': database_id,
              'charts': charts, 'checks': checks, 'position_json': positions,
              'status': 'PASS'}
    if previous:
        assert (previous['dataset_id'], previous['dashboard_id'], [c['id'] for c in previous['charts']]) == (dataset, dashboard, [c['id'] for c in charts]), 'Изменились ID при повторном запуске'
        report['repeat_same_ids'] = True
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': 'PASS', 'dashboard': args.url + report['dashboard_path'],
                      'charts': len(charts), 'report': str(args.out)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
