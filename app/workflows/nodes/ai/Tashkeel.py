
"""CLIPTORA local Arabic diacritization workflow node.

Processes Arabic narration in plain text, Qwen response wrappers and clip
manifests. Preserves structured output and identifiers for downstream TTS.
"""
from __future__ import annotations

import copy
import json
import os
import re
import threading
import unicodedata
from pathlib import Path
from typing import Any

from app.core.Config import PROJECT_ROOT
from app.workflows.engine.Node import Node
from app.workflows.storage.MediaStorage import models_root

MODELS_ROOT = models_root() / "other" / "tashkeel"
_LOCK = threading.RLock()
_CACHE: dict[str, Any] = {
    "folder": None,
    "device": None,
    "model": None,
    "tokenizer": None,
}

_ARABIC = re.compile(r"[\u0621-\u063A\u0641-\u064A]")
_MARKS = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED]")
_SPLIT = re.compile(r"(?<=[.!؟؛\n])")

_TEXT_KEYS = {
    "text",
    "arabic_text",
    "arabic",
    "arabic_translation",
    "translated_text",
    "translated_arabic",
    "translation",
    "narration",
    "narration_text",
    "arabic_narration",
    "script",
    "voiceover_text",
    "tts_text",
    "spoken_text",
    "speech_text",
    "message",
    "content",
    "output",
    "result",
    "response",
    "data",
    "payload",
}

_WRAPPERS = (
    "json",
    "output",
    "result",
    "response",
    "data",
    "payload",
    "content",
    "message",
    "choices",
    "items",
    "clips",
    "groups",
    "clip_manifest",
    "narrations",
    "translations",
    "segments",
    "texts",
    "generations",
)


def available_models() -> list[str]:
    if not MODELS_ROOT.is_dir():
        return []

    found: list[str] = []

    for folder in sorted(MODELS_ROOT.iterdir()):
        if not folder.is_dir():
            continue

        if not (folder / "config.json").is_file():
            continue

        tokenizer = any(
            (folder / name).is_file()
            for name in (
                "tokenizer.json",
                "tokenizer_config.json",
                "vocab.txt",
                "sentencepiece.bpe.model",
                "tokenizer.model",
            )
        )

        weights = any(
            (folder / name).is_file()
            for name in (
                "model.safetensors",
                "pytorch_model.bin",
                "model.safetensors.index.json",
                "pytorch_model.bin.index.json",
            )
        )

        if tokenizer and weights:
            found.append(folder.name)

    return found


def tashkeel_settings() -> dict[str, Any]:
    return {
        "model_source": "local",
        "model": "",
        "input_path": "",
        "text": "",
        "device": "auto",
        "max_chars_per_segment": 350,
    }


def tashkeel_fields() -> dict[str, Any]:
    models = available_models()

    return {
        "model_source": {
            "type": "string",
            "title": "Execution Source",
            "enum": ["local"],
            "default": "local",
        },
        "model": {
            "type": "string",
            "title": "AI Model",
            "enum": models,
            **({"default": models[0]} if models else {}),
        },
        "input_path": {
            "type": "string",
            "title": "Input from Previous Node",
            "widget": "upstream",
            "accepts": ["text", "json"],
        },
        "text": {
            "type": "string",
            "title": "Arabic Text",
            "widget": "textarea",
        },
        "device": {
            "type": "string",
            "title": "Device",
            "enum": ["auto", "cpu", "cuda"],
            "default": "auto",
        },
        "max_chars_per_segment": {
            "type": "integer",
            "title": "Max Chars Per Segment",
            "minimum": 50,
            "maximum": 1000,
            "default": 350,
        },
    }


def _parse_json(value: Any) -> Any:
    if not isinstance(value, str):
        return value

    text = value.strip()

    if text.startswith("```"):
        text = re.sub(
            r"^```(?:json)?\s*",
            "",
            text,
            flags=re.I,
        )
        text = re.sub(r"\s*```$", "", text)

    if not text.startswith(("{", "[")):
        return value

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return value


def _lookup(outputs: Any, path: str) -> Any:
    if isinstance(outputs, dict) and path in outputs:
        return outputs[path]

    current = outputs

    for part in path.replace("[", ".").replace("]", "").split("."):
        if not part:
            continue

        if isinstance(current, dict) and part in current:
            current = current[part]

        elif (
            isinstance(current, list)
            and part.isdigit()
            and int(part) < len(current)
        ):
            current = current[int(part)]

        else:
            return None

    return current


def _resolve_input(
    node: dict[str, Any],
    outputs: dict[str, Any],
) -> Any:
    settings = node.get("settings") or {}

    manual = settings.get("text")

    if isinstance(manual, str) and manual.strip():
        return manual

    path = str(settings.get("input_path") or "").strip()

    if path:
        result = _lookup(outputs, path)

        if result is None:
            raise ValueError(
                f"Tashkeel input path '{path}' does not exist. "
                f"Available upstream: {list(outputs)[:10]}"
            )

        return result

    dependencies = [
        str(item)
        for item in (node.get("depends_on") or [])
    ]

    if len(dependencies) == 1 and dependencies[0] in outputs:
        return outputs[dependencies[0]]

    if len(outputs) == 1:
        return next(iter(outputs.values()))

    raise ValueError(
        "Tashkeel needs the Qwen Arabic output. "
        "Select 'Input from Previous Node' or supply Arabic Text. "
        f"Connected outputs: {list(outputs)[:10]}"
    )


def _summarize(value: Any) -> str:
    if isinstance(value, dict):
        return (
            "object keys="
            + ", ".join(map(str, list(value)[:15]))
        )

    if isinstance(value, list):
        return (
            f"array of {len(value)} items"
            + (
                "; first=" + _summarize(value[0])
                if value else ""
            )
        )

    if isinstance(value, str):
        arabic = "yes" if _ARABIC.search(value) else "no"
        return f"string length={len(value)}, Arabic={arabic}"

    return type(value).__name__


def _assign(
    data: Any,
    path: tuple[str | int, ...],
    value: Any,
) -> None:
    current = data

    for key in path[:-1]:
        current = current[key]

    current[path[-1]] = value


def _targets(
    value: Any,
) -> tuple[Any, list[tuple[tuple[str | int, ...], str]]]:
    """Find Arabic narrations without mixing independent clips."""

    data = copy.deepcopy(_parse_json(value))

    # Prefer Qwen's parsed JSON over duplicate serialized text.
    if (
        isinstance(data, dict)
        and isinstance(data.get("json"), (dict, list))
    ):
        data = data["json"]

    elif (
        isinstance(data, dict)
        and isinstance(data.get("json"), str)
    ):
        candidate = _parse_json(data["json"])

        if isinstance(candidate, (dict, list)):
            data = candidate

    elif (
        isinstance(data, dict)
        and isinstance(data.get("text"), str)
    ):
        candidate = _parse_json(data["text"])

        if isinstance(candidate, (dict, list)):
            data = candidate

    found: list[
        tuple[tuple[str | int, ...], str]
    ] = []

    visited: set[int] = set()
    root: list[Any] = [data]

    def walk(
        item: Any,
        path: tuple[str | int, ...],
        field: str = "",
    ) -> None:
        if isinstance(item, str):
            parsed = _parse_json(item)

            if isinstance(parsed, (dict, list)):
                if path:
                    _assign(root[0], path, parsed)
                else:
                    root[0] = parsed

                walk(parsed, path, field)

            elif _ARABIC.search(item) and (
                not path or field in _TEXT_KEYS
            ):
                found.append((path, item))

            return

        if not isinstance(item, (dict, list)):
            return

        if id(item) in visited:
            return

        visited.add(id(item))

        if isinstance(item, list):
            for index, child in enumerate(item):
                walk(child, path + (index,), field)
            return

        skip_text = isinstance(
            item.get("json"), (dict, list)
        )

        for key, child in list(item.items()):
            name = str(key).lower()

            if skip_text and name == "text":
                continue

            if isinstance(child, (dict, list)):
                walk(child, path + (key,), name)

            elif isinstance(child, str):
                if name in _TEXT_KEYS:
                    walk(child, path + (key,), name)

                elif name in _WRAPPERS:
                    parsed = _parse_json(child)

                    if isinstance(parsed, (dict, list)):
                        item[key] = parsed
                        walk(parsed, path + (key,), name)

    walk(data, ())

    return root[0], found


def _strip_marks(text: str) -> str:
    return _MARKS.sub("", text)


def _verify(original: str, predicted: str) -> None:
    if not isinstance(predicted, str):
        raise ValueError(
            "Tashkeel model returned non-string result"
        )

    before = unicodedata.normalize(
        "NFC", _strip_marks(original)
    )

    after = unicodedata.normalize(
        "NFC", _strip_marks(predicted)
    )

    if before != after:
        raise ValueError(
            "Tashkeel changed letters or punctuation. "
            "Output rejected to protect narration alignment."
        )


def _pieces(text: str, maximum: int) -> list[str]:
    parts: list[str] = []
    carry = ""

    for sentence in _SPLIT.split(text):
        for token in re.findall(r"\S+\s*|\s+", sentence):
            if carry and len(carry) + len(token) > maximum:
                parts.append(carry)
                carry = ""

            while len(token) > maximum:
                parts.append(token[:maximum])
                token = token[maximum:]

            carry += token

    if carry:
        parts.append(carry)

    if "".join(parts) != text:
        raise RuntimeError(
            "Tashkeel chunking changed text"
        )

    return parts


def _emit(
    node: dict[str, Any],
    stage: str,
    done: int,
    total: int,
    message: str,
) -> None:
    callback = node.get("_progress_callback")

    if callable(callback):
        callback({
            "stage": stage,
            "message": message,
            "unit": "segments",
            "processed": done,
            "total": total,
            "progress": round(
                min(99, 95 * done / max(total, 1)),
                2,
            ),
        })


def _cancel(node: dict[str, Any]) -> None:
    callback = node.get("_cancelled_callback")

    if callable(callback) and callback():
        raise RuntimeError("Tashkeel cancelled")


def _get_model(
    folder: Path,
    preference: str,
) -> tuple[Any, Any, Any, str]:
    try:
        import torch
        from transformers import AutoModel, AutoTokenizer

    except ImportError as exc:
        raise RuntimeError(
            "Install torch, transformers and safetensors "
            "in the backend environment"
        ) from exc

    if preference not in {"auto", "cpu", "cuda"}:
        raise ValueError(
            "Device must be auto, cpu or cuda"
        )

    if (
        preference == "cuda"
        and not torch.cuda.is_available()
    ):
        raise RuntimeError(
            "CUDA was selected but is unavailable"
        )

    device = (
        "cuda"
        if preference == "cuda"
        or (
            preference == "auto"
            and torch.cuda.is_available()
        )
        else "cpu"
    )

    with _LOCK:
        if (
            _CACHE["folder"] == str(folder)
            and _CACHE["device"] == device
        ):
            return (
                _CACHE["model"],
                _CACHE["tokenizer"],
                torch,
                device,
            )

        try:
            tokenizer = AutoTokenizer.from_pretrained(
                str(folder),
                local_files_only=True,
                trust_remote_code=True,
            )

            model = AutoModel.from_pretrained(
                str(folder),
                local_files_only=True,
                trust_remote_code=True,
            )

        except Exception as exc:
            raise RuntimeError(
                f"Cannot load Tashkeel-v4 at {folder}: {exc}. "
                "Its trusted custom Python architecture "
                "files must be present."
            ) from exc

        if not callable(
            getattr(model, "diacritize", None)
        ):
            raise RuntimeError(
                "Installed model has no diacritize() method. "
                "Verify the Tashkeel-v4 architecture."
            )

        model.to(device)
        model.eval()

        if device == "cpu":
            torch.set_num_threads(
                min(4, max(1, os.cpu_count() or 1))
            )

        _CACHE.update({
            "folder": str(folder),
            "device": device,
            "model": model,
            "tokenizer": tokenizer,
        })

        return model, tokenizer, torch, device


def execute_tashkeel(
    node: dict[str, Any],
    outputs: dict[str, Any],
) -> dict[str, Any]:
    settings = node.get("settings") or {}

    raw = _resolve_input(node, outputs)
    data, fields = _targets(raw)

    if not fields:
        raise ValueError(
            "No Arabic narration found in Qwen output "
            f"({_summarize(raw)}). "
            "Check that Qwen - Arabic completed and "
            "outputs Arabic. Select the exact "
            "'Input from Previous Node' field if necessary."
        )

    names = available_models()

    selected = str(
        settings.get("model") or ""
    ).strip()

    if not selected and len(names) == 1:
        selected = names[0]

    if selected not in names:
        raise ValueError(
            "Select an installed Tashkeel model. "
            f"Available: {names}"
        )

    folder = (MODELS_ROOT / selected).resolve()

    if not folder.is_relative_to(
        MODELS_ROOT.resolve()
    ):
        raise ValueError("Invalid model path")

    maximum = int(
        settings.get("max_chars_per_segment") or 350
    )

    if not 50 <= maximum <= 1000:
        raise ValueError(
            "max_chars_per_segment must be "
            "between 50 and 1000"
        )

    batches = [
        (
            path,
            original,
            _pieces(original, maximum),
        )
        for path, original in fields
    ]

    total = sum(
        len(parts)
        for _, _, parts in batches
    )

    _cancel(node)

    _emit(
        node,
        "loading_model",
        0,
        total,
        "Loading local Tashkeel-v4 model",
    )

    model, tokenizer, torch, device = _get_model(
        folder,
        str(
            settings.get("device") or "auto"
        ).lower(),
    )

    done = 0
    entries: list[dict[str, Any]] = []

    for path, original, parts in batches:
        result_parts: list[str] = []

        for part in parts:
            _cancel(node)

            _emit(
                node,
                "diacritizing",
                done,
                total,
                f"Applying Tashkeel {done + 1}/{total}",
            )

            if _ARABIC.search(part):
                with _LOCK, torch.inference_mode():
                    predicted = model.diacritize(
                        _strip_marks(part),
                        tokenizer=tokenizer,
                        device=torch.device(device),
                    )

                if (
                    isinstance(predicted, list)
                    and len(predicted) == 1
                ):
                    predicted = predicted[0]

                _verify(part, predicted)

            else:
                predicted = part

            result_parts.append(predicted)
            done += 1

            _emit(
                node,
                "diacritizing",
                done,
                total,
                f"Tashkeel segment {done}/{total} ready",
            )

        combined = "".join(result_parts)

        _verify(original, combined)

        if path:
            _assign(data, path, combined)
        else:
            data = combined

        entries.append({
            "path": ".".join(
                str(key) for key in path
            ),
            "text": combined,
        })

    _emit(
        node,
        "completed",
        total,
        total,
        "Arabic Tashkeel completed",
    )

    output: dict[str, Any] = {
        "status": "completed",
        "provider": "tashkeel",
        "source": "local",
        "model": selected,
        "device": device,
        "json": data,
        "text": (
            entries[0]["text"]
            if len(entries) == 1
            else ""
        ),
        "narrations": entries,
        "narrations_processed": len(entries),
        "segments_processed": total,
    }

    if (
        isinstance(data, dict)
        and isinstance(
            data.get("clip_manifest"), dict
        )
    ):
        output["clip_manifest"] = data[
            "clip_manifest"
        ]

    return output


class TashkeelNode(Node):
    family = "tashkeel"
    group = "AI"
    icon = "lucide:languages"

    operations = {
        "ai.tashkeel_local": {
            "label": "Tashkeel",
            "icon": "lucide:languages",
            "settings": tashkeel_settings(),
            "input_types": ["text", "json"],
            "output_types": ["text", "json"],
        }
    }

    parameter_fields = {
        "ai.tashkeel_local": tashkeel_fields()
    }

    def execute_operation(
        self,
        operation: str,
        node: dict[str, Any],
        outputs: dict[str, Any],
        source: Path | None,
        workdir: Path,
    ) -> dict[str, Any]:
        if operation != "ai.tashkeel_local":
            raise ValueError(
                f"Unsupported Tashkeel operation: {operation}"
            )

        return execute_tashkeel(
            node,
            outputs,
        )
