from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace

from app.workflows.engine.Registry import node_metadata
from app.workflows.engine.Validation import validate_workflow
from app.workflows.nodes.publish import YouTube
from app.workflows.nodes.browser.BrowserBridgeNodeBase import _upstream_media_id


def test_youtube_node_is_private_and_side_effects_are_not_retried():
    metadata = node_metadata()["publish.youtube_upload"]
    assert metadata["credentials"] == ["youtube"]
    assert metadata["settings"]["connection_method"] == "browser_bridge"
    assert metadata["settings"]["visibility"] == "private"

    nodes = validate_workflow([{
        "id": "youtube",
        "type": "publish.youtube_upload",
        "depends_on": [],
        "settings": metadata["settings"],
        "retry_limit": 3,
        "cache": True,
    }])
    assert nodes[0]["retry_limit"] == 0
    assert nodes[0]["cache"] is False


def test_bridge_media_id_resolves_from_project_video_path():
    outputs = {
        "project": {
            "media_id": 868,
            "video_path": "C:/project/render.mp4",
            "video": {"media_id": 868},
        }
    }

    assert _upstream_media_id(outputs, "project.video_path") == 868


def test_youtube_node_uploads_only_project_owned_media(tmp_path, monkeypatch):
    workdir = tmp_path / "1" / "5" / "runs" / "99"
    workdir.mkdir(parents=True)
    video = tmp_path / "render.mp4"
    video.write_bytes(b"video")
    media = SimpleNamespace(
        id=22,
        project_id=5,
        disk_path=str(video.resolve()),
        kind="video",
        name="render.mp4",
    )

    class FakeDb:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def scalar(self, _query):
            return media

    monkeypatch.setattr(YouTube, "SessionLocal", lambda: FakeDb())
    monkeypatch.setattr(
        YouTube.CredentialService,
        "load_browser",
        lambda self, db, owner_id, credential_id: (
            SimpleNamespace(
                provider="youtube",
                auth_type="browser_session",
            ),
            {"provider": "youtube"},
        ),
    )

    @contextmanager
    def restored(provider, snapshot, visible=False):
        assert provider == "youtube"
        assert visible is False
        yield object()

    monkeypatch.setattr(YouTube.browser_sessions, "restored_driver", restored)
    monkeypatch.setattr(
        YouTube,
        "upload_video",
        lambda driver, **kwargs: {
            "status": "uploaded",
            "url": "https://youtu.be/abc12345",
            "youtube_video_id": "abc12345",
        },
    )

    result = YouTube.YouTubeNode().execute_operation(
        "publish.youtube_upload",
        {
            "id": "youtube",
            "settings": {
                "credential_id": 7,
                "video_path": "project.video_path",
                "title": "Rendered video",
                "description": "",
                "visibility": "private",
                "made_for_kids": False,
                "browser_visible": False,
                "timeout_seconds": 900,
            },
        },
        {"project": {"video_path": str(video.resolve())}},
        None,
        workdir,
    )

    assert result["status"] == "uploaded"
    assert result["media_id"] == 22
    assert result["visibility"] == "private"


def test_youtube_node_infers_bridge_from_legacy_missing_connection_method(
    tmp_path, monkeypatch,
):
    workdir = tmp_path / "1" / "5" / "runs" / "99"
    workdir.mkdir(parents=True)
    credential = SimpleNamespace(id=40, auth_type="browser_bridge")

    class FakeDb:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def scalar(self, _query):
            return credential

    captured = {}
    monkeypatch.setattr(YouTube, "SessionLocal", lambda: FakeDb())

    def dispatch(**kwargs):
        captured.update(kwargs)
        return {"status": "completed", "url": "https://youtu.be/example"}

    monkeypatch.setattr(YouTube, "dispatch_bridge_operation", dispatch)
    result = YouTube.YouTubeNode().execute_operation(
        "publish.youtube_upload",
        {
            "id": "youtube",
            "settings": {
                "credential_id": 40,
                "video_path": "project.video_path",
                "title": "Rendered video",
                "visibility": "private",
            },
        },
        {"project": {"video_path": "C:/project/render.mp4"}},
        None,
        workdir,
    )

    assert result["status"] == "completed"
    assert captured["provider"] == "youtube"
    assert captured["operation"] == "upload_video"
    assert captured["media_input"] == "project.video_path"
