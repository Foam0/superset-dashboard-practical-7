#!/usr/bin/env python3
"""Настройка только собственного экземпляра Superset команды 27."""

import argparse
import csv
import json
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / '.runtime'


def prepare():
    os.umask(0o077)
    STATE.mkdir(mode=0o700, exist_ok=True)
    STATE.chmod(0o700)
    if not (STATE / 'secret.key').exists():
        (STATE / 'secret.key').write_text(secrets.token_urlsafe(64))
    if not (STATE / 'credentials.json').exists():
        (STATE / 'credentials.json').write_text(json.dumps({
            'username': 'user27', 'password': secrets.token_urlsafe(32)}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--grant-view', action='store_true')
    args = parser.parse_args()
    prepare()
    if args.prepare_only:
        print('Private runtime prepared')
        return

    # Конфигурация задаётся явно: общая установка на :8088 не используется.
    os.environ['SUPERSET_CONFIG_PATH'] = str(ROOT / 'superset_config.py')
    os.environ['SUPERSET_HOME'] = str(STATE)
    from sqlalchemy.engine.url import URL
    from superset.app import create_app
    from superset.extensions import appbuilder, db

    app = create_app()
    with app.app_context():
        from superset.models.core import Database
        from superset.connectors.sqla.models import SqlaTable

        if app.config['SQLALCHEMY_DATABASE_URI'] != 'sqlite:///' + str(STATE / 'metadata.db'):
            raise RuntimeError('Unexpected metadata DB; refusing changes')
        sm = appbuilder.sm
        if args.grant_view:
            dataset = db.session.query(SqlaTable).filter_by(table_name='user27_taxi', schema='team27').one()
            role = sm.find_role('Public')
            permission = sm.add_permission_view_menu('datasource_access', dataset.get_perm())
            sm.add_permission_role(role, permission)
            db.session.commit()
            print('Read-only dashboard access configured inside SSH boundary')
            return

        credentials = json.loads((STATE / 'credentials.json').read_text())
        user = sm.find_user(username=credentials['username'])
        if user is None:
            sm.add_user(username=credentials['username'], first_name='Egor',
                        last_name='Golikov', email='eggolikov@edu.hse.ru',
                        role=sm.find_role('Admin'), password=credentials['password'])

        # Читается только собственный .pgpass. Пароль не выводится и не
        # передаётся через аргументы процесса или файлы репозитория.
        with (Path.home() / '.pgpass').open() as stream:
            entries = list(csv.reader(stream, delimiter=':', escapechar='\\'))
        entry = next(row for row in entries if len(row) == 5
                     and row[2] in ('idp', '*') and row[3] == 'team27')
        uri = URL.create('postgresql+psycopg2', username='team27', password=entry[4],
                         host='team-05-nn', port=5432, database='idp').render_as_string(hide_password=False)
        name = 'Cloudberry idp — team27'
        connection = db.session.query(Database).filter_by(database_name=name).one_or_none()
        if connection is None:
            connection = Database(database_name=name)
            db.session.add(connection)
        connection.set_sqlalchemy_uri(uri)
        connection.expose_in_sqllab = False
        connection.allow_ctas = False
        connection.allow_cvas = False
        connection.allow_dml = False
        db.session.commit()
        print('Own instance account and Cloudberry connection ready')


if __name__ == '__main__':
    main()
