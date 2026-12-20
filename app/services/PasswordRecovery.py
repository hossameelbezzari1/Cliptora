"""Issue short-lived reset links and deliver them through the configured mail server."""
from datetime import timedelta
from email.errors import HeaderParseError
from email.headerregistry import Address
from email.message import EmailMessage
import secrets
import smtplib
import ssl
from urllib.parse import urlencode, urlsplit

from sqlalchemy import delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.AppLogging import Log
from app.core.Config import Settings
from app.core.Security import digest
from app.models import PasswordReset, User
from app.models.Timestamps import now


LINK_TTL = timedelta(minutes=30)
RESEND_DELAY = timedelta(minutes=1)
MAX_ACTIVE_LINKS = 5


def _mailbox(value: str) -> Address:
    # Existing accounts may predate email validation. Require one plain mailbox.
    address = Address(addr_spec=value)
    if not address.username or not address.domain or address.addr_spec != value:
        raise ValueError('Expected one email address.')
    return address


def recovery_mode(config: Settings) -> str | None:
    try:
        origin = urlsplit(config.frontend_origin)
        if (not origin.hostname or origin.username is not None or origin.path not in ('', '/')
                or origin.query or origin.fragment or origin.port == 0):
            return None
        local = (config.is_local
                 and origin.hostname in {'localhost', '127.0.0.1', '::1'})
        if origin.scheme != 'https' and not (local and origin.scheme == 'http'):
            return None
        if not config.smtp_host.strip():
            return 'local' if local and config.allow_local_reset_links else None
        if bool(config.smtp_username) != bool(config.smtp_password.get_secret_value()):
            return None
        _mailbox(config.smtp_from)
        return 'smtp'
    except (ValueError, HeaderParseError):
        return None


def issue_link(db: Session, email: str, *, throttle: bool) -> tuple[str, str] | None:
    # Serialize requests for one account while checking the resend limits.
    user = db.scalar(select(User).where(User.email == email.strip().lower()).with_for_update())
    if not user:
        return None
    issued_at = now()
    recipient = user.email
    db.execute(delete(PasswordReset).where(
        PasswordReset.user_id == user.id, PasswordReset.expires_at <= issued_at,
    ))
    if throttle:
        expirations = db.scalars(select(PasswordReset.expires_at).where(
            PasswordReset.user_id == user.id,
        ).order_by(PasswordReset.expires_at.desc()).limit(MAX_ACTIVE_LINKS)).all()
        if len(expirations) >= MAX_ACTIVE_LINKS or (
            expirations and expirations[0] > issued_at + LINK_TTL - RESEND_DELAY
        ):
            return None
    token = secrets.token_urlsafe(35)
    db.add(PasswordReset(user_id=user.id, token_hash=digest(token), expires_at=issued_at + LINK_TTL))
    db.commit()
    return recipient, token


def _send(config: Settings, recipient: str, token: str) -> None:
    # A URL fragment stays out of the web server's request logs.
    link = f"{config.frontend_origin.rstrip('/')}/reset-password#{urlencode({'token': token})}"
    message = EmailMessage()
    from_addr = _mailbox(config.smtp_from)
    from_name = config.mail_from_name.strip()
    message['From'] = (
        Address(display_name=from_name, addr_spec=from_addr.addr_spec)
        if from_name else from_addr
    )
    message['To'] = _mailbox(recipient)
    message['Subject'] = f'Reset your {config.app_name} password'
    minutes = int(LINK_TTL.total_seconds() // 60)
    message.set_content(
        f"Use this link to set a new {config.app_name} password within {minutes} minutes.\n\n{link}\n\n"
        "If you didn't request this, you can ignore this email. Your password hasn't changed."
    )
    context = ssl.create_default_context()
    host, port = config.smtp_host.strip(), config.smtp_port
    server = (smtplib.SMTP_SSL(host, port, timeout=10, context=context)
              if config.smtp_security == 'ssl' else smtplib.SMTP(host, port, timeout=10))
    with server:
        if config.smtp_security == 'starttls':
            server.starttls(context=context)
        if config.smtp_username:
            server.login(config.smtp_username, config.smtp_password.get_secret_value())
        server.send_message(message)


def deliver_link(engine: Engine, config: Settings, email: str) -> None:
    """Background task. Do not hold the request session or a DB lock during SMTP."""
    with Session(engine) as db:
        issued = issue_link(db, email, throttle=True)
    if not issued:
        return
    recipient, token = issued
    try:
        _send(config, recipient, token)
    except (OSError, ValueError, HeaderParseError, RuntimeError) as error:
        # Provider exceptions can contain the recipient, credentials or message body.
        Log.error(f'Password reset email delivery failed ({type(error).__name__}).')
        with Session(engine) as db:
            db.execute(delete(PasswordReset).where(PasswordReset.token_hash == digest(token)))
            db.commit()
