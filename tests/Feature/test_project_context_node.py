from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from app.workflows.nodes.core import Project as project_context
from app.workflows.nodes.publish import PublicationMetadata as publication_metadata
from app.workflows.engine.Registry import discovered
from app.workflows.types.TypeRegistry import node_type_catalog
from app.workflows.engine.Validation import validate_workflow


def test_workspace_identity_reads_owner_and_project_from_run_workspace():
    workspace = Path("storage/workflows/7/42/runs/9")
    assert project_context.workspace_identity(workspace) == (7, 42)


def test_project_context_is_discovered_as_an_executable_node():
    assert "core.project_context" in discovered()
    assert any(
        item["node_type"] == "core.project_context"
        for item in node_type_catalog()
    )


def test_publication_metadata_is_a_separate_executable_node():
    assert "publish.publication_metadata" in discovered()
    project_settings = discovered()["core.project_context"].metadata()["settings"]
    assert "generate_publication_metadata" not in project_settings
    assert "publication_language" not in project_settings


def test_project_orchestration_is_never_cached_or_retried():
    node = validate_workflow([{
        "id": "project",
        "type": "core.project_context",
        "depends_on": [],
        "settings": {"project_id": 42, "element_id": "element-1"},
        "cache": True,
        "retry_limit": 5,
    }])[0]
    assert node["cache"] is False
    assert node["retry_limit"] == 0


def test_project_context_returns_owned_project(monkeypatch):
    now = datetime(2026, 1, 2, 3, 4, 5)
    project = SimpleNamespace(
        id=42,
        owner_id=7,
        name="Demo",
        width=1920,
        height=1080,
        fps=30,
        revision=3,
        created_at=now,
        updated_at=now,
    )

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def get(self, model, identifier):
            assert model is project_context.Project
            return project if identifier == 42 else None

    monkeypatch.setattr(project_context, "SessionLocal", FakeSession)
    result = project_context.ProjectNode().execute_operation(
        "core.project_context",
        {"settings": {}},
        {},
        None,
        Path("storage/workflows/7/42/runs/9"),
    )

    assert result["project"]["id"] == 42
    assert result["project"]["name"] == "Demo"
    assert result["element"] is None


def test_project_node_runs_linked_element_workflow_and_returns_video(monkeypatch):
    now = datetime(2026, 1, 2, 3, 4, 5)
    project = SimpleNamespace(
        id=42, owner_id=7, name="Demo", width=1920, height=1080,
        fps=30, revision=3, created_at=now, updated_at=now,
    )
    clip = SimpleNamespace(
        client_id="element-1", name="Render target", type="shape",
        start=10.0, duration=5.0, media_id=11, text=None, track_id=2,
        properties_json='{"workflow_id": 12}',
    )
    source = SimpleNamespace(id=11, kind="video", mime="video/mp4")
    rendered = SimpleNamespace(
        id=22, name="render.mp4", mime="video/mp4", size_bytes=1234,
        disk_path="C:/media/render.mp4",
    )
    parent_run = SimpleNamespace(id=9, workflow_id=8)
    child_run = SimpleNamespace(id=33, workflow_id=12, state="queued")
    completed_run = SimpleNamespace(id=33, workflow_id=12, state="completed", error=None)

    class FakeSession:
        def __enter__(self): return self
        def __exit__(self, *_args): return None
        def scalar(self, _query): return clip
        def get(self, model, identifier):
            if model is project_context.Project: return project
            if model is project_context.MediaAsset: return source if identifier == 11 else rendered
            if model is project_context.WorkflowRun: return parent_run if identifier == 9 else completed_run
            return None

    monkeypatch.setattr(project_context, "SessionLocal", FakeSession)
    from app.services import WorkflowExternalEvents, WorkflowService
    monkeypatch.setattr(WorkflowExternalEvents, "launch_external_event", lambda *args, **kwargs: child_run)
    monkeypatch.setattr(WorkflowExternalEvents, "publish_timeline_render", lambda run_id: {
        "run_id": run_id, "media_id": 22, "updated_clip_client_id": "element-1",
    })
    monkeypatch.setattr(WorkflowService, "process_run", lambda run_id: None)

    result = project_context.ProjectNode().execute_operation(
        "core.project_context",
        {"settings": {"project_id": 42, "element_id": "element-1"}},
        {}, None, Path("storage/workflows/7/42/runs/9"),
    )
    assert result["linked_workflow"]["run_id"] == 33
    assert result["editor"]["updated_clip_client_id"] == "element-1"
    assert result["video"]["media_id"] == 22
    assert "metadata" not in result


def test_publication_metadata_uses_linked_project_workflow(monkeypatch):
    run = SimpleNamespace(
        id=33,
        user_id=7,
        workflow_json='[{"id":"narration","type":"audio.edge_tts"}]',
    )

    class FakeSession:
        def __enter__(self): return self
        def __exit__(self, *_args): return None
        def get(self, model, identifier):
            assert model is publication_metadata.WorkflowRun
            return run if identifier == 33 else None

    monkeypatch.setattr(publication_metadata, "SessionLocal", FakeSession)
    monkeypatch.setattr(
        publication_metadata,
        "generate_metadata",
        lambda **kwargs: {
            "title": f"Run {kwargs['run_id']}",
            "description": kwargs["language"],
        },
    )

    result = publication_metadata.PublicationMetadataNode().execute_operation(
        "publish.publication_metadata",
        {
            "settings": {"language": "French"},
            "depends_on": ["project"],
        },
        {"project": {"linked_workflow": {"run_id": 33}}},
        None,
        Path("storage/workflows/7/42/runs/9"),
    )

    assert result == {
        "source_run_id": 33,
        "metadata": {"title": "Run 33", "description": "French"},
    }


def test_timeline_render_result_reads_current_database_artifact(tmp_path, monkeypatch):
    from app.services import WorkflowExternalEvents as events
    from app.services import WorkflowService

    video = tmp_path / "videos" / "final.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"rendered-video")
    run = SimpleNamespace(
        id=33,
        user_id=7,
        project_id=42,
        workflow_id=12,
        state="completed",
        workflow_json='''[
          {"id":"timeline","type":"core.timeline_trigger","settings":{"__cliptora_trigger_event":{"origin":"timeline","target_clip_client_id":"element-1"}}},
          {"id":"render","type":"video.remix_render","settings":{}}
        ]''',
    )
    media = SimpleNamespace(id=22)

    class FakeDb:
        def scalar(self, _query): return media

    monkeypatch.setattr(WorkflowService, "project_dir", lambda user_id, project_id: tmp_path / "workspace")
    monkeypatch.setattr(events, "run_media_dir", lambda workspace: tmp_path)
    monkeypatch.setattr(events, "load_artifact", lambda **kwargs: {
        "render": {
            "video_path": str(video),
            "duration": 12.5,
        }
    })

    result = events.timeline_render_result(FakeDb(), run)
    assert result is not None
    assert result["media_id"] == 22
    assert result["duration"] == 12.5
