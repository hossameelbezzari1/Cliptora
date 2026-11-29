import pytest

from app.workflows.Validation import validate_workflow


def test_empty_workflow_can_be_saved_as_a_definition():
    assert validate_workflow([], allow_empty=True) == []


def test_empty_workflow_cannot_be_executed():
    with pytest.raises(
        ValueError,
        match="Add at least one node before running this workflow",
    ):
        validate_workflow([])
