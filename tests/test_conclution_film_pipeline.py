from __future__ import annotations

import sys
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.telegram.MetadataResolver import MetadataResolver
from app.workflows.nodes.FormTrigger import validate_submission
from app.workflows.nodes.core.UnifiedInput import UnifiedInputNode
from app.workflows.nodes.publish import PublishingPipeline as pipeline
from app.workflows.nodes.publish.PublishingPipeline import PublishingPipelineNode


def media(media_id: int, kind: str) -> dict:
    return {
        "media_id": media_id, "name": f"asset-{media_id}", "kind": kind,
        "mime": f"{kind}/mp4" if kind == "video" else "image/jpeg",
        "size_bytes": 1234,
    }


def test_form_file_fields_validate_real_uploaded_media_descriptors():
    fields = [
        {"name": "video_upload", "label": "Video", "type": "video", "required": True},
        {"name": "thumbnail_upload", "label": "Thumbnail", "type": "image", "required": False},
    ]
    result = validate_submission(fields, {
        "video_upload": media(7, "video"),
        "thumbnail_upload": media(8, "image"),
    })
    assert result["video_upload"]["media_id"] == 7
    assert result["thumbnail_upload"]["kind"] == "image"
    with pytest.raises(ValueError, match="uploaded"):
        validate_submission(fields, {"video_upload": "C:/unsafe/movie.mp4"})


def test_telegram_attachments_are_normalized_into_shared_input(tmp_path):
    result = UnifiedInputNode().execute_operation(
        "core.unified_input", {}, {
            "agent": {"workflow_input": {
                "ready": True, "confirmed": True, "values": {"movie_title": "Arrival"},
                "telegram": {"chat_id": 42},
                "attachments": [
                    {"type": "video", "media_id": 10, "filename": "movie.mp4", "mime_type": "video/mp4", "size_bytes": 2000},
                    {"type": "photo", "media_id": 11, "filename": "cover.jpg", "mime_type": "image/jpeg", "size_bytes": 1000},
                ],
            }},
            "form": {"trigger": "form", "submitted": False, "inactive": True, "data": {}},
        }, None, tmp_path,
    )
    assert result["values"]["video_upload"]["media_id"] == 10
    assert result["values"]["thumbnail_upload"]["media_id"] == 11
    assert [item["kind"] for item in result["attachments"]] == ["video", "image"]


def test_authorized_source_url_requires_https_allowlist_and_public_dns(monkeypatch):
    monkeypatch.setattr(pipeline.socket, "getaddrinfo", lambda *_args, **_kwargs: [
        (2, 1, 6, "", ("93.184.216.34", 443)),
    ])
    assert pipeline._public_url(
        "https://archive.org/download/movie/movie.mp4", ["archive.org"],
    ).endswith("movie.mp4")
    with pytest.raises(ValueError, match="not authorized"):
        pipeline._public_url("https://example.com/movie.mp4", ["archive.org"])
    monkeypatch.setattr(pipeline.socket, "getaddrinfo", lambda *_args, **_kwargs: [
        (2, 1, 6, "", ("127.0.0.1", 443)),
    ])
    with pytest.raises(ValueError, match="private"):
        pipeline._public_url("https://archive.org/movie.mp4", ["archive.org"])


def test_failed_download_reports_transport_error(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "workspace_identity", lambda _workdir: (1, 5))
    monkeypatch.setattr(pipeline, "project_media_dir", lambda *_args: tmp_path)

    class Opener:
        def open(self, *_args, **_kwargs):
            raise urllib.error.URLError("network down")

    monkeypatch.setattr(pipeline.urllib.request, "build_opener", lambda *_args: Opener())
    with pytest.raises(RuntimeError, match="network down"):
        pipeline._download_video("https://archive.org/movie.mp4", tmp_path, 10)


def test_import_media_selects_only_active_or_branch(monkeypatch, tmp_path):
    path = tmp_path / "movie.mp4"
    path.write_bytes(b"video")
    asset = SimpleNamespace(id=7, name="movie.mp4", kind="video", mime="video/mp4", size_bytes=5)
    monkeypatch.setattr(pipeline, "_owned_asset", lambda *_args: (asset, path))
    monkeypatch.setattr(pipeline, "probe", lambda _path: {"width": 1920, "duration": 90})
    result = PublishingPipelineNode().execute_operation(
        "media.import_input", {"settings": {"dependency_mode": "any"}},
        {"uploaded": {**media(7, "video"), "source": "uploaded"}}, None, tmp_path,
    )
    assert result["selected_media"] is True
    assert result["source"] == "uploaded"
    with pytest.raises(ValueError, match="Multiple video source branches"):
        PublishingPipelineNode().execute_operation(
            "media.import_input", {"settings": {}},
            {"one": media(7, "video"), "two": media(8, "video")}, None, tmp_path,
        )


def test_thumbnail_priority_skips_generation_when_supplied(monkeypatch, tmp_path):
    path = tmp_path / "cover.jpg"
    path.write_bytes(b"jpeg")
    asset = SimpleNamespace(id=8, name="cover.jpg", kind="image", mime="image/jpeg", size_bytes=4)
    monkeypatch.setattr(pipeline, "_owned_asset", lambda *_args: (asset, path))
    result = PublishingPipelineNode().execute_operation(
        "media.resolve_thumbnail", {"settings": {"search_enabled": True, "enable_generation": True}},
        {"unified": {"active_trigger": "form", "values": {"thumbnail_upload": media(8, "image")}}},
        None, tmp_path,
    )
    assert result["source"] == "supplied"
    assert result["generated"] is False
    assert result["priority"] == 1


def test_thumbnail_frame_extraction_is_real_fallback(monkeypatch, tmp_path):
    video = tmp_path / "movie.mp4"
    video.write_bytes(b"video")
    monkeypatch.setattr(pipeline, "workspace_identity", lambda _workdir: (1, 5))
    monkeypatch.setattr(pipeline, "project_media_dir", lambda *_args: tmp_path)
    monkeypatch.setattr(pipeline, "probe", lambda _path: {"width": 1280, "duration": 100})
    monkeypatch.setattr(pipeline.shutil, "which", lambda _name: "ffmpeg")

    def run(command, **_kwargs):
        Path(command[-1]).write_bytes(b"x" * 1200)
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(pipeline.subprocess, "run", run)
    registered = SimpleNamespace(id=12, name="frame.jpg", kind="image", mime="image/jpeg", size_bytes=1200)
    monkeypatch.setattr(pipeline, "_register_download", lambda *_args, **_kwargs: registered)
    result = PublishingPipelineNode().execute_operation(
        "media.resolve_thumbnail", {"settings": {"search_enabled": False, "frame_fallback": True, "frame_position": 0.25}},
        {"unified": {"active_trigger": "form", "values": {}}, "project": {"video_path": str(video)}},
        None, tmp_path,
    )
    assert result["source"] == "video_frame"
    assert result["generated"] is True


def test_metadata_smart_merge_preserves_user_values_and_generates_only_missing():
    generated_fields = []

    def generate(fields, _context):
        generated_fields.extend(fields)
        return {"description": "وصف", "tags": ["film"]}

    result = MetadataResolver.resolve(
        mode="smart_merge",
        user_values={"title": "عنواني", "language": "Arabic"},
        project_values={}, workflow_defaults={},
        required_fields=["title", "description", "tags", "language"],
        ai_generate=generate,
    )
    assert result["values"]["title"] == "عنواني"
    assert result["values"]["language"] == "Arabic"
    assert set(generated_fields) == {"description", "tags"}


def browser_result(url: str = "https://youtu.be/abcdefghijk") -> dict:
    return {
        "status": "completed", "url": "https://studio.youtube.com", "actions_completed": 3,
        "log": [
            {"command": "select_file", "status": "completed"},
            {"command": "click", "status": "completed"},
            {"command": "wait", "status": "completed"},
        ],
        "extracted": {"youtube_video_url": url},
    }


def test_publication_verification_requires_real_video_url_and_save_confirmation(tmp_path):
    node = PublishingPipelineNode()
    result = node.execute_operation("publish.verify_browser", {}, {"browser": browser_result()}, None, tmp_path)
    assert result["video_id"] == "abcdefghijk"
    assert result["video_url"] == "https://youtu.be/abcdefghijk"
    with pytest.raises(ValueError, match="valid video ID"):
        node.execute_operation("publish.verify_browser", {}, {"browser": browser_result("not-a-url")}, None, tmp_path)
    failed = browser_result()
    failed["status"] = "failed"
    with pytest.raises(ValueError, match="did not complete"):
        node.execute_operation("publish.verify_browser", {}, {"browser": failed}, None, tmp_path)


def test_notification_destination_supports_both_triggers_and_rejects_unauthorized(tmp_path):
    node = PublishingPipelineNode()
    telegram = node.execute_operation(
        "publish.notification_destination", {"settings": {"allowed_chat_ids": [42]}},
        {"unified": {"active_trigger": "telegram", "values": {}, "telegram": {"chat_id": 42}}}, None, tmp_path,
    )
    assert telegram == {"should_notify": True, "chat_id": 42}
    form = node.execute_operation(
        "publish.notification_destination", {"settings": {"allowed_chat_ids": [42]}},
        {"unified": {"active_trigger": "form", "values": {"notify_telegram": False}, "telegram": None}}, None, tmp_path,
    )
    assert form == {"should_notify": False, "chat_id": None}
    with pytest.raises(ValueError, match="not authorized"):
        node.execute_operation(
            "publish.notification_destination", {"settings": {"allowed_chat_ids": [42]}},
            {"unified": {"active_trigger": "form", "values": {"notify_telegram": True, "telegram_chat_id": "99"}}}, None, tmp_path,
        )
