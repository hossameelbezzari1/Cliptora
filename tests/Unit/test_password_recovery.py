from datetime import timedelta
import ssl
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.Application import Application
from app.core.Config import Settings
from app.core.Database import Base, get_db
from app.core.Security import digest, password_hash
from app.http.controllers.AuthController import AuthController
from app.http.middleware.CSRF import CSRFMiddleware
from app.http.routing.RouteRegistry import RouteRegistrar, RouteRegistry
from app.models import PasswordReset, Session as LoginSession, User
from app.models.Timestamps import now
from app.services import PasswordRecovery


@pytest.fixture
def config(monkeypatch):
    config = Settings(
        _env_file=None, environment='production', frontend_origin='https://app.example.test',
        smtp_host='mail.example.test', smtp_from='support@example.test', smtp_port=587,
        smtp_security='starttls', smtp_username='test', smtp_password='test-only',
        allow_local_reset_links=False,
    )
    monkeypatch.setattr('app.services.AuthService.settings', lambda: config)
    return config


@pytest.fixture
def inbox(monkeypatch):
    smtp = MagicMock()
    smtp.return_value.__enter__.return_value = smtp.return_value
    monkeypatch.setattr(PasswordRecovery.smtplib, 'SMTP', smtp)
    monkeypatch.setattr(PasswordRecovery.smtplib, 'SMTP_SSL', smtp)
    return smtp


@pytest.fixture
def client(config, inbox):
    engine = create_engine('sqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine, tables=[User.__table__, LoginSession.__table__, PasswordReset.__table__])
    with Session(engine) as db:
        db.add(User(id=1, display_name='Test', email='editor@example.test', password_hash='original'))
        db.add(LoginSession(user_id=1, token_hash=digest('test-session'), expires_at=now() + timedelta(days=1)))
        db.commit()

    def get_test_db():
        with Session(engine) as db:
            yield db

    def _register_auth(route: RouteRegistrar):
        with route.prefix('/api/v1/auth').controller(AuthController).group() as auth:
            auth.get('/csrf', AuthController.csrf)
            auth.post('/forgot-password', AuthController.forgot)
            auth.post('/reset-password', AuthController.reset)

    app = (
        Application.configure(use_default_registry=False)
        .with_registry(RouteRegistry())
        .with_routing(api=_register_auth, health=None)
        .with_middleware(lambda mw: mw.append(CSRFMiddleware, mandatory=True))
        .with_logging(False)
        .create()
    )
    app.dependency_overrides[get_db] = get_test_db
    with TestClient(app, base_url='https://testserver/api/v1/auth/') as http, Session(engine) as db:
        http.headers['X-CSRF-Token'] = http.get('csrf').json()['csrf_token']
        yield http, db
    engine.dispose()


def request_link(http, email='Editor@Example.test'):
    return http.post('forgot-password', json={'email': email})


def reset(http, token):
    password = 'example password for tests only'
    return http.post('reset-password', json={
        'token': token, 'password': password, 'password_confirmation': password,
    })


def test_delivery_reset_and_revocation(client, inbox):
    http, db = client
    unknown = request_link(http, 'absent@example.test')
    inbox.assert_not_called()
    response = request_link(http)
    assert response.status_code == unknown.status_code == 200
    assert response.json() == unknown.json()
    assert 'dev_reset_token' not in response.json()
    request_link(http)
    inbox.assert_called_once_with('mail.example.test', 587, timeout=10)
    connection = inbox.return_value
    assert connection.starttls.call_args.kwargs['context'].verify_mode == ssl.CERT_REQUIRED
    connection.login.assert_called_once_with('test', 'test-only')
    connection.send_message.assert_called_once()
    message = connection.send_message.call_args.args[0]
    assert message['To'] == 'editor@example.test'
    assert message['From'] == 'support@example.test'
    url = urlsplit(next(line for line in message.get_content().splitlines() if line.startswith('https:')))
    assert (url.netloc, url.path, url.query) == ('app.example.test', '/reset-password', '')
    token = parse_qs(url.fragment)['token'][0]
    record = db.scalar(select(PasswordReset))
    assert record.token_hash == digest(token)
    assert timedelta(minutes=29) < record.expires_at - now() <= timedelta(minutes=30)
    db.add(PasswordReset(user_id=1, token_hash=digest('other-link'), expires_at=record.expires_at))
    db.commit()
    assert reset(http, token).status_code == 200
    assert reset(http, token).status_code == 400
    assert reset(http, 'other-link').status_code == 400
    assert not db.scalar(select(LoginSession))
    assert not db.scalar(select(PasswordReset))
    assert password_hash.verify('example password for tests only', db.get(User, 1).password_hash)


def test_expired_links_do_not_change_anything(client):
    http, db = client
    db.add(PasswordReset(user_id=1, token_hash=digest('expired'), expires_at=now() - timedelta(seconds=1)))
    db.commit()
    assert reset(http, 'expired').status_code == 400
    assert db.get(User, 1).password_hash == 'original'
    assert db.scalar(select(LoginSession)) is not None


def test_mail_failure_discards_only_the_new_link(client, inbox, config, monkeypatch):
    http, db = client
    config.smtp_security, config.smtp_port = 'ssl', 465
    db.add(PasswordReset(user_id=1, token_hash=digest('previous'), expires_at=now() + timedelta(minutes=20)))
    db.commit()
    error_log = MagicMock()
    monkeypatch.setattr(PasswordRecovery.Log, 'error', error_log)
    inbox.return_value.send_message.side_effect = OSError('private message body')
    assert request_link(http).status_code == 200
    assert inbox.call_args.args == ('mail.example.test', 465)
    assert inbox.call_args.kwargs['context'].check_hostname
    inbox.return_value.starttls.assert_not_called()
    assert db.scalars(select(PasswordReset.token_hash)).all() == [digest('previous')]
    error_log.assert_called_once()
    assert 'private message body' not in str(error_log.call_args)


@pytest.mark.parametrize('changes', [
    {'smtp_host': '', 'allow_local_reset_links': True},
    {'smtp_from': 'one@example.test,other@example.test'},
    {'smtp_from': ''},
    {'smtp_username': ''},
    {'frontend_origin': 'http://app.example.test'},
    {'frontend_origin': 'https://user@app.example.test'},
    {'frontend_origin': 'https://app.example.test/path'},
    {'environment': 'staging', 'smtp_host': '', 'allow_local_reset_links': True, 'frontend_origin': 'http://localhost:5173'},
])
def test_unavailable_for_everyone_on_invalid_setup(client, config, changes, inbox):
    http, db = client
    for key, value in changes.items():
        setattr(config, key, value)
    assert request_link(http).status_code == request_link(http, 'absent@example.test').status_code == 503
    assert db.scalar(select(PasswordReset)) is None
    inbox.assert_not_called()


def test_development_link_requires_explicit_opt_in(client, config, inbox):
    http, _ = client
    config.environment = 'development'
    config.frontend_origin = 'http://localhost:5173'
    config.smtp_host = ''
    assert request_link(http).status_code == 503
    config.allow_local_reset_links = True
    assert request_link(http).json()['dev_reset_token']
    inbox.assert_not_called()
