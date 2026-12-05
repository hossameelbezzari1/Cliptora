from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.workflows.nodes.ai.Qwen import (
    _duration_aware_arabic_settings,
    _validate_result,
)
from app.workflows.nodes.video.VideoRemix import (
    _clip_seconds,
    _match_montage_to_audio,
)


def clip(identity: str, start: float, end: float, *, duplicate=False) -> dict:
    return {
        "clip_id": identity,
        "original_clip_id": identity,
        "instance_id": identity,
        "duplicate_of": "original" if duplicate else None,
        "source_start": start,
        "source_end": end,
        "duration": end - start,
        "selected_text": "",
        "transforms": {},
    }


def manifest(video_seconds: float, audio_seconds: float) -> dict:
    return {
        "version": 1,
        "groups": [{
            "group_id": "group_0001",
            "label": "A",
            "clips": [clip("A1", 10, 10 + video_seconds)],
            "voiceover": {
                "group_id": "group_0001",
                "duration": audio_seconds,
                "measured_duration": audio_seconds,
            },
        }],
    }


class AudioFirstMontageTests(unittest.TestCase):
    def test_short_audio_trims_video_to_measured_duration(self):
        matched, report = _match_montage_to_audio(
            manifest(8, 5.25), source_duration=60, cfg={}
        )
        group = matched["groups"][0]
        self.assertAlmostEqual(
            sum(_clip_seconds(item) for item in group["clips"]),
            5.25,
            places=5,
        )
        self.assertEqual(group["clips"][0]["instance_id"], "A1")
        self.assertTrue(report["ready"])

    def test_long_audio_adds_adjacent_context_before_duplicates(self):
        matched, _ = _match_montage_to_audio(
            manifest(3, 7), source_duration=60, cfg={}
        )
        group = matched["groups"][0]
        self.assertAlmostEqual(
            sum(_clip_seconds(item) for item in group["clips"]),
            7,
            places=5,
        )
        self.assertGreater(group["audio_first"]["context_added"], 0)
        self.assertEqual(group["audio_first"]["duplicated"], 0)

    def test_long_audio_uses_smart_duplicate_when_context_unavailable(self):
        matched, _ = _match_montage_to_audio(
            manifest(2, 5.5),
            source_duration=None,
            cfg={"max_freeze_seconds": 0.4},
        )
        group = matched["groups"][0]
        identities = [item["instance_id"] for item in group["clips"]]
        self.assertEqual(len(identities), len(set(identities)))
        self.assertGreater(group["audio_first"]["duplicated"], 0)
        self.assertLessEqual(abs(group["audio_first"]["drift_frames"]), 1)

    def test_duration_aware_qwen_prompt_is_factual_and_timed(self):
        settings = _duration_aware_arabic_settings({
            "system_prompt": "Arabic narration",
            "prompt": "Return narration JSON",
        })
        combined = settings["system_prompt"] + settings["prompt"]
        self.assertIn("audio-first", combined)
        self.assertIn("Never invent", combined)
        self.assertIn("start/end", combined)

    def test_qwen_repairs_missing_times_from_for_each_input(self):
        result = _validate_result(
            {
                "text": '{"narration":"تعليق عربي واضح"}',
                "json": {"narration": "تعليق عربي واضح"},
            },
            {
                "response_format": "json",
                "system_prompt": "Arabic narration",
                "prompt": "Return narration JSON",
                "execution_mode": "for_each",
                "execution_input_shape": "item",
                "input_path": "qwen_highlights",
            },
            {
                "qwen_highlights": {
                    "start": 2507.64,
                    "end": 2539.56,
                    "summary": "Input highlight",
                },
            },
        )

        self.assertEqual(result["narration"], [{
            "start": 2507.64,
            "end": 2539.56,
            "text": "تعليق عربي واضح",
        }])

    def test_qwen_does_not_invent_times_outside_for_each_mode(self):
        with self.assertRaisesRegex(
            ValueError,
            "no timed narration",
        ):
            _validate_result(
                {
                    "text": '{"narration":"تعليق عربي واضح"}',
                    "json": {"narration": "تعليق عربي واضح"},
                },
                {
                    "response_format": "json",
                    "system_prompt": "Arabic narration",
                    "prompt": "Return narration JSON",
                    "execution_mode": "once",
                    "input_path": "qwen_highlights",
                },
                {
                    "qwen_highlights": {
                        "start": 2507.64,
                        "end": 2539.56,
                    },
                },
            )


if __name__ == "__main__":
    unittest.main()
