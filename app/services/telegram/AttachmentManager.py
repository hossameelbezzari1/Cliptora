from __future__ import annotations

import hashlib
import json
import os
import secrets
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.models import MediaAsset, Project, WorkflowRun, WorkflowSource
from app.services.telegram.BotClient import BotClient
from app.services.telegram.FileManager import FileManager
from app.workflows.storage.MediaStorage import project_media_dir


ALLOWED_EXTENSIONS = {
    ".jpg": "image", ".jpeg": "image", ".png": "image", ".webp": "image", ".gif": "image",
    ".mp4": "video", ".mov": "video", ".m4v": "video", ".webm": "video", ".mkv": "video",
    ".mp3": "audio", ".wav": "audio", ".m4a": "audio", ".aac": "audio", ".ogg": "audio", ".oga": "audio", ".opus": "audio",
    ".json": "document", ".txt": "document", ".csv": "document", ".srt": "document", ".vtt": "document", ".ass": "document", ".pdf": "document",
}

DEFAULT_EXTENSION = {
    "photo": ".jpg", "video": ".mp4", "animation": ".gif", "audio": ".mp3",
    "voice": ".ogg", "video_note": ".mp4", "document": ".txt",
}


class AttachmentManager:
    def __init__(self, client: BotClient, workdir: Path, owner_id: int, project_id: int):
        self.client = client
        self.workdir = Path(workdir).resolve()
        self.owner_id = int(owner_id)
        self.project_id = int(project_id)

    @staticmethod
    def _validate_content(path: Path, extension: str) -> None:
        head = path.read_bytes()[:32]
        if extension in {".jpg", ".jpeg"} and not head.startswith(b"\xff\xd8\xff"):
            raise ValueError("Telegram JPEG content is invalid")
        if extension == ".png" and not head.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Telegram PNG content is invalid")
        if extension == ".gif" and not head.startswith((b"GIF87a", b"GIF89a")):
            raise ValueError("Telegram GIF content is invalid")
        if extension == ".webp" and not (head.startswith(b"RIFF") and head[8:12] == b"WEBP"):
            raise ValueError("Telegram WebP content is invalid")
        if extension in {".mp4", ".mov", ".m4v"} and b"ftyp" not in head[:16]:
            raise ValueError("Telegram MP4/MOV content is invalid")
        if extension in {".webm", ".mkv"} and not head.startswith(b"\x1aE\xdf\xa3"):
            raise ValueError("Telegram WebM/MKV content is invalid")
        if extension == ".wav" and not (head.startswith(b"RIFF") and head[8:12] == b"WAVE"):
            raise ValueError("Telegram WAV content is invalid")
        if extension in {".ogg", ".oga", ".opus"} and not head.startswith(b"OggS"):
            raise ValueError("Telegram Ogg content is invalid")
        if extension == ".pdf" and not head.startswith(b"%PDF-"):
            raise ValueError("Telegram PDF content is invalid")
        if extension == ".json":
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, ValueError):
                raise ValueError("Telegram JSON content is invalid") from None
            if not isinstance(value, (dict, list)):
                raise ValueError("Telegram JSON must contain an object or array")
        if extension in {".txt", ".csv", ".srt", ".vtt", ".ass"}:
            try:
                path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                raise ValueError("Telegram text attachment must be UTF-8") from None

    def download_all(self, db: Session, attachments: list[dict[str, Any]], progress=None) -> list[dict[str, Any]]:
        project = db.get(Project, self.project_id)
        if project is None or project.owner_id != self.owner_id:
            raise ValueError("Telegram attachment project is unavailable")
        if len(attachments) > 10:
            raise ValueError("Telegram attachment batch exceeds 10 files")
        destination = project_media_dir(self.owner_id, self.project_id).resolve()
        destination.mkdir(parents=True, exist_ok=True)
        manager = FileManager(self.client, self.workdir)
        results: list[dict[str, Any]] = []
        created_paths: list[Path] = []
        try:
            for item in attachments:
                if not isinstance(item, dict) or not item.get("file_id"):
                    raise ValueError("Telegram attachment metadata is invalid")
                original = FileManager.safe_filename(item.get("filename") or "attachment")
                extension = Path(original).suffix.lower() or DEFAULT_EXTENSION.get(str(item.get("type")), "")
                if extension not in ALLOWED_EXTENSIONS:
                    raise ValueError(f"Telegram attachment type is not allowed: {extension or 'unknown'}")
                if not Path(original).suffix:
                    original += extension
                downloaded = manager.download(item["file_id"], original, progress=progress)
                temporary = Path(downloaded["path"]).resolve()
                if temporary.parent != (self.workdir / "telegram_downloads").resolve():
                    raise ValueError("Telegram download escaped the run workspace")
                self._validate_content(temporary, extension)
                digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
                final = destination / f"telegram_{secrets.token_hex(10)}{extension}"
                os.replace(temporary, final)
                created_paths.append(final)
                mime = str(item.get("mime_type") or downloaded.get("mime_type") or "application/octet-stream")[:100]
                asset = MediaAsset(
                    project_id=self.project_id, name=original[:255], kind=ALLOWED_EXTENSIONS[extension],
                    mime=mime, disk_path=str(final), size_bytes=final.stat().st_size,
                )
                db.add(asset); db.flush()
                results.append({
                    **item, "filename": original, "mime_type": mime, "size_bytes": final.stat().st_size,
                    "path": str(final), "local_path": str(final), "media_id": asset.id,
                    "checksum": digest, "download_status": "completed",
                })
            return results
        except Exception:
            db.rollback()
            for path in created_paths:
                path.unlink(missing_ok=True)
            raise

    @staticmethod
    def select_source(db: Session, run: WorkflowRun, attachments: list[dict[str, Any]]) -> int | None:
        video = next((item for item in attachments if item.get("type") in {"video", "video_note"}
                      and type(item.get("media_id")) is int), None)
        if video is None:
            return None
        existing = db.query(WorkflowSource).filter(
            WorkflowSource.user_id == run.user_id,
            WorkflowSource.project_id == run.project_id,
            WorkflowSource.media_id == video["media_id"],
        ).order_by(WorkflowSource.id.desc()).first()
        if existing is None:
            existing = WorkflowSource(
                user_id=run.user_id, project_id=run.project_id, media_id=video["media_id"],
                filename=str(video.get("filename") or "telegram-video")[:200],
                stored_name=Path(str(video["path"])).name[:80], size_bytes=int(video["size_bytes"]),
            )
            db.add(existing); db.flush()
        return existing.id
