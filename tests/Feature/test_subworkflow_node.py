from pathlib import Path
from types import SimpleNamespace

from app.workflows.engine.Registry import discovered
from app.workflows.nodes.core import Workflow as workflow_node


def test_workflow_node_is_discovered():
    assert "core.workflow" in discovered()


def test_workflow_node_executes_owned_saved_workflow(monkeypatch):
    definition = SimpleNamespace(
        id=12,
        user_id=7,
        name="Child workflow",
        nodes_json='[{"id":"manual","type":"core.manual_trigger","depends_on":[],"settings":{}}]',
    )

    class FakeSession:
        def __enter__(self): return self
        def __exit__(self, *_args): return None
        def scalar(self, _query): return definition

    monkeypatch.setattr(workflow_node, "SessionLocal", FakeSession)

    from app.workflows.engine import Engine
    monkeypatch.setattr(Engine, "run_graph", lambda *args, **kwargs: {
        "status": "completed",
        "nodes": {"manual": {"state": "completed"}},
    })

    result = workflow_node.WorkflowNode().execute_operation(
        "core.workflow",
        {"settings": {"workflow_id": 12}},
        {},
        None,
        Path("storage/workflows/7/42/runs/9"),
    )
    assert result["workflow_id"] == 12
    assert result["status"] == "completed"
