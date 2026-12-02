"""HTTP/WebSocket surface for the authenticated CLIPTORA Browser Bridge."""
from __future__ import annotations

import asyncio
import json
import secrets
import time
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.Database import SessionLocal, get_db
from app.core.Config import settings
from app.core.Security import current_user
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


router = APIRouter(prefix="/browser-bridge", tags=["Browser Bridge"])
credential_service = CredentialService()


def _page_origin(request: Request) -> str:
    raw = request.headers.get("origin", "").rstrip("/")
    configured = settings().frontend_origin.rstrip("/")
    if raw == configured:
        return raw
    supplied = urlsplit(raw)
    expected = urlsplit(configured)
    if (
        supplied.scheme == expected.scheme
        and supplied.port == expected.port
        and supplied.hostname in {"localhost", "127.0.0.1"}
        and expected.hostname in {"localhost", "127.0.0.1"}
    ):
        return raw
    raise HTTPException(403, "Browser Bridge authorization requires the configured CLIPTORA origin")


@router.post("/pairing", status_code=201)
def start_pairing(body: PairingStart, user: User = Depends(current_user)):
    return browser_bridge.start_pairing(user.id, body.name)


@router.post("/pair", status_code=201)
def complete_pairing(body: PairingComplete, db: Session = Depends(get_db)):
    return browser_bridge.pair(
        db, body.code, body.installation_id, body.name,
        body.extension_version, body.browser_name,
    )


@router.post("/authorize", status_code=201)
def authorize_extension(body: AutoAuthorizationStart, request: Request,
                        user: User = Depends(current_user)):
    return browser_bridge.start_auto_authorization(
        user.id, body.installation_id, body.extension_id,
        _page_origin(request), body.page_nonce,
    )


@router.post("/auto-pair", status_code=201)
def complete_auto_pairing(body: AutoPairingComplete, request: Request,
                          db: Session = Depends(get_db)):
    extension_origin = request.headers.get("origin", "").rstrip("/")
    if extension_origin != f"chrome-extension://{body.extension_id}":
        raise HTTPException(403, "Automatic pairing requires the authorized extension origin")
    return browser_bridge.auto_pair(
        db, ticket=body.ticket, installation_id=body.installation_id,
        extension_id=body.extension_id, page_origin=body.page_origin,
        page_nonce=body.page_nonce, name=body.name,
        extension_version=body.extension_version, browser_name=body.browser_name,
    )


@router.get("/connections")
def connections(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(BrowserConnection).where(
        BrowserConnection.user_id == user.id
    ).order_by(BrowserConnection.created_at.desc())).all()
    return [connection_view(row) for row in rows]


@router.delete("/connections/{connection_id}", status_code=204)
def disconnect(connection_id: str, db: Session = Depends(get_db),
               user: User = Depends(current_user)):
    row = browser_bridge.owned_connection(db, user.id, connection_id)
    active = db.scalar(select(BrowserJob.id).where(
        BrowserJob.connection_id == row.id, BrowserJob.state.in_(ACTIVE_STATES)
    ).limit(1))
    if active:
        raise HTTPException(409, "Cancel active Browser Bridge jobs before disconnecting")
    credential_ids = list(db.scalars(select(BrowserAccount.credential_id).where(
        BrowserAccount.connection_id == row.id,
        BrowserAccount.credential_id.is_not(None),
    )).all())
    for credential_id in credential_ids:
        credential_service.ensure_not_used(db, user.id, credential_id)
    credentials = db.scalars(select(Credential).where(
        Credential.id.in_(credential_ids), Credential.user_id == user.id
    )).all() if credential_ids else []
    for credential in credentials:
        db.delete(credential)
    db.delete(row)
    db.commit()
    return None


@router.get("/accounts")
def accounts(provider: str | None = Query(default=None),
             db: Session = Depends(get_db), user: User = Depends(current_user)):
    query = select(BrowserAccount).where(BrowserAccount.user_id == user.id)
    if provider:
        query = query.where(BrowserAccount.provider == provider)
    rows = db.scalars(query.order_by(BrowserAccount.provider, BrowserAccount.account_name)).all()
    return [account_view(row) for row in rows]


@router.post("/accounts/discover", status_code=202)
def discover_accounts(body: DiscoverAccounts, db: Session = Depends(get_db),
                      user: User = Depends(current_user)):
    row = browser_bridge.create_job(
        db, user_id=user.id, connection_id=body.connection_id,
        provider=body.provider, operation="discover_accounts", parameters={},
        idempotency_key=f"discover:{body.connection_id}:{body.provider}:{secrets.token_hex(8)}",
        node_id="account_discovery", timeout_seconds=180,
    )
    return job_view(row)


@router.post("/accounts/{account_id}/action", status_code=202)
def account_action(account_id: int, body: AccountAction, db: Session = Depends(get_db),
                   user: User = Depends(current_user)):
    account = db.scalar(select(BrowserAccount).where(
        BrowserAccount.id == account_id, BrowserAccount.user_id == user.id
    ))
    if account is None:
        raise HTTPException(404, "Browser account not found")
    operation = {"verify": "verify_account", "refresh": "verify_account",
                 "open": "open_account"}[body.action]
    job = browser_bridge.create_job(
        db, user_id=user.id, connection_id=account.connection_id,
        account_id=account.id, provider=account.provider, operation=operation,
        parameters={}, idempotency_key=f"account:{body.action}:{account.id}:{secrets.token_hex(8)}",
        node_id="account_action", credential_id=account.credential_id, timeout_seconds=180,
    )
    return job_view(job)


@router.delete("/accounts/{account_id}", status_code=204)
def remove_account(account_id: int, db: Session = Depends(get_db),
                   user: User = Depends(current_user)):
    row = db.scalar(select(BrowserAccount).where(
        BrowserAccount.id == account_id, BrowserAccount.user_id == user.id
    ))
    if row is None:
        raise HTTPException(404, "Browser account not found")
    active = db.scalar(select(BrowserJob.id).where(
        BrowserJob.account_id == row.id, BrowserJob.state.in_(ACTIVE_STATES)
    ).limit(1))
    if active:
        raise HTTPException(409, "This account has an active Browser Bridge job")
    if row.credential_id:
        credential = db.get(Credential, row.credential_id)
        if credential and credential.user_id == user.id:
            credential_service.ensure_not_used(db, user.id, credential.id)
            db.delete(credential)
    db.delete(row)
    db.commit()
    return None


@router.get("/jobs")
def jobs(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db),
         user: User = Depends(current_user)):
    rows = db.scalars(select(BrowserJob).where(BrowserJob.user_id == user.id)
                      .order_by(BrowserJob.created_at.desc()).limit(limit)).all()
    return [job_view(row) for row in rows]


@router.get("/jobs/{job_id}")
def job(job_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = db.scalar(select(BrowserJob).where(
        BrowserJob.id == job_id, BrowserJob.user_id == user.id
    ))
    if row is None:
        raise HTTPException(404, "Browser Bridge job not found")
    return job_view(row)


@router.post("/jobs/{job_id}/cancel", status_code=202)
def cancel_job(job_id: str, db: Session = Depends(get_db),
               user: User = Depends(current_user)):
    row = db.scalar(select(BrowserJob).where(
        BrowserJob.id == job_id, BrowserJob.user_id == user.id
    ))
    if row is None:
        raise HTTPException(404, "Browser Bridge job not found")
    if row.state not in TERMINAL_STATES:
        row.state = "cancelling"
        db.commit()
    return job_view(row)


@router.get("/media/{job_id}")
def job_media(job_id: str, token: str = Query(min_length=65, max_length=100),
              db: Session = Depends(get_db)):
    job = db.get(BrowserJob, job_id)
    if job is None:
        raise HTTPException(404, "Media not found")
    browser_bridge.validate_media_token(job, token)
    params = json.loads(job.parameters_json or "{}")
    media_id = params.get("media_asset_id")
    if type(media_id) is not int:
        raise HTTPException(404, "Media not found")
    media = db.scalar(select(MediaAsset).join(Project, Project.id == MediaAsset.project_id).where(
        MediaAsset.id == media_id, Project.owner_id == job.user_id
    ))
    if media is None:
        raise HTTPException(404, "Media not found")
    from pathlib import Path
    path = Path(media.disk_path).resolve()
    if not path.is_file() or path.stat().st_size != media.size_bytes:
        raise HTTPException(404, "Media file unavailable")
    return FileResponse(path, media_type=media.mime or "application/octet-stream",
                        filename=media.name, headers={
                            "Cache-Control": "private, no-store",
                            "X-Content-Type-Options": "nosniff",
                        })


async def _sender(websocket: WebSocket, connection_id: str) -> None:
    sent: set[str] = set()
    while True:
        with SessionLocal() as db:
            connection = db.get(BrowserConnection, connection_id)
            if connection is None:
                return
            rows = browser_bridge.next_jobs(db, connection)
            payloads = []
            for row in rows:
                params = json.loads(row.parameters_json or "{}")
                if type(params.get("media_asset_id")) is int:
                    params["media_url"] = (
                        f"/api/v1/browser-bridge/media/{row.id}?token="
                        f"{browser_bridge.media_token(row, row.timeout_seconds)}"
                    )
                account = db.get(BrowserAccount, row.account_id) if row.account_id else None
                payloads.append({
                    "type": "cancel_job" if row.state == "cancelling" else "job",
                    **job_view(row), "parameters": params,
                    "account": account_view(account) if account else None,
                    "allowed_domains": sorted(
                        DOMAINS[row.provider]
                    ),
                })
        for payload in payloads:
            key = f"{payload['type']}:{payload['job_id']}:{payload['state']}"
            if key in sent:
                continue
            await websocket.send_json(payload)
            sent.add(key)
        for payload in browser_bridge.pending_commands(connection_id):
            await websocket.send_json(payload)
        for payload in browser_bridge.cancellation_messages(connection_id):
            await websocket.send_json(payload)
        await asyncio.sleep(0.5)


@router.websocket("/ws")
async def websocket_bridge(websocket: WebSocket):
    try:
        connection_id = websocket.query_params.get("connection_id", "")
        timestamp = int(websocket.query_params.get("timestamp", "0"))
        nonce = websocket.query_params.get("nonce", "")
        signature = websocket.query_params.get("signature", "")
        with SessionLocal() as db:
            connection = browser_bridge.authenticate(
                db, connection_id, timestamp, nonce, signature
            )
            connection.status = "online"
            connection.last_heartbeat_at = now()
            db.commit()
        await websocket.accept()
        await websocket.send_json({
            "type": "connected", "connection_id": connection_id,
            "server_time": int(time.time()), "protocol_version": PROTOCOL_VERSION,
            "negotiate_capabilities": True,
        })
    except (ValueError, HTTPException):
        await websocket.close(code=4401)
        return

    sender = asyncio.create_task(_sender(websocket, connection_id))
    try:
        while True:
            payload = await websocket.receive_json()
            if not isinstance(payload, dict):
                raise ValueError("Invalid Browser Bridge message")
            if str(payload.get("type") or "").startswith("browser_command") or payload.get("type") == "browser_capabilities":
                browser_bridge.rate_check(connection_id)
                browser_bridge.apply_command_event(connection_id, payload)
            else:
                with SessionLocal() as db:
                    connection = db.get(BrowserConnection, connection_id)
                    if connection is None:
                        raise ValueError("Connection removed")
                    browser_bridge.apply_event(db, connection, payload)
            if payload.get("type") == "heartbeat":
                await websocket.send_json({"type": "heartbeat_ack", "at": int(time.time())})
            elif payload.get("type") == "job_result":
                await websocket.send_json({"type": "job_result_ack", "job_id": payload.get("job_id")})
            elif payload.get("type") in {"browser_command_result", "browser_command_error", "browser_command_sequence_result"}:
                await websocket.send_json({
                    "type": "browser_command_result_ack",
                    "command_id": payload.get("command_id"),
                })
    except (WebSocketDisconnect, ValueError, json.JSONDecodeError):
        pass
    finally:
        sender.cancel()
        browser_bridge.connection_lost(connection_id)
        with SessionLocal() as db:
            connection = db.get(BrowserConnection, connection_id)
            if connection:
                connection.status = "offline"
                active = db.scalars(select(BrowserJob).where(
                    BrowserJob.connection_id == connection_id,
                    BrowserJob.state.in_(ACTIVE_STATES - {"login_required", "awaiting_user_action"}),
                )).all()
                for row in active:
                    row.state = "waiting_for_browser"
                db.commit()
