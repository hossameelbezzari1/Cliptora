"""Use the same allowed choices in the form UI and at execution time."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import String, cast, select
from sqlalchemy.orm import Session

from app.models.BrowserAccount import BrowserAccount
from app.models.Credential import Credential
from app.services.WorkflowFormDrafts import project_uploads
from app.workflows.nodes.FormTrigger import UPLOAD_TYPES, validate_submission
from app.workflows.nodes.browser.Pickle import normalize_name, storage_roots


FORM_SOURCES = {
    "browser_accounts": (BrowserAccount, ("id", "account_name", "provider", "channel_name", "username", "session_status")),
    "credentials": (Credential, ("id", "name", "provider", "auth_type")),
}


def database_options(body: dict, db: Session, user_id: int) -> list[dict[str, str]]:
    table = body.get("table")
    if not isinstance(table, str) or table not in FORM_SOURCES:
        raise HTTPException(400, "Unsupported data source")
    model, columns = FORM_SOURCES[table]
    owner = getattr(model, "user_id", None)
    if owner is None:
        raise HTTPException(403, "Data source ownership is not configured")

    def column(name):
        if not isinstance(name, str) or name not in columns:
            raise HTTPException(400, "Unsupported column")
        return getattr(model, name)

    label = column(body.get("label_column"))
    value = column(body.get("value_column"))
    query = select(label, value).where(owner == user_id)
    filters = body.get("filters", [])
    if not isinstance(filters, list) or len(filters) > 20:
        raise HTTPException(400, "Invalid filters")
    for item in filters:
        if not isinstance(item, dict) or not isinstance(item.get("value"), str):
            raise HTTPException(400, "Invalid filter")
        field = cast(column(item.get("column")), String)
        text = item["value"]
        op = item.get("operator")
        if op == "eq":
            query = query.where(field == text)
        elif op == "ne":
            query = query.where(field != text)
        elif op == "contains":
            query = query.where(field.contains(text, autoescape=True))
        else:
            raise HTTPException(400, "Unsupported operator")
    options, seen = [], set()
    for label_value, raw in db.execute(query.order_by(label, value).limit(1000)).all():
        if raw is None or not str(raw) or str(raw) in seen:
            continue
        seen.add(str(raw))
        options.append({"label": str(label_value if label_value is not None else raw), "value": str(raw)})
    return options


def youtube_options() -> list[dict[str, str]]:
    accounts = set()
    for root in storage_roots():
        for path in root.glob("youtube_*.pkl"):
            if path.is_symlink() or not path.is_file():
                continue
            name = path.stem.removeprefix("youtube_")
            try:
                if normalize_name(name) == name:
                    accounts.add(name)
            except ValueError:
                continue
    return [{"label": name, "value": name} for name in sorted(accounts)]


def validate_run_form(fields: list, values: dict, db: Session, user_id: int, project_id: int | None = None) -> dict:
    def resolve(source):
        if source == "youtube_pickle_accounts":
            return youtube_options()
        if isinstance(source, dict) and source.get("type") == "database":
            return database_options(source, db, user_id)
        raise ValueError("Unsupported form option source.")

    result = validate_submission(fields, values, resolve_options=resolve)
    uploads = {field["name"]: result[field["name"]] for field in fields
               if field.get("type") in UPLOAD_TYPES and result.get(field["name"])}
    if uploads:
        available = project_uploads(db, project_id, uploads) if project_id is not None else {}
        if available.keys() != uploads.keys():
            raise ValueError("An uploaded file is no longer available. Remove or replace it.")
        result.update(available)
    # The worker revalidates the run snapshot. Only freeze the authorized selection,
    # never the full list of accounts or credentials in the user's workspace.
    for field in fields:
        if field.get("type") == "select" and field.get("option_source"):
            selected = result.get(field["name"])
            field["options"] = [selected] if selected is not None else []
    return result
