"""Shared schema-driven credential resolution for workflow nodes."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from app.core.Database import SessionLocal
from app.services.CredentialService import CredentialService


_owner: ContextVar[int | None] = ContextVar(
    "cliptora_workflow_owner",
    default=None,
)

_active: ContextVar[tuple[str, dict] | None] = ContextVar(
    "cliptora_workflow_credentials",
    default=None,
)


BROWSER_PROVIDERS = frozenset({
    "youtube",
    "tiktok",
    "instagram",
    "facebook",
})


def credential_metadata(node: dict) -> dict:
    """Read the trusted credential contract from the node registry."""

    from app.workflows.engine.Registry import discovered

    node_type = str(node.get("type") or "")
    definition = discovered().get(node_type)

    if definition is None:
        return {}

    return definition.metadata()


def matches_condition(
    condition: dict | None,
    settings: dict,
) -> bool:
    """Evaluate declarative credential conditions."""

    if condition is None:
        return True

    if not isinstance(condition, dict):
        raise ValueError("Invalid credential condition")

    for key, expected in condition.items():
        actual = settings.get(key)

        if isinstance(expected, list):
            if actual not in expected:
                return False

        elif actual != expected:
            return False

    return True


def credential_contract(node: dict) -> dict:
    """Resolve the effective credential contract for a node."""

    metadata = credential_metadata(node)

    settings = {
        **(metadata.get("settings") or {}),
        **(node.get("settings") or {}),
    }

    providers = tuple(dict.fromkeys(
        provider.strip().lower()
        for provider in (metadata.get("credentials") or [])
        if isinstance(provider, str) and provider.strip()
    ))

    enabled = bool(providers) and matches_condition(
        metadata.get("credential_visible_if"),
        settings,
    )

    required = enabled and bool(
        metadata.get("credential_required", False)
    )

    provider_from = metadata.get(
        "credential_provider_from",
        "provider",
    )

    provider = None

    if enabled:
        if len(providers) == 1:
            provider = providers[0]

        elif len(providers) > 1:
            configured = str(
                settings.get(provider_from) or ""
            ).strip().lower()

            if configured in providers:
                provider = configured

    return {
        "providers": providers,
        "provider": provider,
        "enabled": enabled,
        "required": required,
        "credential_id": settings.get("credential_id"),
    }


def provider_for_node(node: dict) -> str | None:
    """Compatibility interface used by workflow validation."""

    return credential_contract(node)["provider"]


def validate_credential_reference(node: dict) -> dict:
    """Validate the reference against the trusted node contract."""

    contract = credential_contract(node)

    ident = contract["credential_id"]
    provider = contract["provider"]

    if not contract["enabled"]:
        return contract

    if ident is None:
        if contract["required"]:
            raise ValueError(
                "A credential is required for this node"
            )

        return contract

    if type(ident) is not int or ident < 1:
        raise ValueError("Invalid credential reference")

    if provider is None:
        raise ValueError(
            "Select a supported credential provider"
        )

    return contract


@contextmanager
def execution_owner(user_id: int):
    """Bind the authenticated owner to the execution context."""

    if type(user_id) is not int or user_id < 1:
        raise ValueError("Invalid workflow owner")

    token = _owner.set(user_id)

    try:
        yield
    finally:
        _owner.reset(token)


@contextmanager
def bind_for_node(node: dict):
    """Resolve and isolate credentials for one node execution."""

    contract = validate_credential_reference(node)

    ident = contract["credential_id"]
    provider = contract["provider"]

    if not contract["enabled"] or ident is None:
        token = _active.set(None)

        try:
            yield
        finally:
            _active.reset(token)

        return

    user_id = _owner.get()

    if user_id is None:
        raise ValueError(
            "Credential execution requires "
            "an authenticated workflow owner"
        )

    if provider in BROWSER_PROVIDERS:
        # Browser credentials remain isolated.
        # Publishing services must validate ownership
        # before decrypting their browser credentials.

        token = _active.set(None)

        try:
            yield
        finally:
            _active.reset(token)

        return

    with SessionLocal() as db:
        value = CredentialService().resolve(
            db,
            user_id,
            ident,
            provider,
        )

    token = _active.set((provider, value))

    try:
        yield
    finally:
        _active.reset(token)


def credential_field(
    provider: str,
    key: str,
    default: Any = None,
):
    """Read a field from the current node credential."""

    active = _active.get()

    if active is None or active[0] != provider:
        return default

    return active[1].get(key, default)


def api_key(provider: str) -> str:
    """Return the API key for the active provider."""

    value = credential_field(
        provider,
        "api_key",
    )

    if not isinstance(value, str) or not value:
        raise ValueError(
            f"{provider.title()} credential not configured. "
            "Select one in the node settings."
        )

    return value