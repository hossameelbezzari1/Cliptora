import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.Credential import Credential
from app.services import WorkflowFormOptions as options
from app.workflows.nodes.FormTrigger import FormTriggerNode, validate_submission


def test_legacy_telegram_toggle_and_explicit_override():
    fields = [
        {"name": "telegram_chat_id", "type": "text", "required": True},
        {"name": "notify_telegram", "type": "toggle", "default": False},
    ]
    assert validate_submission(fields, {"telegram_chat_id": "stale"}) == {"notify_telegram": False}
    with pytest.raises(ValueError, match="required"):
        validate_submission(fields, {"notify_telegram": True})
    values = {"notify_telegram": True, "telegram_chat_id": "42"}
    assert validate_submission(fields, values) == values
    fields[0]["disabled_if"] = None
    assert validate_submission(fields, {"telegram_chat_id": "42"})["telegram_chat_id"] == "42"


def test_disabled_fields_skip_validation_options_and_defaults_in_test_mode(tmp_path):
    fields = [
        {"name": "channel", "type": "select", "required": True, "option_source": "youtube_pickle_accounts",
         "disabled_if": {"custom": False}, "default": "old"},
        {"name": "custom", "type": "checkbox", "default": True, "disabled_if": {"auto": True}},
        {"name": "auto", "type": "checkbox", "default": True},
    ]
    values = {"channel": "stale", "custom": True}
    assert validate_submission(fields, values, resolve_options=lambda _: pytest.fail("unexpected lookup")) == {"auto": True}
    result = FormTriggerNode().execute_operation(
        "core.form_trigger", {"settings": {"test_mode": True, "fields": fields, "test_values": values}},
        {}, None, tmp_path,
    )
    assert result["data"] == {"auto": True}
    with pytest.raises(ValueError, match="invalid selection"):
        validate_submission(fields, {"auto": False})
    with pytest.raises(ValueError, match="Unknown form fields"):
        validate_submission(fields, {"other": 1})
    fields[2]["disabled_if"] = {"custom": True}
    with pytest.raises(ValueError, match="Circular"):
        validate_submission(fields, {})


@pytest.mark.parametrize(("name", "kind"), [("topics", "tags"), ("tags", "text"), ("hashtags", "text")])
def test_tags_as_comma_separated_text(name, kind):
    fields = [{"name": name, "type": kind, "required": True}]
    result = validate_submission(fields, {name: "Film, two words\nfilm، فن ، , "})
    assert result[name] == "Film, two words, فن"
    assert validate_submission(fields, result) == result
    for invalid in [" , , ", ["array"], "x" * 20001]:
        with pytest.raises(ValueError):
            validate_submission(fields, {name: invalid})


def test_dynamic_youtube_choice_validated_and_frozen_for_worker(monkeypatch, tmp_path):
    monkeypatch.setattr(options, "storage_roots", lambda: [tmp_path])
    (tmp_path / "youtube_demo.pkl").touch()
    (tmp_path / "youtube_other.pkl").touch()
    fields = [{"name": "account", "type": "select", "option_source": "youtube_pickle_accounts"}]
    values = {"account": "demo"}
    result = options.validate_run_form(fields, values, None, 1)
    assert fields[0]["options"] == ["demo"]
    assert validate_submission(fields, result) == values
    with pytest.raises(ValueError, match="invalid selection"):
        options.validate_run_form(fields, {"account": "unknown"}, None, 1)


def test_database_choices_respect_owner_and_ignore_forged_static_options():
    engine = create_engine("sqlite://")
    Credential.__table__.create(engine)
    with Session(engine) as db:
        db.add_all(Credential(user_id=i, name=f"choice-{i}", provider="test", encrypted_data="") for i in (1, 2))
        db.flush()
        source = {"type": "database", "table": "credentials", "label_column": "name", "value_column": "name"}
        fields = [{"name": "choice", "type": "select", "option_source": source, "options": ["choice-2"]}]
        with pytest.raises(ValueError, match="invalid selection"):
            options.validate_run_form(fields, {"choice": "choice-2"}, db, 1)
        assert options.validate_run_form(fields, {"choice": "choice-1"}, db, 1) == {"choice": "choice-1"}
