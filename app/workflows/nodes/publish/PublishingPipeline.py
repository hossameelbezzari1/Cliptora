from __future__ import annotations

import ipaddress
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from app.core.Database import SessionLocal
from app.helpers.Media import probe
from app.models import MediaAsset, Project
from app.workflows.engine.Node import Node
from app.workflows.nodes.core.Project import workspace_identity
from app.workflows.storage.MediaStorage import project_media_dir


VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Remote media redirects are disabled")


def _find(value: Any, names: tuple[str, ...], depth: int = 0):
    if depth > 8:
        return None
    if isinstance(value, dict):
        for name in names:
            candidate = value.get(name)
            if candidate not in (None, "", [], {}):
                return candidate
        for nested in value.values():
            found = _find(nested, names, depth + 1)
            if found not in (None, "", [], {}):
                return found
    elif isinstance(value, list):
        for nested in value[:200]:
            found = _find(nested, names, depth + 1)
            if found not in (None, "", [], {}):
                return found
    return None


def _unified(outputs: dict[str, Any]) -> dict[str, Any]:
    item = next((value for value in outputs.values() if isinstance(value, dict)
                 and value.get("active_trigger") in {"telegram", "form"}), None)
    if not isinstance(item, dict):
        raise ValueError("Publishing pipeline requires Unified Input")
    return item


def _owned_asset(media_id: Any, workdir: Path, kind: str) -> tuple[MediaAsset, Path]:
    if type(media_id) is not int or media_id < 1:
        raise ValueError(f"Select a valid {kind} media asset")
    owner_id, project_id = workspace_identity(workdir)
    with SessionLocal() as db:
        project = db.get(Project, project_id)
        asset = db.get(MediaAsset, media_id)
        if project is None or project.owner_id != owner_id or asset is None or asset.project_id != project_id:
            raise ValueError(f"Selected {kind} does not belong to this project")
        if asset.kind != kind:
            raise ValueError(f"Selected media is not a {kind}")
        db.expunge(asset)
    from app.workflows.storage.MediaStorage import resolve_stored_path
    path = resolve_stored_path(asset.disk_path).resolve()
    root = project_media_dir(owner_id, project_id).resolve()
    if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size < 1:
        raise ValueError(f"Selected {kind} file is missing from project storage")
    return asset, path


def _descriptor(asset: MediaAsset, path: Path, source: str) -> dict[str, Any]:
    return {
        "media_id": asset.id, "path": str(path), "video_path": str(path) if asset.kind == "video" else None,
        "thumbnail_path": str(path) if asset.kind == "image" else None,
        "filename": asset.name, "mime": asset.mime, "size_bytes": asset.size_bytes,
        "kind": asset.kind, "source": source,
    }


def _public_url(raw: str, allowed_hosts: list[str]) -> str:
    parsed = urllib.parse.urlsplit(str(raw or "").strip())
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
        raise ValueError("Media source must be a public HTTPS URL without credentials or fragments")
    if parsed.port not in (None, 443):
        raise ValueError("Media source only supports HTTPS port 443")
    host = parsed.hostname.casefold().rstrip(".")
    allowed = {str(item).casefold().rstrip(".") for item in allowed_hosts if str(item).strip()}
    if not any(host == item or host.endswith("." + item) for item in allowed):
        raise ValueError(f"Media source host is not authorized: {host}")
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
        raise ValueError("Media source resolves to a private, local, or reserved address")
    return urllib.parse.urlunsplit(("https", parsed.netloc, parsed.path or "/", parsed.query, ""))


def _url_from_text(value: Any) -> str:
    if isinstance(value, dict):
        candidate = value.get("source_url") or value.get("url")
        if isinstance(candidate, str):
            return candidate.strip()
    text = str(value or "")
    fenced = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try:
        parsed = json.loads(fenced)
        if isinstance(parsed, dict):
            candidate = parsed.get("source_url") or parsed.get("url")
            if isinstance(candidate, str):
                return candidate.strip()
    except ValueError:
        pass
    match = re.search(r"https://[^\s\"'<>]+", text)
    return match.group(0).rstrip(".,);]") if match else ""


def _register_download(path: Path, *, kind: str, mime: str, name: str, workdir: Path) -> MediaAsset:
    owner_id, project_id = workspace_identity(workdir)
    root = project_media_dir(owner_id, project_id).resolve()
    resolved = path.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("Downloaded media escaped project storage")
    with SessionLocal() as db:
        project = db.get(Project, project_id)
        if project is None or project.owner_id != owner_id:
            raise ValueError("Project is unavailable")
        asset = MediaAsset(
            project_id=project_id, name=Path(name).name[:255], kind=kind,
            mime=mime[:100], disk_path=str(resolved), size_bytes=resolved.stat().st_size,
        )
        db.add(asset)
        db.commit()
        db.refresh(asset)
        db.expunge(asset)
        return asset


def _download_video(url: str, workdir: Path, max_mb: int) -> dict[str, Any]:
    owner_id, project_id = workspace_identity(workdir)
    destination = project_media_dir(owner_id, project_id).resolve() / "workflow-downloads"
    destination.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={
        "Accept": "video/mp4,video/webm,video/quicktime,application/octet-stream",
        "User-Agent": "CLIPTORA-Workflow/1.0",
    })
    path: Path | None = None
    try:
        response = urllib.request.build_opener(NoRedirect()).open(request, timeout=60)
        with response:
            mime = response.headers.get_content_type().casefold()
            if mime not in {"video/mp4", "video/webm", "video/quicktime", "application/octet-stream"}:
                raise ValueError(f"Media URL returned unsupported content type: {mime}")
            suffix = {"video/mp4": ".mp4", "video/webm": ".webm", "video/quicktime": ".mov"}.get(mime)
            suffix = suffix or Path(urllib.parse.urlsplit(url).path).suffix.lower()
            if suffix not in VIDEO_EXTENSIONS:
                raise ValueError("Media URL does not identify a supported video file")
            filename = Path(urllib.parse.unquote(urllib.parse.urlsplit(url).path)).name or f"download{suffix}"
            path = destination / f"{secrets.token_hex(16)}{suffix}"
            limit = max_mb * 1024 * 1024
            size = 0
            with path.open("wb") as handle:
                while chunk := response.read(1024 * 1024):
                    size += len(chunk)
                    if size > limit:
                        raise ValueError(f"Downloaded video exceeds {max_mb} MB")
                    handle.write(chunk)
        if path.stat().st_size < 1000:
            raise ValueError("Downloaded video is empty or too small")
        info = probe(path)
        if not info.get("width") or not info.get("duration"):
            raise ValueError("Downloaded file has no valid video stream")
        asset = _register_download(path, kind="video", mime=mime, name=filename, workdir=workdir)
        return _descriptor(asset, path, "authorized_download") | {"probe": info, "source_url": url}
    except urllib.error.HTTPError as exc:
        if path is not None:
            path.unlink(missing_ok=True)
        raise RuntimeError(f"Media download failed with HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        if path is not None:
            path.unlink(missing_ok=True)
        raise RuntimeError(f"Media download failed: {exc.reason}") from exc
    except Exception:
        if path is not None:
            path.unlink(missing_ok=True)
        raise


class PublishingPipelineNode(Node):
    family = "publishing_pipeline"
    group = "Publish"
    icon = "lucide:badge-check"
    operations = {
        "media.select_input": {"label": "Select Uploaded Media", "icon": "lucide:file-video", "settings": {}, "input_types": ["json"], "output_types": ["json"]},
        "media.validate_source_url": {"label": "Validate Authorized Media URL", "icon": "lucide:shield-check", "settings": {"source_mode": "provided", "allowed_hosts": ["archive.org", "wikimedia.org", "wikipedia.org"]}, "input_types": ["json", "text"], "output_types": ["json"]},
        "media.download_input": {"label": "Download Authorized Media", "icon": "lucide:download", "settings": {"max_download_mb": 4096}, "input_types": ["json"], "output_types": ["media", "json"]},
        "media.import_input": {"label": "Import Selected Media", "icon": "lucide:folder-input", "settings": {"dependency_mode": "any"}, "input_types": ["json"], "output_types": ["media", "json"]},
        "media.resolve_thumbnail": {"label": "Resolve Publication Thumbnail", "icon": "lucide:image", "settings": {"credential_id": None, "search_enabled": True, "frame_fallback": True, "enable_generation": False, "frame_position": 0.2}, "credentials": ["gemini"], "input_types": ["json", "media"], "output_types": ["image", "json"]},
        "publish.validate_assets": {"label": "Validate Publication Assets", "icon": "lucide:shield-check", "settings": {}, "input_types": ["json", "media"], "output_types": ["json"]},
        "publish.verify_browser": {"label": "Verify YouTube Publication", "icon": "lucide:badge-check", "settings": {}, "input_types": ["json"], "output_types": ["json"]},
        "publish.build_report": {"label": "Build Publication Report", "icon": "lucide:file-check-2", "settings": {}, "input_types": ["json"], "output_types": ["json", "text"]},
        "publish.notification_destination": {"label": "Resolve Telegram Destination", "icon": "lucide:send", "settings": {"allowed_chat_ids": []}, "input_types": ["json"], "output_types": ["json"]},
    }
    parameter_fields = {
        "media.validate_source_url": {
            "source_mode": {"type": "string", "enum": ["provided", "research"]},
            "allowed_hosts": {"type": "array", "items": {"type": "string"}},
        },
        "media.download_input": {"max_download_mb": {"type": "integer", "minimum": 1, "maximum": 16384}},
        "media.resolve_thumbnail": {
            "search_enabled": {"type": "boolean"}, "frame_fallback": {"type": "boolean"},
            "enable_generation": {"type": "boolean"}, "frame_position": {"type": "number", "minimum": 0, "maximum": 1},
        },
        "publish.notification_destination": {"allowed_chat_ids": {"type": "array", "items": {"type": "integer"}}},
    }

    def execute_operation(self, operation, node, outputs, source, workdir):
        cfg = node.get("settings") or {}
        workdir = Path(workdir)
        if operation == "media.select_input":
            unified = _unified(outputs)
            values = unified.get("values") if isinstance(unified.get("values"), dict) else {}
            candidate = values.get("video_upload") or values.get("source_video")
            if not isinstance(candidate, dict):
                candidate = next((item for item in unified.get("attachments", [])
                                  if isinstance(item, dict) and item.get("kind") == "video"), None)
            media_id = candidate.get("media_id") if isinstance(candidate, dict) else None
            asset, path = _owned_asset(media_id, workdir, "video")
            info = probe(path)
            return _descriptor(asset, path, "uploaded" if unified.get("active_trigger") == "form" else "telegram_attachment") | {"probe": info}

        if operation == "media.validate_source_url":
            unified = _unified(outputs)
            values = unified.get("values") if isinstance(unified.get("values"), dict) else {}
            mode = str(cfg.get("source_mode") or "provided")
            raw = values.get("download_url") if mode == "provided" else None
            if mode == "research":
                raw = _find({key: value for key, value in outputs.items() if value is not unified}, ("source_url", "text"))
            url = _public_url(_url_from_text(raw), cfg.get("allowed_hosts") or [])
            return {"source_url": url, "authorized": True, "host": urllib.parse.urlsplit(url).hostname}

        if operation == "media.download_input":
            url = _find(outputs, ("source_url",))
            if not isinstance(url, str):
                raise ValueError("Download Media requires a validated source URL")
            limit = int(cfg.get("max_download_mb") or 4096)
            if not 1 <= limit <= 16384:
                raise ValueError("Download limit must be between 1 and 16384 MB")
            return _download_video(url, workdir, limit)

        if operation == "media.import_input":
            candidates = [value for value in outputs.values() if isinstance(value, dict)
                          and type(value.get("media_id")) is int and value.get("kind") == "video"]
            unique = {item["media_id"]: item for item in candidates}
            if not unique:
                raise ValueError("No active video source branch produced a valid media file")
            if len(unique) > 1:
                raise ValueError("Multiple video source branches became active; OR semantics require exactly one")
            selected = next(iter(unique.values()))
            asset, path = _owned_asset(selected["media_id"], workdir, "video")
            return _descriptor(asset, path, selected.get("source") or "selected") | {"probe": probe(path), "selected_media": True}

        if operation == "media.resolve_thumbnail":
            return self._thumbnail(node, outputs, workdir)
        if operation == "publish.validate_assets":
            return self._validate_assets(outputs, workdir)
        if operation == "publish.verify_browser":
            return self._verify_publication(outputs)
        if operation == "publish.build_report":
            return self._report(outputs)
        if operation == "publish.notification_destination":
            return self._destination(cfg, outputs)
        raise ValueError(f"Unsupported publishing pipeline operation: {operation}")

    @staticmethod
    def _save_image(raw: bytes, mime: str, workdir: Path, source: str) -> dict[str, Any]:
        owner_id, project_id = workspace_identity(workdir)
        suffix = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(mime)
        if suffix is None:
            raise ValueError("Thumbnail content type is unsupported")
        path = project_media_dir(owner_id, project_id).resolve() / f"thumbnail_{secrets.token_hex(12)}{suffix}"
        path.write_bytes(raw)
        asset = _register_download(path, kind="image", mime=mime, name=f"publication-thumbnail{suffix}", workdir=workdir)
        return _descriptor(asset, path, source)

    def _thumbnail(self, node: dict, outputs: dict[str, Any], workdir: Path) -> dict[str, Any]:
        cfg = node.get("settings") or {}
        unified = _unified(outputs)
        values = unified.get("values") if isinstance(unified.get("values"), dict) else {}
        supplied = values.get("thumbnail_upload") or values.get("thumbnail")
        if not isinstance(supplied, dict):
            supplied = next((item for item in unified.get("attachments", [])
                             if isinstance(item, dict) and item.get("kind") == "image"), None)
        if isinstance(supplied, dict) and type(supplied.get("media_id")) is int:
            asset, path = _owned_asset(supplied["media_id"], workdir, "image")
            return _descriptor(asset, path, "supplied") | {"priority": 1, "generated": False}

        existing_id = _find(outputs, ("thumbnail_media_id",))
        if type(existing_id) is int:
            asset, path = _owned_asset(existing_id, workdir, "image")
            return _descriptor(asset, path, "existing") | {"priority": 2, "generated": False}
        existing_path = _find(outputs, ("thumbnail_path",))
        if isinstance(existing_path, str):
            owner_id, project_id = workspace_identity(workdir)
            with SessionLocal() as db:
                asset = db.query(MediaAsset).filter(MediaAsset.project_id == project_id, MediaAsset.kind == "image", MediaAsset.disk_path == str(Path(existing_path).resolve())).first()
                if asset is not None:
                    db.expunge(asset)
            if asset is not None:
                from app.workflows.storage.MediaStorage import resolve_stored_path
                path = resolve_stored_path(asset.disk_path).resolve()
                return _descriptor(asset, path, "existing") | {"priority": 2, "generated": False}

        attempts: list[str] = []
        thumbnail_url = values.get("thumbnail_url")
        if cfg.get("search_enabled") is True and not thumbnail_url and type(cfg.get("credential_id")) is int:
            try:
                from app.workflows.nodes.ai.Gemini import GeminiNode
                response = GeminiNode.message_model({"type": "ai.gemini", "settings": {
                    "model": "gemini-3.8-flash", "credential_id": cfg["credential_id"],
                    "built_in_tools": ["google_search"], "output_mode": "text",
                    "prompt": (
                        "Find one reusable, authorized HTTPS movie image from Wikimedia Commons or Internet Archive "
                        f"for {values.get('movie_title') or 'this movie'}. Return JSON only as {{\"source_url\":\"...\"}}. "
                        "Return an empty source_url if licensing is unclear."
                    ),
                }}, outputs)
                thumbnail_url = _url_from_text(response.get("json") or response.get("text"))
                attempts.append("authorized_image_search")
            except Exception as exc:
                attempts.append(f"image_search_failed:{type(exc).__name__}")
        if thumbnail_url:
            try:
                from app.workflows.nodes.ai.OpenAI import OpenAINode
                checked = _public_url(str(thumbnail_url), ["archive.org", "wikimedia.org", "wikipedia.org", "upload.wikimedia.org"])
                raw, mime, _ = OpenAINode.fetch_public_image_bytes(checked, max_bytes=15_000_000)
                return self._save_image(raw, mime, workdir, "authorized_image_download") | {"priority": 3, "generated": False, "source_url": checked, "attempts": attempts}
            except Exception as exc:
                attempts.append(f"image_download_failed:{type(exc).__name__}")

        video_path = _find(outputs, ("video_path",))
        if cfg.get("frame_fallback", True) is True and isinstance(video_path, str):
            video = Path(video_path).resolve()
            if video.is_file():
                info = probe(video)
                position = max(0.0, min(1.0, float(cfg.get("frame_position", 0.2))))
                at = max(0.0, float(info.get("duration") or 0) * position)
                owner_id, project_id = workspace_identity(workdir)
                target = project_media_dir(owner_id, project_id).resolve() / f"frame_{secrets.token_hex(12)}.jpg"
                ffmpeg = shutil.which("ffmpeg")
                if not ffmpeg:
                    raise RuntimeError("FFmpeg is required to extract a thumbnail frame")
                completed = subprocess.run(
                    [ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{at:.3f}", "-i", str(video), "-frames:v", "1", "-q:v", "2", "-y", str(target)],
                    capture_output=True, text=True, timeout=120, check=False,
                )
                if completed.returncode == 0 and target.is_file() and target.stat().st_size > 1000:
                    asset = _register_download(target, kind="image", mime="image/jpeg", name="video-frame-thumbnail.jpg", workdir=workdir)
                    return _descriptor(asset, target, "video_frame") | {"priority": 4, "generated": True, "attempts": attempts}
                target.unlink(missing_ok=True)
                attempts.append("frame_extraction_failed")

        if cfg.get("enable_generation") is True and type(cfg.get("credential_id")) is int:
            from app.workflows.nodes.ai.Gemini import GeminiNode
            generated = GeminiNode.run_action({"type": "ai.gemini", "id": node.get("id"), "settings": {
                "action": "generate_image", "credential_id": cfg["credential_id"], "allow_paid_action": True,
                "prompt": f"Cinematic YouTube thumbnail for {values.get('movie_title') or 'the supplied movie'}, factually consistent, no logos, no text.",
            }}, outputs, None, workdir)
            path = Path(generated.get("file_path") or generated.get("image_path") or "").resolve()
            if path.is_file():
                mime = mimetypes.guess_type(path.name)[0] or "image/png"
                owner_id, project_id = workspace_identity(workdir)
                managed = project_media_dir(owner_id, project_id).resolve() / f"generated_{secrets.token_hex(12)}{path.suffix.lower()}"
                shutil.copy2(path, managed)
                asset = _register_download(managed, kind="image", mime=mime, name=managed.name, workdir=workdir)
                return _descriptor(asset, managed, "ai_generation") | {"priority": 5, "generated": True, "attempts": attempts}
        raise ValueError("No valid thumbnail was supplied, found, downloaded, extracted, or generated")

    @staticmethod
    def _validate_assets(outputs: dict[str, Any], workdir: Path) -> dict[str, Any]:
        video_id = _find(outputs, ("media_id",))
        # Prefer the Project Media Montage result, which appears later in dependency order.
        project_output = next((value for value in reversed(list(outputs.values())) if isinstance(value, dict)
                               and isinstance(value.get("linked_workflow"), dict)), None)
        if isinstance(project_output, dict) and type(project_output.get("media_id")) is int:
            video_id = project_output["media_id"]
        video, video_path = _owned_asset(video_id, workdir, "video")
        thumbnail_id = next((value.get("media_id") for value in outputs.values() if isinstance(value, dict)
                             and value.get("kind") == "image" and type(value.get("media_id")) is int), None)
        thumbnail, thumbnail_path = _owned_asset(thumbnail_id, workdir, "image")
        metadata_output = next((value for value in reversed(list(outputs.values()))
                                if isinstance(value, dict)
                                and isinstance(value.get("metadata_resolution"), dict)
                                and isinstance(value.get("metadata"), dict)), None)
        metadata = metadata_output.get("metadata") if isinstance(metadata_output, dict) else None
        if not isinstance(metadata, dict):
            raise ValueError("Publication metadata is missing")
        required = ("title", "description", "language", "visibility")
        missing = [key for key in required if metadata.get(key) in (None, "", [])]
        if missing:
            raise ValueError("Publication metadata is missing: " + ", ".join(missing))
        title = str(metadata["title"]).strip()
        description = str(metadata["description"]).strip()
        if len(title) > 100 or len(description) > 5000:
            raise ValueError("YouTube title or description exceeds provider limits")
        visibility = str(metadata.get("visibility") or "PRIVATE").upper()
        if visibility not in {"PRIVATE", "UNLISTED", "PUBLIC"}:
            raise ValueError("YouTube visibility is invalid")
        tags = metadata.get("tags") or []
        if isinstance(tags, str):
            tags = [item.strip() for item in tags.split(",") if item.strip()]
        if not isinstance(tags, list):
            raise ValueError("Publication tags must be an array or comma-separated text")
        tags_text = ",".join(str(item).strip() for item in tags if str(item).strip())[:500]
        hashtags = metadata.get("hashtags") or []
        if isinstance(hashtags, str):
            hashtags = [item.strip() for item in re.split(r"[,\s]+", hashtags) if item.strip()]
        if not isinstance(hashtags, list):
            raise ValueError("Publication hashtags must be an array or text")
        hashtags_text = " ".join(
            item if str(item).startswith("#") else "#" + str(item).lstrip("#")
            for item in hashtags if str(item).strip()
        )[:500]
        return {
            "validated": True, "video_path": str(video_path), "video_media_id": video.id,
            "thumbnail_path": str(thumbnail_path), "thumbnail_media_id": thumbnail.id,
            "metadata": {**metadata, "title": title, "description": description,
                         "visibility": visibility, "tags": tags, "tags_text": tags_text,
                         "hashtags": hashtags, "hashtags_text": hashtags_text},
        }

    @staticmethod
    def _verify_publication(outputs: dict[str, Any]) -> dict[str, Any]:
        browser = next((value for value in outputs.values() if isinstance(value, dict)
                        and isinstance(value.get("log"), list) and "actions_completed" in value), None)
        if not isinstance(browser, dict) or browser.get("status") != "completed":
            raise ValueError("YouTube browser execution did not complete")
        extracted = browser.get("extracted") if isinstance(browser.get("extracted"), dict) else {}
        raw_url = str(extracted.get("youtube_video_url") or "").strip()
        match = re.search(r"(?:youtu\.be/|youtube\.com/(?:watch\?v=|shorts/|video/))([A-Za-z0-9_-]{11})", raw_url)
        if not match:
            raise ValueError("YouTube publication did not return a valid video ID and URL")
        video_id = match.group(1)
        if not YOUTUBE_ID.fullmatch(video_id):
            raise ValueError("YouTube returned an invalid video ID")
        log = browser["log"]
        completed_commands = [item.get("command") for item in log if isinstance(item, dict) and item.get("status") == "completed"]
        save_confirmed = "click" in completed_commands and browser.get("actions_completed", 0) == len(log)
        if not save_confirmed:
            raise ValueError("YouTube save confirmation was not observed")
        return {
            "publication_status": "published", "save_confirmed": True, "video_id": video_id,
            "video_url": f"https://youtu.be/{video_id}", "youtube_video_url": f"https://youtu.be/{video_id}",
            "browser_url": browser.get("url"), "actions_completed": browser.get("actions_completed"),
        }

    @staticmethod
    def _report(outputs: dict[str, Any]) -> dict[str, Any]:
        verification = next((value for value in outputs.values() if isinstance(value, dict)
                             and value.get("publication_status") == "published"), None)
        assets = next((value for value in outputs.values() if isinstance(value, dict)
                       and value.get("validated") is True), None)
        if not isinstance(verification, dict) or not isinstance(assets, dict):
            raise ValueError("Publication report requires verified publication and assets")
        metadata = assets.get("metadata") if isinstance(assets.get("metadata"), dict) else {}
        message = (
            "✅ تم نشر الفيديو بنجاح.\n"
            f"العنوان: {metadata.get('title', '')}\n"
            f"الحالة: {verification['publication_status']}\n"
            f"Video ID: {verification['video_id']}\n"
            f"الرابط: {verification['video_url']}"
        )
        return {**verification, "title": metadata.get("title"), "visibility": metadata.get("visibility"),
                "language": metadata.get("language"), "report_message": message, "status": "completed"}

    @staticmethod
    def _destination(cfg: dict[str, Any], outputs: dict[str, Any]) -> dict[str, Any]:
        unified = _unified(outputs)
        allowed = cfg.get("allowed_chat_ids") or []
        if not isinstance(allowed, list) or any(type(item) is not int for item in allowed):
            raise ValueError("Telegram destination allowlist is invalid")
        chat_id = None
        if unified.get("active_trigger") == "telegram":
            telegram = unified.get("telegram") if isinstance(unified.get("telegram"), dict) else {}
            chat_id = telegram.get("chat_id")
        else:
            values = unified.get("values") if isinstance(unified.get("values"), dict) else {}
            if values.get("notify_telegram") is True:
                candidate = values.get("telegram_chat_id")
                if isinstance(candidate, str) and re.fullmatch(r"-?[0-9]+", candidate.strip()):
                    candidate = int(candidate.strip())
                chat_id = candidate
        if chat_id is None:
            return {"should_notify": False, "chat_id": None}
        if type(chat_id) is not int or chat_id not in allowed:
            raise ValueError("Telegram notification destination is not authorized")
        return {"should_notify": True, "chat_id": chat_id}
