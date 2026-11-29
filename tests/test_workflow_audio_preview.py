from __future__ import annotations

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.services.WorkflowAudioPreview import (
    get_audio_by_id,
    refresh_audio_urls,
    scan_run_audio,
)


def test_edge_tts_path_id_resolves_inside_authorized_run(tmp_path: Path):
    workspace = tmp_path / "runs" / "359"
    voiceovers = workspace / "audio" / "voiceovers"
    voiceovers.mkdir(parents=True)
    audio = voiceovers / "group_0001.mp3"
    audio.write_bytes(b"ID3" + b"\0" * 512)

    generated_id = hashlib.sha256(
        str(audio.resolve()).encode("utf-8")
    ).hexdigest()[:24]
    matched = get_audio_by_id(workspace, generated_id)

    assert matched is not None
    assert matched[1] == audio.resolve()


def test_inventory_id_still_resolves(tmp_path: Path):
    workspace = tmp_path / "runs" / "360"
    folder = workspace / "audio"
    folder.mkdir(parents=True)
    audio = folder / "extract.wav"
    audio.write_bytes(b"RIFF" + b"\0" * 512)

    inventory = scan_run_audio(workspace)
    assert len(inventory) == 1
    matched = get_audio_by_id(workspace, inventory[0][0]["id"])

    assert matched is not None
    assert matched[1] == audio.resolve()


def test_unknown_audio_id_is_rejected(tmp_path: Path):
    workspace = tmp_path / "runs" / "361"
    folder = workspace / "audio"
    folder.mkdir(parents=True)
    (folder / "voice.mp3").write_bytes(b"ID3" + b"\0" * 512)

    assert get_audio_by_id(workspace, "0" * 24) is None


def test_stale_artifact_audio_url_is_refreshed(tmp_path: Path):
    workspace = tmp_path / "runs" / "359"
    voiceovers = workspace / "audio" / "voiceovers"
    voiceovers.mkdir(parents=True)
    audio = voiceovers / "group_0001.mp3"
    audio.write_bytes(b"ID3" + b"\0" * 512)

    stale = {
        "voiceovers": [{
            "filename": audio.name,
            "path": str(audio),
            "url": "/api/v1/workflows/5/runs/12/audios/aaaaaaaaaaaaaaaaaaaaaaaa",
        }],
    }
    refreshed = refresh_audio_urls(stale, workspace, 5, 359)
    current_id = scan_run_audio(workspace)[0][0]["id"]

    assert refreshed["voiceovers"][0]["url"] == (
        f"/api/v1/workflows/5/runs/359/audios/{current_id}"
    )
    assert stale["voiceovers"][0]["url"].endswith("a" * 24)
