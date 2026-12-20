"""Private form drafts are independent of workflow versions and execution history."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MediaAsset, Project, WorkflowDefinition, WorkflowFormDraft, WorkflowProjectLink
from app.workflows.nodes.FormTrigger import FIELD_TYPES, FORM_TYPE, UPLOAD_TYPES


_SECRET = re.compile(r"password|passphrase|secret|token|api[_-]?key", re.I)


def _form(db: Session, user_id: int, project_id: int, workflow_id: int, node_id: str, *, writing=False):
    query = (
        select(WorkflowProjectLink.id, WorkflowDefinition.nodes_json)
        .join(WorkflowDefinition, WorkflowDefinition.id == WorkflowProjectLink.workflow_id)
        .join(Project, Project.id == WorkflowProjectLink.project_id)
        .where(
            WorkflowProjectLink.user_id == user_id, WorkflowDefinition.user_id == user_id,
            Project.owner_id == user_id, WorkflowProjectLink.project_id == project_id,
            WorkflowProjectLink.workflow_id == workflow_id,
        )
    )
    # Serialize the first insert as well as subsequent updates for this link.
    row = db.execute(query.with_for_update() if writing else query).first()
    if row is None:
        raise HTTPException(404, "Workflow not found in this project")
    link_id, nodes_json = row
    node = next((n for n in json.loads(nodes_json)
                 if n.get("id") == node_id and n.get("type") == FORM_TYPE), None)
    if node is None:
        raise HTTPException(404, "Form trigger not found")

    types = {}
    for field in (node.get("settings") or {}).get("fields") or []:
        if not isinstance(field, dict):
            continue
        name = field.get("name")
        if not isinstance(name, str) or _SECRET.search(name):
            continue
        kind = field.get("type", "text")
        if kind == "toggle":
            kind = "checkbox"
        if kind == "text" and name in ("tags", "hashtags"):
            kind = "tags"
        if kind == "text" and name == "account_name" and field.get("label") == "YouTube Account":
            kind = "select"
        if isinstance(kind, str) and kind in FIELD_TYPES:
            types[name] = kind
    return (link_id, node_id), types


def project_uploads(db: Session, project_id: int, references: dict) -> dict:
    """Rebuild upload metadata from accessible, still present project assets."""
    if not references:
        return {}
    assets = {asset.id: asset for asset in db.scalars(select(MediaAsset).where(
        MediaAsset.project_id == project_id,
        MediaAsset.id.in_([item["media_id"] for item in references.values()]),
    ))}
    from app.workflows.storage.MediaStorage import resolve_stored_path

    result = {}
    for name, ref in references.items():
        asset = assets.get(ref["media_id"])
        if (asset and asset.kind == ref["kind"] and asset.size_bytes > 0
                and resolve_stored_path(asset.disk_path).is_file()):
            result[name] = {
                "media_id": asset.id, "kind": asset.kind, "name": asset.name,
                "mime": asset.mime, "size_bytes": asset.size_bytes,
            }
    return result


def load_draft(db: Session, user_id: int, project_id: int, workflow_id: int, node_id: str) -> dict:
    key, types = _form(db, user_id, project_id, workflow_id, node_id)
    draft = db.get(WorkflowFormDraft, key)
    if not draft:
        return {}
    values, references = {}, {}
    for name, item in draft.fields.items():
        if types.get(name) != item["kind"]:
            continue
        if item["kind"] in UPLOAD_TYPES:
            references[name] = item
        else:
            values[name] = item["value"]
    return {**values, **project_uploads(db, project_id, references)}


def save_draft(db: Session, user_id: int, project_id: int, workflow_id: int, node_id: str, values: dict):
    key, types = _form(db, user_id, project_id, workflow_id, node_id, writing=True)
    fields, references = {}, {}
    # Partial input is valid here, including empty required fields and unfinished URLs.
    for name, value in values.items():
        kind = types.get(name)
        if not kind:
            continue
        if kind in UPLOAD_TYPES:
            if value is None:
                continue
            media_id = value.get("media_id") if isinstance(value, dict) else None
            if type(media_id) is not int or not 0 < media_id <= 2**31 - 1:
                raise HTTPException(422, f"Invalid upload for {name}.")
            references[name] = {"kind": kind, "media_id": media_id}
            continue
        if kind == "checkbox":
            valid = isinstance(value, bool)
        elif kind == "number":
            valid = value is None or (type(value) in (int, float) and abs(value) <= sys.float_info.max)
        else:
            valid = isinstance(value, str) and len(value) <= 20000
        if not valid:
            raise HTTPException(422, f"Invalid draft value for {name}.")
        fields[name] = {"kind": kind, "value": value}
    if len(project_uploads(db, project_id, references)) != len(references):
        raise HTTPException(422, "An uploaded file is no longer available. Remove or replace it.")
    fields.update(references)
    if len(json.dumps(fields, ensure_ascii=False).encode("utf-8")) > 120000:
        raise HTTPException(422, "Form draft is too large.")

    draft = db.get(WorkflowFormDraft, key, with_for_update=True)
    if not fields:
        if draft:
            db.delete(draft)
    elif draft:
        draft.fields = fields
    else:
        db.add(WorkflowFormDraft(project_link_id=key[0], node_id=node_id, fields=fields))
    db.commit()
