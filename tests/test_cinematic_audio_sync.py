from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.workflows.nodes.audio import EdgeTTS


FFMPEG_AVAILABLE = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def test_adaptive_fit_reduces_pauses_before_bounded_tempo():
    plan = EdgeTTS._directed_sync_plan(
        mode="adaptive_fit", speech_duration=2.2, target_duration=2.0,
        pause_before_ms=100, pause_after_ms=200, current_rate=0,
        reduce_optional_pauses=True, allow_rate_regeneration=False,
        maximum_rate_adjustment=12, maximum_tempo=1.15,
    )
    assert plan["applied_pause_before_ms"] == 0
    assert plan["applied_pause_after_ms"] == 0
    assert plan["ffmpeg_tempo"] == pytest.approx(1.1)
    assert plan["conflict"] is False
    assert plan["actions"] == ["optional_pauses_reduced", "bounded_ffmpeg_tempo"]


def test_strict_timeline_reports_unresolved_conflict_without_truncation():
    plan = EdgeTTS._directed_sync_plan(
        mode="strict_timeline", speech_duration=3.0, target_duration=2.0,
        pause_before_ms=500, pause_after_ms=500, current_rate=0,
        reduce_optional_pauses=True, allow_rate_regeneration=False,
        maximum_rate_adjustment=0, maximum_tempo=1.15,
    )
    assert plan["applied_pause_before_ms"] == 0
    assert plan["applied_pause_after_ms"] == 0
    assert plan["ffmpeg_tempo"] == 1.15
    assert plan["expected_final_duration"] > 2.0
    assert plan["conflict"] is True
    assert "unresolved_timing_conflict" in plan["actions"]


def test_natural_and_audio_first_keep_natural_speech_duration():
    for mode in ("natural_narration", "audio_first"):
        plan = EdgeTTS._directed_sync_plan(
            mode=mode, speech_duration=2.5, target_duration=2.0,
            pause_before_ms=100, pause_after_ms=200, current_rate=0,
            reduce_optional_pauses=True, allow_rate_regeneration=True,
            maximum_rate_adjustment=12, maximum_tempo=1.15,
        )
        assert plan["ffmpeg_tempo"] == 1.0
        assert plan["edge_rate_adjustment_percent"] == 0
        assert plan["expected_final_duration"] == 2.8
        assert plan["timing_difference"] == 0.8
        assert plan["conflict"] is False


def test_adaptive_fit_requests_bounded_edge_rate_regeneration_first():
    plan = EdgeTTS._directed_sync_plan(
        mode="adaptive_fit", speech_duration=2.4, target_duration=2.0,
        pause_before_ms=0, pause_after_ms=0, current_rate=5,
        reduce_optional_pauses=True, allow_rate_regeneration=True,
        maximum_rate_adjustment=10, maximum_tempo=1.15,
    )
    assert plan["edge_rate_adjustment_percent"] == 10
    assert plan["ffmpeg_tempo"] == 1.0
    assert "edge_rate_regeneration_requested" in plan["actions"]


@pytest.mark.skipif(not FFMPEG_AVAILABLE, reason="FFmpeg and FFprobe are required")
def test_processing_inserts_exact_silence_and_measures_final_duration(tmp_path: Path):
    raw = tmp_path / "raw.mp3"
    target = tmp_path / "processed.mp3"
    EdgeTTS._ffmpeg([
        "-f", "lavfi", "-i", "sine=frequency=440:duration=0.5",
        "-ar", "24000", "-ac", "1", "-codec:a", "libmp3lame", str(raw),
    ])
    speech = EdgeTTS._duration(raw)
    assert speech is not None
    plan = EdgeTTS._directed_sync_plan(
        mode="natural_narration", speech_duration=speech, target_duration=1.0,
        pause_before_ms=100, pause_after_ms=200, current_rate=0,
        reduce_optional_pauses=True, allow_rate_regeneration=False,
        maximum_rate_adjustment=0, maximum_tempo=1.15,
    )
    report = EdgeTTS._process_directed_mp3(raw, target, plan=plan, click_fade_ms=5)
    measured = EdgeTTS._duration(target)
    assert measured is not None
    assert measured == pytest.approx(speech + 0.3, abs=0.08)
    assert report["final_processed_duration"] == pytest.approx(measured, abs=0.01)
    assert report["clipping_prevention"] == "peak_limiter_0.95"


@pytest.mark.skipif(not FFMPEG_AVAILABLE, reason="FFmpeg and FFprobe are required")
def test_timeline_merge_inserts_gap_and_reports_duration(tmp_path: Path):
    first = tmp_path / "first.mp3"
    second = tmp_path / "second.mp3"
    merged = tmp_path / "merged.mp3"
    for path, frequency in ((first, 440), (second, 660)):
        EdgeTTS._ffmpeg([
            "-f", "lavfi", "-i", f"sine=frequency={frequency}:duration=0.2",
            "-ar", "24000", "-ac", "1", "-codec:a", "libmp3lame", str(path),
        ])
    duration = EdgeTTS._merge_directed_audio(
        [
            {"path": first, "merged_start": 0.0},
            {"path": second, "merged_start": 0.5},
        ],
        merged, normalize=False, target_lufs=-16, true_peak_db=-1.5,
    )
    assert duration == pytest.approx(0.7, abs=0.08)
    detected = subprocess.run(
        [
            "ffmpeg", "-nostdin", "-hide_banner", "-i", str(merged),
            "-af", "silencedetect=noise=-40dB:d=0.1", "-f", "null", "-",
        ],
        capture_output=True, text=True, check=False, timeout=30,
    )
    assert "silence_start" in detected.stderr
    assert "silence_end" in detected.stderr


@pytest.mark.skipif(not FFMPEG_AVAILABLE, reason="FFmpeg and FFprobe are required")
def test_merged_normalization_and_peak_protection_produce_valid_audio(tmp_path: Path):
    source = tmp_path / "source.mp3"
    merged = tmp_path / "normalized.mp3"
    EdgeTTS._ffmpeg([
        "-f", "lavfi", "-i", "sine=frequency=440:duration=0.25",
        "-filter:a", "volume=0.2", "-ar", "24000", "-ac", "1",
        "-codec:a", "libmp3lame", str(source),
    ])
    duration = EdgeTTS._merge_directed_audio(
        [{"path": source, "merged_start": 0.0}], merged,
        normalize=True, target_lufs=-16, true_peak_db=-1.5,
    )
    assert duration > 0.2
    assert merged.is_file() and merged.stat().st_size > 0
