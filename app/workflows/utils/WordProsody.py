"""Per-word pitch and tempo envelopes for a continuous Edge speech stream."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any


_LIGHT_WORDS = {
    "في", "من", "إلى", "عن", "على", "ثم", "أو", "و", "أن", "إن", "كان", "قد", "كل",
    "a", "an", "the", "to", "of", "and", "in", "at", "on", "or", "is", "was",
}


def _key(word: str) -> str:
    # Ignore tashkeel and punctuation for matching only. Edge gets the original.
    return "".join(c for c in word.casefold() if c.isalnum())


def emphasis_keys(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return sorted({_key(w) for w in value[:2] if isinstance(w, str) and _key(w)})


def word_delivery(
    timings: list[dict[str, Any]], sentence: str, emphasis: list[str],
) -> list[dict[str, Any]]:
    """Offsets refer to the original, untrimmed sentence returned by Edge."""
    if not timings:
        raise ValueError("Word humanization requires Edge TTS WordBoundary timings")
    words = []
    previous_end = 0.0
    for index, timing in enumerate(timings):
        start, end = float(timing["start"]), float(timing["end"])
        if not (math.isfinite(end) and 0 <= start < end) or (
            index and start <= words[-1]["source_start"]
        ):
            raise ValueError("Invalid Edge TTS word timing")
        key = _key(timing["text"])
        last = index == len(timings) - 1
        gap = 0.0 if last else float(timings[index + 1]["start"]) - end
        # Use the voice's own articulation and phrase breaks as cues. A lift
        # starts a phrase, unstressed words pass quickly, and focus words linger.
        weight = max(-1.0, min(1.0, (end - start - 0.36) / 0.30))
        pitch, tempo = 10 * weight, -1.2 * weight
        if not index or start - previous_end >= 0.12:
            pitch += 14
        if key in emphasis:
            pitch += 38
            tempo -= 3.5
        elif key in _LIGHT_WORDS:
            pitch -= 12
            tempo += 2.5
        if last:
            pitch += 32 if sentence.endswith(("؟", "?")) else -22
            tempo -= 2
        elif gap >= 0.12:
            pitch += 10
            tempo -= 1.5

        # Repeated, equally long syllables should not lock onto a single note.
        if words and abs(pitch - words[-1]["pitch_cents"]) < 4:
            pitch += 6 if pitch <= 0 else -6
        words.append({
            "text": timing["text"], "source_start": start, "source_end": end,
            "pitch_cents": round(max(-55, min(55, pitch)), 1),
            "tempo_percent": round(max(-5, min(4, tempo)), 2),
        })
        previous_end = end
    return words


def word_filter(words: list[dict[str, Any]], folder: Path, index: int) -> str:
    """Dispatch numerical changes before trimming, on the original input clock."""
    target = f"rubberband@word{index}"
    commands = []
    previous_pitch, previous_tempo = 0.0, 0.0
    for word in words:
        start, end = word["source_start"], word["source_end"]
        pitch, tempo = word["pitch_cents"], word["tempo_percent"]
        # Ease into each target over up to 35 ms. No splicing at word edges.
        ramp = min(0.035, (end - start) / 4)
        for at, cents, change in (
            (start, (pitch + previous_pitch) / 2, (tempo + previous_tempo) / 2),
            (start + ramp, pitch, tempo),
        ):
            commands.append(
                f"{at:.5f} {target} pitch {2 ** (cents / 1200):.7f}, "
                f"{target} tempo {1 + change / 100:.6f};"
            )
        previous_pitch, previous_tempo = pitch, tempo

    script = folder / f"words_{index}.cmd"
    script.write_text("\n".join(commands), encoding="ascii")
    return (
        f"asetpts=PTS-STARTPTS,asetnsamples=n=240:p=0,asendcmd=f={script.name},"
        f"{target}=formant=preserved:pitchq=consistency:transients=mixed:window=short,"
    )
