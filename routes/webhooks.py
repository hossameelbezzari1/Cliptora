"""External webhook route group (isolated from authenticated API routes)."""

from fastapi import APIRouter


router = APIRouter(prefix="/api/v1/webhooks", tags=["Webhooks"])
