import pytest

from app.services.CredentialService import CredentialService
from app.services.WorkflowService import referenced_project_ids
from app.workflows.engine.Registry import node_metadata
from app.workflows.utils.Credentials import provider_for_node


def test_telegram_bot_token_is_sanitized_for_encrypted_storage():
    token = "123456789:abcdefghijklmnopqrstuvwxyz_123456"
    assert CredentialService.sanitize(
        "telegram", {"bot_token": token}
    ) == {"bot_token": token}


def test_invalid_telegram_bot_token_is_rejected():
    with pytest.raises(ValueError, match="valid Telegram bot token"):
        CredentialService.sanitize("telegram", {"bot_token": "bad"})


def test_telegram_trigger_declares_telegram_credentials():
    assert node_metadata()["core.telegram_trigger"]["credentials"] == [
        "telegram"
    ]


def test_telegram_trigger_accepts_telegram_credential_provider():
    assert provider_for_node({
        "type": "core.telegram_trigger",
        "settings": {"credential_id": 4},
    }) == "telegram"


def test_selected_project_node_project_is_linked_on_save():
    assert referenced_project_ids([
        {
            "type": "core.project_context",
            "settings": {"project_id": 17},
        }
    ]) == {17}
