import pytest

from app.workflows.engine.Validation import validate_workflow


def test_empty_workflow_can_be_saved_as_a_definition():
    assert validate_workflow([], allow_empty=True) == []


def test_empty_workflow_cannot_be_executed():
    with pytest.raises(
        ValueError,
        match="Add at least one node before running this workflow",
    ):
        validate_workflow([])


def test_browser_provider_accepts_named_feature_ports():
    nodes = [
        {"id": "session", "type": "pickle.load", "depends_on": [], "settings": {}},
        {"id": "tabs", "type": "browser.live_preview", "depends_on": [], "settings": {}},
        {"id": "commands", "type": "browser.commands", "depends_on": [], "settings": {}},
        {"id": "recovery", "type": "browser.error_handler", "depends_on": [], "settings": {}},
        {
            "id": "browser",
            "type": "browser.playwright",
            "depends_on": ["session", "tabs", "commands", "recovery"],
            "settings": {
                "__cliptora_ui_target_handles": {
                    "session": "browser-session",
                    "tabs": "browser-tabs",
                    "commands": "browser-commands",
                    "recovery": "browser-recovery",
                }
            },
        },
    ]

    assert len(validate_workflow(nodes)) == 5


def test_browser_provider_rejects_wrong_named_feature_port_source():
    nodes = [
        {"id": "commands", "type": "browser.commands", "depends_on": [], "settings": {}},
        {
            "id": "browser",
            "type": "browser.playwright",
            "depends_on": ["commands"],
            "settings": {
                "__cliptora_ui_target_handles": {
                    "commands": "browser-session",
                }
            },
        },
    ]

    with pytest.raises(ValueError, match="Session port"):
        validate_workflow(nodes)


def test_browser_provider_accepts_regular_workflow_input_without_typed_port():
    nodes = [
        {
            "id": "trigger",
            "type": "core.telegram_trigger",
            "depends_on": [],
            "settings": {},
        },
        {
            "id": "project",
            "type": "core.project_context",
            "depends_on": ["trigger"],
            "settings": {},
        },
        {
            "id": "browser",
            "type": "browser.playwright",
            "depends_on": ["project"],
            "settings": {"__cliptora_ui_target_handles": {}},
        },
    ]

    validated = validate_workflow(nodes)

    browser = next(node for node in validated if node["id"] == "browser")
    assert browser["depends_on"] == ["project"]
    assert browser["settings"]["__cliptora_ui_target_handles"] == {}
