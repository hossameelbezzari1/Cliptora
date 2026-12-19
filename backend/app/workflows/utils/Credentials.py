"""Per-run, per-node credential resolution. Nothing is injected into os.environ."""
from __future__ import annotations
from contextlib import contextmanager
from contextvars import ContextVar
from app.core.Database import SessionLocal
from app.services.CredentialService import CredentialService

_owner: ContextVar[int|None] = ContextVar('cliptora_workflow_owner',default=None)
_active: ContextVar[tuple[str,dict]|None] = ContextVar('cliptora_workflow_credentials',default=None)

def provider_for_node(node: dict) -> str | None:
    """Resolve credentials from registered Python node metadata."""

    from app.workflows.engine.Registry import discovered

    node_type = str(node.get("type") or "")
    settings = node.get("settings") or {}

    definition = discovered().get(node_type)

    if definition is None:
        return None

    metadata = definition.metadata()

    # Preserve legacy behavior only when metadata is undeclared.
    if "credentials" not in metadata:
        return _legacy_provider_for_node(node)

    providers = tuple(dict.fromkeys(
        item.strip().lower()
        for item in (metadata.get("credentials") or [])
        if isinstance(item, str) and item.strip()
    ))

    if not providers:
        return None

    # A single declared provider is authoritative.
    if len(providers) == 1:
        return providers[0]

    # Multi-provider nodes use their configured provider.
    defaults = metadata.get("settings") or {}

    configured = str(
        settings.get("provider")
        or settings.get("mode")
        or defaults.get("provider")
        or defaults.get("mode")
        or ""
    ).strip().lower()

    if configured:
        return configured if configured in providers else None

    # Preserve existing provider selection for legacy nodes.
    legacy = _legacy_provider_for_node(node)

    if legacy in providers:
        return legacy

    return None


def _legacy_provider_for_node(node:dict)->str|None:
    settings=node.get('settings') or {}
    node_type=str(node.get('type') or '')
    # TELEGRAPH_PHASE9_RUNTIME
    if node_type in (
        'telegraph.create_account',
        'telegraph.get_page',
        'telegraph.get_views',
    ):
        return None
    if node_type.startswith('telegraph.'):
        return 'telegraph'
    # TELETHON_PHASE8_PROVIDER
    if node_type.startswith('telethon.'):return 'telethon'
    if node_type in ('ai.gemini', 'video.clip_voiceover_sync'):return 'gemini'
    if node_type=='ai.ollama':return 'ollama'
    if node_type == 'ai.agent_tools':return 'telegram'
    if node_type == 'ai.window_memory':return 'telegram' if settings.get('credential_id') else None
    if node_type in ('ai.openai','ai.agent'):return 'openai'
    if node_type=='core.telegram_trigger' or node_type.startswith('telegram.'):return 'telegram'
    if node_type.startswith('publish.youtube_'):return 'youtube'
    if node_type.startswith('publish.tiktok_'):return 'tiktok'
    if node_type.startswith('publish.instagram_'):return 'instagram'
    if node_type.startswith('publish.facebook_'):return 'facebook'
    if node_type in ('ai.highlights','ai.summary') and settings.get('mode')=='gemini':return 'gemini'
    if node_type.startswith('ai.'):return str(settings.get('provider') or 'openai').lower()
    return None

@contextmanager
def execution_owner(user_id:int):
    token=_owner.set(user_id)
    try:yield
    finally:_owner.reset(token)

@contextmanager
def bind_for_node(node:dict):
    settings=node.get('settings') or {}
    ident=settings.get('credential_id')
    provider=provider_for_node(node)
    if ident is None:
        token=_active.set(None)
        try:yield
        finally:_active.reset(token)
        return
    user_id=_owner.get()
    if user_id is None:raise ValueError('Credential execution requires an authenticated workflow owner')
    if provider in ('youtube','tiktok','instagram','facebook'):
        # Browser credentials are decrypted only by the publishing node after
        # it validates ownership and provider. Never expose their snapshot as
        # an API-key-style active credential.
        token=_active.set(None)
        try:yield
        finally:_active.reset(token)
        return
    if type(ident) is not int or ident<1 or provider not in ('gemini','openai','ollama','telegram','telethon', 'telegraph'):
        raise ValueError('Invalid credential reference or node provider')
    with SessionLocal() as db:
        value=CredentialService().resolve(db,user_id,ident,provider)
    token=_active.set((provider,value))
    try:yield
    finally:_active.reset(token)

def credential_field(provider:str,key:str,default=None):
    active=_active.get()
    if active is None or active[0]!=provider:
        return default
    return active[1].get(key,default)

def api_key(provider:str)->str:
    value=credential_field(provider,'api_key')
    if not isinstance(value,str) or not value:
        raise ValueError(f'{provider.title()} credential not configured. Select one in the node settings.')
    return value
