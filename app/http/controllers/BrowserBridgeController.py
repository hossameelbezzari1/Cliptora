"""HTTP/WebSocket surface for the authenticated CLIPTORA Browser Bridge."""

from __future__ import annotations

import asyncio
import json
import secrets
import threading
import time

from typing import Any
from urllib.parse import urlsplit

from fastapi import (
    Depends,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
)

from fastapi.responses import FileResponse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.Database import SessionLocal, get_db
from app.core.Config import settings
from app.core.Security import current_user

from app.http.controllers.Controller import Controller
from app.http.requests.BrowserBridgeRequest import (
    AccountAction,
    AutoAuthorizationStart,
    AutoPairingComplete,
    DiscoverAccounts,
    PairingComplete,
    PairingStart,
)

from app.models import (
    BrowserAccount,
    BrowserConnection,
    BrowserJob,
    Credential,
    MediaAsset,
    Project,
    User,
)

from app.models.Timestamps import now

from app.services.BrowserBridgeService import (
    ACTIVE_STATES,
    DOMAINS,
    TERMINAL_STATES,
    account_view,
    browser_bridge,
    connection_view,
    job_view,
    PROTOCOL_VERSION,
)

from app.services.CredentialService import CredentialService
from app.services.PickleExportService import PickleExportService


credential_service = CredentialService()

_account_discovery_last: dict[str, float] = {}
_account_discovery_lock = threading.RLock()


def _discover_accounts_with_commands(
    connection_id: str,
) -> None:

    from app.services.BrowserAccountProfiles import (
        account_profile,
        normalize_identity,
    )

    from app.services.BrowserBridgeDriver import (
        BrowserBridgeDriver,
    )

    with _account_discovery_lock:

        previous = _account_discovery_last.get(
            connection_id,
            0,
        )

        if time.monotonic() - previous < 15 * 60:
            return

        _account_discovery_last[connection_id] = (
            time.monotonic()
        )

    with SessionLocal() as db:

        connection = db.get(
            BrowserConnection,
            connection_id,
        )

        if (
            connection is None
            or connection.status != "online"
        ):
            return

        user_id = connection.user_id

    for provider in (
        "youtube",
        "tiktok",
        "instagram",
        "facebook",
    ):

        profile = account_profile(provider)

        driver = None

        try:

            driver = BrowserBridgeDriver(
                connection_id=connection_id,
                user_id=user_id,

                allowed_hosts=sorted(
                    DOMAINS[provider]
                ),

                command_timeout_ms=15000,
                navigation_timeout_ms=45000,
                maximum_actions=12,
                node_id="account_discovery",
                close_managed_tabs=True,
            )

            driver.new_tab(
                str(profile["home_url"]),
                active=False,
            )

            current = driver.get_current_account(
                profile,
                provider,
            )

            driver.discover_accounts(
                profile,
                provider,
            )

            discovered = (
                [current]
                if current.get("authenticated")
                else []
            )

            normalized: list[dict[str, Any]] = []

            seen: set[tuple[str, str]] = set()

            current_identity = normalize_identity(
                provider,
                str(
                    current.get("channel_id")
                    or current.get("account_id")
                    or current.get("username")
                    or ""
                ),
            )

            for item in discovered:

                if not isinstance(item, dict):
                    continue

                account_id = normalize_identity(
                    provider,
                    str(
                        item.get("account_id")
                        or item.get("username")
                        or item.get("channel_id")
                        or ""
                    ),
                )

                channel_id = normalize_identity(
                    provider,
                    str(
                        item.get("channel_id") or ""
                    ),
                )

                if not account_id:
                    continue

                key = (
                    account_id,
                    channel_id,
                )

                if key in seen:
                    continue

                seen.add(key)

                name = str(
                    item.get("account_name")
                    or item.get("channel_name")
                    or item.get("username")
                    or account_id
                )

                normalized.append({
                    "account_id": account_id,

                    "channel_id": channel_id,

                    "account_name": name[:190],

                    "channel_name": str(
                        item.get("channel_name") or name
                    )[:190],

                    "username": normalize_identity(
                        provider,
                        str(item.get("username") or ""),
                    ) or None,

                    "avatar_url": str(
                        item.get("avatar_url") or ""
                    )[:1000] or None,

                    "active": (
                        account_id == current_identity
                        or channel_id == current_identity
                    ),

                    "verified": (
                        item is current
                        or account_id == current_identity
                        or channel_id == current_identity
                    ),

                    "session_status": "available",
                })

            if normalized:

                with SessionLocal() as db:

                    connection = db.get(
                        BrowserConnection,
                        connection_id,
                    )

                    if (
                        connection
                        and connection.user_id == user_id
                    ):

                        browser_bridge.register_accounts(
                            db,
                            connection,
                            provider,
                            normalized,
                        )

        except Exception:
            continue

        finally:

            if driver is not None:

                try:
                    driver.close()

                except Exception:
                    pass


def _page_origin(request: Request) -> str:

    raw = request.headers.get(
        "origin",
        "",
    ).rstrip("/")

    configured = settings().frontend_origin.rstrip("/")

    if raw == configured:
        return raw

    supplied = urlsplit(raw)
    expected = urlsplit(configured)

    if (
        supplied.scheme == expected.scheme
        and supplied.port == expected.port
        and supplied.hostname in {
            "localhost",
            "127.0.0.1",
        }
        and expected.hostname in {
            "localhost",
            "127.0.0.1",
        }
    ):
        return raw

    raise HTTPException(
        403,
        "Browser Bridge authorization requires "
        "the configured CLIPTORA origin",
    )


# PAIRING










# CONNECTIONS






# ACCOUNTS










# JOBS








# MEDIA






# WEBSOCKET SENDER


async def _sender(
    websocket: WebSocket,
    connection_id: str,
    send_lock: asyncio.Lock,
) -> None:

    sent: set[str] = set()

    async def send_json(payload):

        async with send_lock:

            await websocket.send_json(
                payload
            )

    while True:

        with SessionLocal() as db:

            connection = db.get(
                BrowserConnection,
                connection_id,
            )

            if connection is None:
                return

            rows = (
                browser_bridge.next_jobs(
                    db,
                    connection,
                )
                if not _universal(connection)
                else []
            )

            payloads = []

            for row in rows:

                params = json.loads(
                    row.parameters_json or "{}"
                )

                if type(
                    params.get("media_asset_id")
                ) is int:

                    params["media_url"] = (
                        f"/api/v1/browser-bridge/media/{row.id}"
                        f"?token="
                        f"{browser_bridge.media_token(row, row.timeout_seconds)}"
                    )

                account = (
                    db.get(
                        BrowserAccount,
                        row.account_id,
                    )
                    if row.account_id
                    else None
                )

                payloads.append({
                    "type": (
                        "cancel_job"
                        if row.state == "cancelling"
                        else "job"
                    ),

                    **job_view(row),

                    "parameters": params,

                    "account": (
                        account_view(account)
                        if account
                        else None
                    ),

                    "allowed_domains": sorted(
                        DOMAINS[row.provider]
                    ),
                })

        for payload in payloads:

            key = (
                f"{payload['type']}:"
                f"{payload['job_id']}:"
                f"{payload['state']}"
            )

            if key in sent:
                continue

            await send_json(payload)

            sent.add(key)

        for payload in browser_bridge.pending_commands(
            connection_id
        ):

            await send_json(payload)

        for payload in browser_bridge.cancellation_messages(
            connection_id
        ):

            await send_json(payload)

        for payload in browser_bridge.session_control_messages(
            connection_id
        ):

            await send_json(payload)

        await asyncio.sleep(0.5)


# WEBSOCKET CONNECTION




# UNIVERSAL BROWSER AGENT


def _universal(
    connection: BrowserConnection,
) -> bool:

    try:

        return tuple(
            int(value)
            for value in str(
                connection.extension_version
            ).split(".")[:2]
        ) >= (2, 2)

    except ValueError:

        return False








class BrowserBridgeController(Controller):
    """HTTP and WebSocket controller for the authenticated Browser Bridge."""

    def start_pairing(
    self,
        body: PairingStart,
        user: User = Depends(current_user),
    ):

        return browser_bridge.start_pairing(
            user.id,
            body.name,
        )

    def complete_pairing(
    self,
        body: PairingComplete,
        db: Session = Depends(get_db),
    ):

        return browser_bridge.pair(
            db,
            body.code,
            body.installation_id,
            body.name,
            body.extension_version,
            body.browser_name,
        )

    def authorize_extension(
    self,
        body: AutoAuthorizationStart,
        request: Request,
        user: User = Depends(current_user),
    ):

        return browser_bridge.start_auto_authorization(
            user.id,
            body.installation_id,
            body.extension_id,
            _page_origin(request),
            body.page_nonce,
        )

    def complete_auto_pairing(
    self,
        body: AutoPairingComplete,
        request: Request,
        db: Session = Depends(get_db),
    ):

        extension_origin = request.headers.get(
            "origin",
            "",
        ).rstrip("/")

        if extension_origin != (
            f"chrome-extension://{body.extension_id}"
        ):

            raise HTTPException(
                403,
                "Automatic pairing requires "
                "the authorized extension origin",
            )

        return browser_bridge.auto_pair(
            db,
            ticket=body.ticket,
            installation_id=body.installation_id,
            extension_id=body.extension_id,
            page_origin=body.page_origin,
            page_nonce=body.page_nonce,
            name=body.name,
            extension_version=body.extension_version,
            browser_name=body.browser_name,
        )

    def connections(
    self,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):

        rows = db.scalars(
            select(BrowserConnection)
            .where(
                BrowserConnection.user_id == user.id
            )
            .order_by(
                BrowserConnection.created_at.desc()
            )
        ).all()

        return [
            connection_view(row)
            for row in rows
        ]

    def disconnect(
    self,
        connection_id: str,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):

        row = browser_bridge.owned_connection(
            db,
            user.id,
            connection_id,
        )

        active = db.scalar(
            select(BrowserJob.id)
            .where(
                BrowserJob.connection_id == row.id,

                BrowserJob.state.in_(
                    ACTIVE_STATES
                ),
            )
            .limit(1)
        )

        if active:

            raise HTTPException(
                409,
                "Cancel active Browser Bridge jobs "
                "before disconnecting",
            )

        credential_ids = list(
            db.scalars(
                select(BrowserAccount.credential_id)
                .where(
                    BrowserAccount.connection_id == row.id,

                    BrowserAccount.credential_id.is_not(None),
                )
            ).all()
        )

        for credential_id in credential_ids:

            credential_service.ensure_not_used(
                db,
                user.id,
                credential_id,
            )

        credentials = (
            db.scalars(
                select(Credential)
                .where(
                    Credential.id.in_(credential_ids),
                    Credential.user_id == user.id,
                )
            ).all()
            if credential_ids
            else []
        )

        for credential in credentials:
            db.delete(credential)

        db.delete(row)

        db.commit()

        return None

    def accounts(
    self,
        provider: str | None = Query(default=None),
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):

        query = select(
            BrowserAccount
        ).where(
            BrowserAccount.user_id == user.id
        )

        if provider:

            query = query.where(
                BrowserAccount.provider == provider
            )

        rows = db.scalars(
            query.order_by(
                BrowserAccount.provider,
                BrowserAccount.account_name,
            )
        ).all()

        return [
            account_view(row)
            for row in rows
        ]

    def discover_accounts(
    self,
        body: DiscoverAccounts,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):

        connection = browser_bridge.owned_connection(
            db,
            user.id,
            body.connection_id,
        )

        if _universal(connection):

            raise HTTPException(
                409,
                "Use generic Browser Agent commands "
                "for this extension",
            )

        row = browser_bridge.create_job(
            db,

            user_id=user.id,

            connection_id=body.connection_id,

            provider=body.provider,

            operation="discover_accounts",

            parameters={},

            idempotency_key=(
                f"discover:{body.connection_id}:"
                f"{body.provider}:{secrets.token_hex(8)}"
            ),

            node_id="account_discovery",

            timeout_seconds=180,
        )

        return job_view(row)

    def account_action(
    self,
        account_id: int,
        body: AccountAction,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):

        account = db.scalar(
            select(BrowserAccount)
            .where(
                BrowserAccount.id == account_id,
                BrowserAccount.user_id == user.id,
            )
        )

        if account is None:

            raise HTTPException(
                404,
                "Browser account not found",
            )

        connection = browser_bridge.owned_connection(
            db,
            user.id,
            account.connection_id,
        )

        if _universal(connection):

            raise HTTPException(
                409,
                "Use generic Browser Agent commands "
                "for this extension",
            )

        operation = {
            "verify": "verify_account",
            "refresh": "verify_account",
            "open": "open_account",
        }[body.action]

        job = browser_bridge.create_job(
            db,

            user_id=user.id,

            connection_id=account.connection_id,

            account_id=account.id,

            provider=account.provider,

            operation=operation,

            parameters={},

            idempotency_key=(
                f"account:{body.action}:"
                f"{account.id}:{secrets.token_hex(8)}"
            ),

            node_id="account_action",

            credential_id=account.credential_id,

            timeout_seconds=180,
        )

        return job_view(job)

    def remove_account(
    self,
        account_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):

        row = db.scalar(
            select(BrowserAccount)
            .where(
                BrowserAccount.id == account_id,
                BrowserAccount.user_id == user.id,
            )
        )

        if row is None:

            raise HTTPException(
                404,
                "Browser account not found",
            )

        active = db.scalar(
            select(BrowserJob.id)
            .where(
                BrowserJob.account_id == row.id,

                BrowserJob.state.in_(
                    ACTIVE_STATES
                ),
            )
            .limit(1)
        )

        if active:

            raise HTTPException(
                409,
                "This account has an active Browser Bridge job",
            )

        if row.credential_id:

            credential = db.get(
                Credential,
                row.credential_id,
            )

            if (
                credential
                and credential.user_id == user.id
            ):

                credential_service.ensure_not_used(
                    db,
                    user.id,
                    credential.id,
                )

                db.delete(credential)

        db.delete(row)

        db.commit()

        return None

    def jobs(
    self,
        limit: int = Query(
            default=50,
            ge=1,
            le=200,
        ),
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):

        rows = db.scalars(
            select(BrowserJob)
            .where(
                BrowserJob.user_id == user.id
            )
            .order_by(
                BrowserJob.created_at.desc()
            )
            .limit(limit)
        ).all()

        return [
            job_view(row)
            for row in rows
        ]

    def job(
    self,
        job_id: str,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):

        row = db.scalar(
            select(BrowserJob)
            .where(
                BrowserJob.id == job_id,
                BrowserJob.user_id == user.id,
            )
        )

        if row is None:

            raise HTTPException(
                404,
                "Browser Bridge job not found",
            )

        return job_view(row)

    def cancel_job(
    self,
        job_id: str,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):

        row = db.scalar(
            select(BrowserJob)
            .where(
                BrowserJob.id == job_id,
                BrowserJob.user_id == user.id,
            )
        )

        if row is None:

            raise HTTPException(
                404,
                "Browser Bridge job not found",
            )

        if row.state not in (
            TERMINAL_STATES
            | {
                "unsupported_operation",
                "awaiting_user_action",
            }
        ):

            row.state = "cancelling"

            db.commit()

        return job_view(row)

    def job_media(
    self,
        job_id: str,
        token: str = Query(
            min_length=65,
            max_length=100,
        ),
        db: Session = Depends(get_db),
    ):

        job = db.get(
            BrowserJob,
            job_id,
        )

        if job is None:

            raise HTTPException(
                404,
                "Media not found",
            )

        browser_bridge.validate_media_token(
            job,
            token,
        )

        params = json.loads(
            job.parameters_json or "{}"
        )

        media_id = params.get(
            "media_asset_id"
        )

        if type(media_id) is not int:

            raise HTTPException(
                404,
                "Media not found",
            )

        media = db.scalar(
            select(MediaAsset)
            .join(
                Project,
                Project.id == MediaAsset.project_id,
            )
            .where(
                MediaAsset.id == media_id,
                Project.owner_id == job.user_id,
            )
        )

        if media is None:

            raise HTTPException(
                404,
                "Media not found",
            )

        from app.workflows.storage.MediaStorage import resolve_stored_path

        path = resolve_stored_path(
            media.disk_path
        ).resolve()

        if (
            not path.is_file()
            or path.stat().st_size != media.size_bytes
        ):

            raise HTTPException(
                404,
                "Media file unavailable",
            )

        return FileResponse(
            path,

            media_type=(
                media.mime or "application/octet-stream"
            ),

            filename=media.name,

            headers={
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    def command_media(
    self,
        media_id: int,

        token: str = Query(
            min_length=65,
            max_length=140,
        ),

        db: Session = Depends(get_db),
    ):

        user_id = browser_bridge.validate_command_media_token(
            media_id,
            token,
        )

        media = db.scalar(
            select(MediaAsset)
            .join(
                Project,
                Project.id == MediaAsset.project_id,
            )
            .where(
                MediaAsset.id == media_id,
                Project.owner_id == user_id,
            )
        )

        if media is None:

            raise HTTPException(
                404,
                "Media not found",
            )

        from app.workflows.storage.MediaStorage import resolve_stored_path

        path = resolve_stored_path(
            media.disk_path
        ).resolve()

        if (
            not path.is_file()
            or path.stat().st_size != media.size_bytes
        ):

            raise HTTPException(
                404,
                "Media file unavailable",
            )

        return FileResponse(
            path,

            media_type=(
                media.mime or "application/octet-stream"
            ),

            filename=media.name,

            headers={
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    async def websocket_bridge(
    self,
        websocket: WebSocket,
    ):

        connection_id = ""

        sender = None

        send_lock = asyncio.Lock()

        async def send_json(payload):

            async with send_lock:

                await websocket.send_json(
                    payload
                )

        try:

            connection_id = websocket.query_params.get(
                "connection_id",
                "",
            )

            timestamp = int(
                websocket.query_params.get(
                    "timestamp",
                    "0",
                )
            )

            nonce = websocket.query_params.get(
                "nonce",
                "",
            )

            signature = websocket.query_params.get(
                "signature",
                "",
            )

            with SessionLocal() as db:

                connection = browser_bridge.authenticate(
                    db,
                    connection_id,
                    timestamp,
                    nonce,
                    signature,
                )

                connection.status = "online"

                connection.last_heartbeat_at = now()

                db.commit()

            await websocket.accept()

            await send_json({
                "type": "connected",

                "connection_id": connection_id,

                "server_time": int(
                    time.time()
                ),

                "protocol_version": PROTOCOL_VERSION,

                "negotiate_capabilities": True,
            })

            browser_bridge.apply_live_event(
                connection_id,
                {
                    "type": "browser_event",
                    "event": "browser_connected",
                },
            )

        except (
            ValueError,
            HTTPException,
        ):

            await websocket.close(
                code=4401
            )

            return

        sender = asyncio.create_task(
            _sender(
                websocket,
                connection_id,
                send_lock,
            )
        )

        try:

            while True:

                payload = await websocket.receive_json()

                if not isinstance(payload, dict):

                    raise ValueError(
                        "Invalid Browser Bridge message"
                    )

                message_type = payload.get(
                    "type"
                )


                # PICKLE EXPORT

                if message_type == "pickle_export":

                    result = await asyncio.to_thread(
                        PickleExportService.export,
                        connection_id,
                        payload,
                    )

                    await send_json(
                        result
                    )

                    continue


                # BROWSER EVENTS

                if message_type in {
                    "browser_event",
                    "browser_recording",
                }:

                    browser_bridge.apply_live_event(
                        connection_id,
                        payload,
                    )


                # COMMAND EVENTS

                elif (
                    str(message_type or "")
                    .startswith("browser_command")

                    or message_type == "browser_capabilities"
                ):

                    browser_bridge.rate_check(
                        connection_id
                    )

                    browser_bridge.apply_command_event(
                        connection_id,
                        payload,
                    )


                # JOB EVENTS

                else:

                    with SessionLocal() as db:

                        connection = db.get(
                            BrowserConnection,
                            connection_id,
                        )

                        if connection is None:

                            raise ValueError(
                                "Connection removed"
                            )

                        browser_bridge.apply_event(
                            db,
                            connection,
                            payload,
                        )


                # ACKNOWLEDGEMENTS

                if message_type == "heartbeat":

                    await send_json({
                        "type": "heartbeat_ack",
                        "at": int(time.time()),
                    })

                elif message_type == "job_result":

                    await send_json({
                        "type": "job_result_ack",

                        "job_id": payload.get(
                            "job_id"
                        ),
                    })

                elif message_type in {
                    "browser_command_result",
                    "browser_command_error",
                    "browser_command_sequence_result",
                }:

                    await send_json({
                        "type": "browser_command_result_ack",

                        "command_id": payload.get(
                            "command_id"
                        ),
                    })

        except (
            WebSocketDisconnect,
            ValueError,
            json.JSONDecodeError,
        ):

            pass

        finally:

            if sender is not None:

                sender.cancel()

                await asyncio.gather(
                    sender,
                    return_exceptions=True,
                )

            if connection_id:

                browser_bridge.apply_live_event(
                    connection_id,
                    {
                        "type": "browser_event",

                        "event": "browser_disconnected",
                    },
                )

                browser_bridge.connection_lost(
                    connection_id
                )

                with SessionLocal() as db:

                    connection = db.get(
                        BrowserConnection,
                        connection_id,
                    )

                    if connection:

                        connection.status = "offline"

                        active = db.scalars(
                            select(BrowserJob)
                            .where(
                                BrowserJob.connection_id
                                == connection_id,

                                BrowserJob.state.in_(
                                    ACTIVE_STATES
                                    - {
                                        "login_required",
                                        "awaiting_user_action",
                                    }
                                ),

                                BrowserJob.provider
                                != "browser_agent",
                            )
                        ).all()

                        for row in active:

                            row.state = (
                                "waiting_for_browser"
                            )

                        db.commit()

    def live_agent(
    self,
        connection_id: str,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):

        browser_bridge.owned_connection(
            db,
            user.id,
            connection_id,
        )

        return {
            "capabilities": browser_bridge.capabilities(
                connection_id
            ),

            "events": browser_bridge.live_events(
                connection_id
            ),

            "recording": browser_bridge.latest_recording(
                connection_id
            ),
        }

    def control_live_session(
    self,
        connection_id: str,
        session_id: str,
        action: str,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):

        connection = browser_bridge.owned_connection(
            db,
            user.id,
            connection_id,
        )

        if connection.status != "online":

            raise HTTPException(
                409,
                "Browser Agent offline",
            )

        try:

            browser_bridge.queue_session_control(
                connection_id,
                session_id,
                action,
            )

        except ValueError as exc:

            raise HTTPException(
                422,
                str(exc),
            ) from exc

        return {
            "session_id": session_id,
            "status": action,
        }

    def submit_command(
    self,
        connection_id: str,
        body: dict[str, Any],
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):

        connection = browser_bridge.owned_connection(
            db,
            user.id,
            connection_id,
        )

        if connection.status != "online":

            raise HTTPException(
                409,
                "Browser Agent offline",
            )

        try:

            session = body.get(
                "session_id"
            )

            hosts = body.get(
                "allowed_hosts"
            )

            if (
                not isinstance(session, str)
                or not isinstance(hosts, list)
            ):

                raise ValueError(
                    "Session and allowed hosts required"
                )

            browser_bridge.validate_session_hosts(
                session,
                hosts,
            )

            timeout = body.get(
                "timeout_ms",
                30000,
            )

            if (
                type(timeout) is not int
                or not 100 <= timeout <= 600000
            ):

                raise ValueError(
                    "Invalid timeout"
                )

            if "script" in body:

                raise ValueError(
                    "External scripting languages are not supported; "
                    "send a native CLIPTORA command"
                )

            command = body.get(
                "command"
            )

            parameters = body.get(
                "parameters",
                {},
            )

            if (
                not isinstance(command, str)
                or not isinstance(parameters, dict)
            ):

                raise ValueError(
                    "Invalid command"
                )

            if (
                command in {
                    "switch_tab",
                    "activate_tab",
                    "close_tab",
                    "cancel_download",
                    "remove_temporary_media",
                }

                and any(
                    key in parameters

                    for key in (
                        "tab_id",
                        "index",
                        "download_id",
                    )
                )
            ):

                raise ValueError(
                    "Explicit external tab/download IDs "
                    "are not permitted in this console"
                )

            if command in {
                "switch_tab",
                "activate_tab",
                "list_tabs",
                "download_status",
                "cancel_download",
                "remove_temporary_media",
                "upload_media",
                "select_file",
                "discover_accounts",
                "get_current_account",
                "verify_account",
                "switch_account",
                "get_session_status",
            }:

                raise ValueError(
                    "Use a workflow with an authorized resource "
                    "for this operation"
                )

            caps = browser_bridge.capabilities(
                connection_id
            ).get(
                "commands",
                [],
            )

            if caps and command not in caps:

                raise ValueError(
                    "Command not supported by connected agent"
                )

            item = browser_bridge.queue_command(
                connection_id=connection_id,
                session_id=session,
                command=command,
                parameters=parameters,
                allowed_hosts=hosts,
                timeout_ms=timeout,
            )

        except (
            ValueError,
            TypeError,
        ) as exc:

            raise HTTPException(
                422,
                str(exc),
            ) from exc

        return {
            "command_id": item.payload["command_id"],
            "session_id": session,
            "status": "queued",
        }
