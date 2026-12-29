#!/usr/bin/env python3
"""Validate the ready-image deployment Compose model without building."""
import json
import sys

model = json.load(sys.stdin)
services = model['services']
assert set(services) == {'app', 'updater', 'web', 'db', 'mail'}, set(services)
assert model.get('name') == 'mcms', model.get('name')
assert set(model.get('networks', {})) == {'default'}, model.get('networks')

app_image = 'ghcr.io/mirivlad/mcms-app:stable'
web_image = 'ghcr.io/mirivlad/mcms-web:stable'
for name in ('app', 'updater', 'web'):
    service = services[name]
    assert 'build' not in service, f'{name} must use a published image, not a local build'
    assert service.get('pull_policy', 'missing') != 'build', name
assert services['app']['image'] == app_image, services['app'].get('image')
assert services['updater']['image'] == app_image, services['updater'].get('image')
assert services['web']['image'] == web_image, services['web'].get('image')
assert not services['app'].get('command'), 'app must keep the image startup migration command'
assert services['updater']['command'] == ['/usr/local/bin/mcms-updater']
assert services['updater'].get('restart') == 'unless-stopped'
assert services['app'].get('restart') == 'unless-stopped'
assert services['web'].get('restart') == 'unless-stopped'
assert services['app']['depends_on']['db']['condition'] == 'service_healthy'
assert services['updater']['depends_on']['db']['condition'] == 'service_healthy'
assert services['updater']['depends_on']['app']['condition'] == 'service_started'
assert 'app' in json.dumps(services['web']['depends_on'])
assert 'healthcheck' in services['db']
assert services['db']['image'].startswith('mariadb:11.4'), services['db'].get('image')
assert services['mail']['image'].startswith('boky/postfix:5.2.1@sha256:')
# Postfix 5.2 defaults to rspamd; keep OpenDKIM until the rspamd DKIM key
# volume migration is planned so existing /etc/opendkim/keys stays persistent.
assert services['mail']['environment'].get('DKIM_BACKEND') == 'opendkim'

app_env = services['app']['environment']
expected_app = {
    'CI_ENVIRONMENT', 'MCMS_BASE_URL', 'MCMS_TIMEZONE', 'MCMS_DEMO_SEED',
    'MCMS_COOKIE_SECURE', 'MCMS_TRUSTED_PROXIES', 'MCMS_DB_HOST', 'MCMS_DB_PORT',
    'MCMS_DB_NAME', 'MCMS_DB_USER', 'MCMS_DB_PASSWORD', 'MCMS_MAIL_HOST',
    'MCMS_MAIL_PORT', 'MCMS_MAIL_FROM', 'MCMS_MAIL_FROM_NAME',
}
assert set(app_env) == expected_app, set(app_env) ^ expected_app
assert app_env['MCMS_DB_HOST'] == 'db' and app_env['MCMS_DB_PORT'] == '3306'
assert app_env['MCMS_MAIL_HOST'] == 'mail' and app_env['MCMS_MAIL_PORT'] == '587'
assert app_env['MCMS_DB_PASSWORD'], 'database password must come from the environment'

updater_env = services['updater']['environment']
expected_updater = {
    'CI_ENVIRONMENT', 'MCMS_DB_HOST', 'MCMS_DB_PORT', 'MCMS_DB_NAME', 'MCMS_DB_USER',
    'MCMS_DB_PASSWORD', 'MCMS_UPDATE_INTERVAL_SECONDS', 'MCMS_PORTAINER_URL',
    'MCMS_PORTAINER_API_KEY', 'MCMS_PORTAINER_STACK_ID', 'MCMS_PORTAINER_ENDPOINT_ID',
}
assert set(updater_env) == expected_updater, set(updater_env) ^ expected_updater
assert updater_env['MCMS_DB_HOST'] == 'db' and updater_env['MCMS_DB_PORT'] == '3306'
assert 'MCMS_DB_PASSWORD' in app_env and 'MCMS_PORTAINER_API_KEY' not in app_env

db_env = services['db']['environment']
assert db_env['MARIADB_DATABASE'] == app_env['MCMS_DB_NAME']
assert db_env['MARIADB_USER'] == app_env['MCMS_DB_USER']
assert db_env['MARIADB_PASSWORD'], 'database password must come from the environment'
assert db_env['MARIADB_ROOT_PASSWORD'], 'root password must come from the environment'
assert not services['db'].get('ports'), 'database must stay internal'
assert not services['mail'].get('ports'), 'mail must stay internal'
assert services['mail'].get('expose') == ['587'], services['mail'].get('expose')

for name in ('app', 'updater'):
    assert not services[name].get('ports'), f'{name} must not publish ports'
web_ports = services['web'].get('ports', [])
assert len(web_ports) == 1, web_ports
port = web_ports[0]
assert port['host_ip'] == '127.0.0.1', port
assert port['target'] == 80 and port.get('published'), port

assert set(model.get('volumes', {})) == {
    'db_data', 'modules_data', 'themes_data', 'backup_data', 'mail_queue', 'dkim_data',
}, set(model.get('volumes', {}))
print('Ready-image deployment Compose contract OK')
