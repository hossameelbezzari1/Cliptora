import shutil
import subprocess
from array import array
from pathlib import Path

import pytest

from app.workflows.nodes.audio import EdgeTTS
from app.workflows.utils.WordProsody import emphasis_keys, word_delivery


OPERATION = "audio.edge_tts_groups"
TEXT = "سَمِعَ خُطُوَاتٍ، فَتَوَقَّفَ. مَنْ هُنَاكَ؟"


def test_scene_delivery_preserves_arabic_and_bounds_voice_changes():
    calm = EdgeTTS._humanized_speech(TEXT, "calm", -5, -2, 2000)
    action = EdgeTTS._humanized_speech(TEXT, "action", -5, -2, 2000)
    assert " ".join(p["text"] for p in calm) == TEXT
    assert len(calm) == 2
    assert calm[0]["rate"] < action[0]["rate"]
    assert calm[0]["pause_after_ms"] > action[0]["pause_after_ms"]
    assert calm[1]["pitch"] > calm[0]["pitch"]
    assert calm == EdgeTTS._humanized_speech(TEXT, "calm", -5, -2, 2000)
    extremes = EdgeTTS._humanized_speech(TEXT, "sadness", -99, -100, 2000)
    assert all(p["rate"] > -100 and p["pitch"] >= -100 for p in extremes)


def test_group_humanization_is_opt_in_and_cache_tracks_delivery(tmp_path, monkeypatch):
    defaults = EdgeTTS.EdgeTTSNode.operations[OPERATION]["settings"]
    assert defaults["humanization"] is False
    cfg = dict(defaults, voice="ar-MA-JamalNeural", voice_profile="custom",
               rate=-5, pitch=-2, input_path="merge.clip_manifest",
               narrations_path="ai.narrations")
    item = {"group_id": "A", "text": TEXT, "emotion": "suspense"}
    manifest = {"version": 1, "groups": [{
        "group_id": "A", "clips": [{"instance_id": "A1", "source_start": 0, "source_end": 1}],
    }]}
    outputs = {"merge": {"clip_manifest": manifest}, "ai": {"narrations": [item]}}
    calls = []

    async def fake_generate(text, path, **settings):
        calls.append((text, settings["rate"], settings["pitch"], settings["volume"]))
        path.write_bytes(b"audio")
        if cfg.get("humanization_level") == "word":
            assert settings["boundary"] == "WordBoundary"
        return [
            {"text": word, "start": i * 0.4, "end": i * 0.4 + 0.35}
            for i, word in enumerate(text.split())
        ]

    monkeypatch.setattr(EdgeTTS, "run_media_dir", lambda _: tmp_path)
    monkeypatch.setattr(EdgeTTS, "_generate", fake_generate)
    monkeypatch.setattr(EdgeTTS, "_duration", lambda _: 2.5)
    monkeypatch.setattr(EdgeTTS, "_join_humanized_speech",
                        lambda paths, parts, target: target.write_bytes(b"joined"))

    def run():
        result = EdgeTTS._cliptora_group_tts(
            {"settings": cfg}, outputs, tmp_path / "2" / "runs" / "3"
        )
        assert len(result["audio_files"]) == 1
        voice = result["voiceovers"][0]
        assert voice["measured_duration"] == voice["timeline_duration"] == 2.5
        return voice

    assert "humanization" not in run()
    assert calls == [(TEXT, -5, -2, 100)]
    cfg["humanization"] = True
    voice = run()
    assert voice["humanization"]["emotion"] == "suspense"
    assert voice["text"] == TEXT
    assert len(calls) == 3
    assert calls[1][2] != calls[2][2]
    assert run()["status"] == "reused"
    assert len(calls) == 3
    item["emotion"] = "action"
    assert run()["status"] == "generated"
    assert calls[3][1] > calls[1][1]
    item["emotion"] = "unknown"
    assert run()["humanization"]["emotion"] == "neutral"
    del item["emotion"]
    assert run()["status"] == "reused"
    cfg.update(humanization_level="word", boundary_mode="sentence")
    adjusted = run()
    assert adjusted["status"] == "generated"
    assert adjusted["humanization"]["level"] == "word"
    old_words = adjusted["humanization"]["segments"][0]["words"]
    assert len(old_words) == 3
    cached = run()
    assert cached["status"] == "reused"
    assert cached["humanization"] == adjusted["humanization"]
    item["emphasis"] = ["خطوات"]
    stressed = run()
    assert stressed["status"] == "generated"
    new_words = stressed["humanization"]["segments"][0]["words"]
    assert new_words[1]["pitch_cents"] > old_words[1]["pitch_cents"]
    assert new_words[1]["tempo_percent"] < old_words[1]["tempo_percent"]


def test_word_delivery_uses_real_boundaries_and_keeps_original_words():
    timings = [
        {"text": word, "start": i * 0.4, "end": i * 0.4 + 0.38}
        for i, word in enumerate("فِي تِلْكَ اللَّيْلَةِ".split())
    ]
    question = word_delivery(timings, "فِي تِلْكَ اللَّيْلَةِ؟", emphasis_keys(["الليلة"]))
    assert [w["text"] for w in question] == [t["text"] for t in timings]
    assert [w["source_start"] for w in question] == [t["start"] for t in timings]
    assert question[0]["tempo_percent"] > question[1]["tempo_percent"] > question[2]["tempo_percent"]
    assert question[-1]["pitch_cents"] > word_delivery(timings, "فِي تِلْكَ اللَّيْلَةِ.", [])[2]["pitch_cents"]
    with pytest.raises(ValueError, match="WordBoundary"):
        word_delivery([], TEXT, [])
    with pytest.raises(ValueError, match="timing"):
        word_delivery(list(reversed(timings)), TEXT, [])


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="Requires FFmpeg")
def test_pitch_and_tempo_actually_change_within_one_continuous_recording(tmp_path):
    filters = subprocess.check_output(["ffmpeg", "-hide_banner", "-filters"], text=True)
    if "rubberband" not in filters:
        pytest.skip("FFmpeg lacks the rubberband filter")
    source = tmp_path / "tone.wav"
    EdgeTTS._ffmpeg([
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2:sample_rate=24000", str(source),
    ])

    def render(tempo):
        words = [
            {"source_start": 0.0, "source_end": 1.0, "pitch_cents": 50, "tempo_percent": tempo},
            {"source_start": 1.0, "source_end": 2.0, "pitch_cents": -50, "tempo_percent": tempo},
        ]
        target = tmp_path / "tone.mp3"
        EdgeTTS._join_humanized_speech([source], [{"words": words, "pause_after_ms": 200}], target)
        return array("h", subprocess.check_output([
            "ffmpeg", "-loglevel", "error", "-i", str(target), "-ar", "24000", "-f", "s16le", "-",
        ]))

    slow = render(-5)
    fast = render(4)
    assert len(slow) - len(fast) > 0.08 * 24000
    # Count positive zero crossings in each half-second window.
    def frequency(start):
        samples = slow[start:start + 12000]
        return 2 * sum(a <= 0 < b for a, b in zip(samples, samples[1:]))

    assert frequency(6000) == pytest.approx(453, abs=4)
    assert frequency(30000) == pytest.approx(427, abs=4)


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
                    reason="Requires FFmpeg")
def test_sentence_join_removes_outer_padding_but_keeps_internal_silence(tmp_path: Path):
    # Model Edge's long outer silence and a natural pause inside each sentence.
    source = tmp_path / "part.mp3"
    EdgeTTS._ffmpeg([
        "-f", "lavfi", "-i", "sine=frequency=440:duration=0.2:sample_rate=24000",
        "-af", "adelay=200,apad=pad_dur=0.3,aloop=loop=1:size=16800,apad=pad_dur=0.5",
        str(source),
    ])
    joined = tmp_path / "joined.mp3"
    EdgeTTS._join_humanized_speech(
        [source, source], [{"pause_after_ms": 300}, {"pause_after_ms": 200}], joined,
    )
    # Two 0.9 s phrases plus the two requested breaks and a small codec margin.
    assert EdgeTTS._duration(joined) == pytest.approx(2.3, abs=0.15)
