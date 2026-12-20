
"""HTTP v1 route group; keeps existing /api/v1 contracts."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.http.controllers.AuthController import router as auth_router
from app.http.controllers.UsersController import router as users_router
from app.http.controllers.ProjectsController import router as projects_router
from app.http.controllers.MediaController import router as media_router
from app.http.controllers.TimelineController import router as timeline_router
from app.http.controllers.LibraryController import router as library_router
from app.http.controllers.CommandsController import router as commands_router

from app.http.controllers.WorkflowArtifactController import (
    router as workflow_artifact_router,
)
from app.http.controllers.WorkflowController import (
    router as workflow_router,
)
from app.http.controllers.CredentialsController import (
    router as credentials_router,
)
from app.http.controllers.WorkflowExternalController import (
    router as workflow_external_router,
)
from app.http.controllers.BrowserBridgeController import (
    router as browser_bridge_router,
)
from app.http.controllers.TelegramAssistantController import (
    router as telegram_assistant_router,
)

from app.core.Security import current_user
from app.workflows.engine.ListNodes import get_nodes, get_families
from app.services.GeneralAIModels import discover_models


router = APIRouter(prefix="/api/v1")


for child in (
    auth_router,
    users_router,
    projects_router,
    timeline_router,
    media_router,
    library_router,
    commands_router,
    workflow_artifact_router,
    workflow_router,
    credentials_router,
    workflow_external_router,
    browser_bridge_router,
    telegram_assistant_router,
):
    router.include_router(child)


@router.get("/workflow-node-list", tags=["Workflows"])
def workflow_node_list():
    return {"nodes": get_nodes()}


@router.get("/workflow-node-families", tags=["Workflows"])
def workflow_node_families():
    return {"families": get_families()}


class WorkflowTypeCompatibilityRequest(BaseModel):
    source_type: str = Field(min_length=1, max_length=128)
    target_type: str = Field(min_length=1, max_length=128)
    source_path: str = Field(default="", max_length=240)
    target_path: str = Field(default="", max_length=240)


@router.get("/workflow-type-catalog", tags=["Workflows"])
def workflow_type_catalog():
    from app.workflows.engine.Registry import node_metadata
    from app.workflows.types.TypeRegistry import node_type_catalog

    entries = node_type_catalog(
        node_metadata(),
        include_unknown=True,
    )

    return {
        "version": 3,
        "nodes": entries,
        "total_nodes": len(entries),
        "declared_contract_nodes": sum(
            row["contract_status"] == "declared"
            for row in entries
        ),
    }


@router.post("/workflow-type-compatibility", tags=["Workflows"])
def workflow_type_compatibility(
    body: WorkflowTypeCompatibilityRequest,
):
    from app.workflows.types.TypeEngine import TypeContractError
    from app.workflows.types.TypeRegistry import (
        registered_connection_report,
    )

    try:
        return registered_connection_report(
            body.source_type,
            body.target_type,
            source_path=body.source_path,
            target_path=body.target_path,
        )
    except (TypeContractError, ValueError) as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


@router.get(
    "/ai-models",
    tags=["AI Models"],
    dependencies=[Depends(current_user)],
)
def available_ai_models(
    provider: str = Query(
        default="qwen",
        pattern="^(qwen|jais|translategemma)$",
    ),
    source: str = Query(
        default="local",
        pattern="^(local|api)$",
    ),
):
    try:
        models = discover_models(provider, source)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return {
        "provider": provider,
        "source": source,
        "models": [
            {
                "id": item["id"],
                "name": item["name"],
                "source": item["source"],
                "size_bytes": item.get("size_bytes"),
            }
            for item in models
        ],
        "total": len(models),
    }
