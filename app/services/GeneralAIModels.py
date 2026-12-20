from __future__ import annotations

import gc
import hashlib
import json
import math
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from app.core.Config import PROJECT_ROOT
from app.helpers.Transcript import input_path
from app.workflows.storage.MediaStorage import models_root


MODELS_ROOT = models_root() / "llm"

PROVIDERS = {
    "qwen": {
        "folder": "qwen",
        "env_prefix": "QWEN",
    },
    "jais": {
        "folder": "jais",
        "env_prefix": "JAIS",
    },
    "translategemma": {
        "folder": "translategemma",
        "env_prefix": "TRANSLATEGEMMA",
    },
}

ProgressCallback = Callable[[dict], None]
CancelCallback = Callable[[], bool]

CACHE_VERSION = "qwen-highlights-batched-v2"
_CACHE_LOCK = threading.RLock()
_CACHE_READY = False


def provider_config(provider: str) -> dict:
    key = str(provider).strip().lower()

    if key not in PROVIDERS:
        raise ValueError(f"Unknown AI provider: {provider}")

    return PROVIDERS[key]


def local_models(provider: str) -> list[dict]:
    root = (
        MODELS_ROOT / provider_config(provider)["folder"]
    ).resolve()

    if not root.is_dir():
        return []

    return [
        {
            "id": str(path.relative_to(root)).replace("\\", "/"),
            "name": path.name,
            "source": "local",
            "size_bytes": path.stat().st_size,
            "path": str(path),
        }
        for path in sorted(root.rglob("*.gguf"))
        if path.resolve().is_relative_to(root)
        and path.is_file()
    ]


def api_settings(provider: str) -> tuple[str, str]:
    prefix = provider_config(provider)["env_prefix"]

    base = os.getenv(
        f"{prefix}_API_BASE_URL", ""
    ).strip().rstrip("/")

    key = os.getenv(
        f"{prefix}_API_KEY", ""
    ).strip()

    if not base:
        raise RuntimeError(
            f"{prefix}_API_BASE_URL is not configured"
        )

    if not base.startswith("https://"):
        raise ValueError(
            f"{prefix}_API_BASE_URL must use HTTPS"
        )

    if not key:
        raise RuntimeError(
            f"{prefix}_API_KEY is not configured"
        )

    return base, key


def http_json(
    url: str,
    key: str,
    payload: dict | None = None,
    timeout: int = 30,
) -> dict:
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {key}",
    }

    data = None

    if payload is not None:
        data = json.dumps(
            payload,
            ensure_ascii=False,
        ).encode("utf-8")

        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method="POST" if data is not None else "GET",
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=timeout,
        ) as response:
            result = json.load(response)

    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"AI API request failed (HTTP {exc.code})"
        ) from exc

    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"AI API connection failed: {exc.reason}"
        ) from exc

    if not isinstance(result, dict) or result.get("error"):
        raise RuntimeError(
            "AI API returned an invalid/error response"
        )

    return result


def api_models(provider: str) -> list[dict]:
    base, key = api_settings(provider)

    data = http_json(
        f"{base}/models",
        key,
        timeout=20,
    ).get("data")

    if not isinstance(data, list):
        raise RuntimeError(
            "API did not return a valid model list"
        )

    return sorted(
        [
            {
                "id": entry["id"],
                "name": entry["id"],
                "source": "api",
            }
            for entry in data
            if isinstance(entry, dict)
            and isinstance(entry.get("id"), str)
            and entry["id"].strip()
        ],
        key=lambda entry: entry["name"].lower(),
    )


def discover_models(
    provider: str,
    source: str,
) -> list[dict]:
    if source == "local":
        return local_models(provider)

    if source == "api":
        return api_models(provider)

    raise ValueError(
        "Model source must be local or api"
    )


def selected_input(
    outputs: dict,
    path: str,
) -> Any:
    if not path:
        return None

    try:
        return input_path(outputs, path)
    except (
        KeyError,
        TypeError,
        ValueError,
        IndexError,
    ):
        return None


def text_from_input(value: Any) -> str:
    if value is None:
        return ""

    if isinstance(value, str):
        return value

    if isinstance(value, (dict, list)):
        return json.dumps(
            value,
            ensure_ascii=False,
        )

    return str(value)


def _emit(
    progress: ProgressCallback | None,
    stage: str,
    message: str,
    percent: float,
    **metrics,
) -> None:
    if not callable(progress):
        return

    event = {
        "stage": stage,
        "message": message,
        "progress": round(
            max(0.0, min(99.0, float(percent))),
            2,
        ),
    }

    event.update({
        key: value
        for key, value in metrics.items()
        if value is not None
    })

    progress(event)


def _check_cancelled(
    cancelled: CancelCallback | None,
) -> None:
    if callable(cancelled) and cancelled():
        raise RuntimeError(
            "AI execution cancelled by user"
        )


class LocalRuntime:
    """
    One GGUF model at a time.

    Automatic GPU use when llama.cpp supports it.
    Falls back to CPU if automatic GPU loading fails.
    """

    def __init__(self):
        self.lock = threading.RLock()
        self.model = None
        self.model_path = ""
        self.context_size = 0
        self.threads = 0
        self.gpu_layers = 0

    def unload(self) -> None:
        with self.lock:
            self.model = None
            self.model_path = ""
            self.context_size = 0
            self.threads = 0
            self.gpu_layers = 0
            gc.collect()

    def load(
        self,
        path: Path,
        context_size: int,
        threads: int,
    ):
        from llama_cpp import Llama

        try:
            from llama_cpp import llama_supports_gpu_offload
            gpu_available = bool(
                llama_supports_gpu_offload()
            )
        except (ImportError, AttributeError):
            gpu_available = False

        configured = os.getenv(
            "CLIPTORA_GPU_LAYERS",
            "auto",
        ).strip().lower()

        try:
            layers = (
                -1 if gpu_available else 0
            ) if configured == "auto" else int(configured)
        except ValueError as exc:
            raise ValueError(
                "CLIPTORA_GPU_LAYERS must be auto or an integer"
            ) from exc

        if not gpu_available:
            layers = 0

        with self.lock:
            if (
                self.model is not None
                and self.model_path == str(path)
                and self.context_size == context_size
                and self.threads == threads
                and self.gpu_layers == layers
            ):
                return self.model

            self.unload()

            kwargs = {
                "model_path": str(path),
                "n_ctx": context_size,
                "n_threads": threads,
                "n_gpu_layers": layers,
                "n_batch": 256,
                "verbose": False,
            }

            try:
                model = Llama(**kwargs)
            except Exception as exc:
                if layers == 0 or configured != "auto":
                    raise RuntimeError(
                        f"Cannot load {path.name}: {exc}"
                    ) from exc

                kwargs["n_gpu_layers"] = 0

                try:
                    model = Llama(**kwargs)
                    layers = 0
                except Exception as cpu_exc:
                    raise RuntimeError(
                        f"Cannot load {path.name}: {cpu_exc}"
                    ) from cpu_exc

            self.model = model
            self.model_path = str(path)
            self.context_size = context_size
            self.threads = threads
            self.gpu_layers = layers

            return model

    @staticmethod
    def count_tokens(model, text: str) -> int:
        return len(
            model.tokenize(
                text.encode("utf-8"),
                add_bos=False,
            )
        )

    def chat(
        self,
        path: Path,
        messages: list[dict],
        context_size: int,
        threads: int,
        temperature: float,
        max_tokens: int,
        response_format: str,
        progress: ProgressCallback | None = None,
        cancelled: CancelCallback | None = None,
        batch_index: int = 1,
        batch_total: int = 1,
        base_percent: float = 0.0,
        percent_span: float = 95.0,
    ) -> dict:
        with self.lock:
            _check_cancelled(cancelled)

            model = self.load(
                path,
                context_size,
                threads,
            )

            kwargs = {
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": True,
            }

            if response_format == "json":
                kwargs["response_format"] = {
                    "type": "json_object",
                }

            stream = model.create_chat_completion(
                **kwargs
            )

            pieces: list[str] = []
            usage: dict = {}
            reason = None
            generated = 0

            started = time.monotonic()
            last_emit = 0.0

            try:
                for event in stream:
                    _check_cancelled(cancelled)

                    choices = (
                        event.get("choices") or []
                        if isinstance(event, dict)
                        else []
                    )

                    if (
                        isinstance(event, dict)
                        and isinstance(event.get("usage"), dict)
                    ):
                        usage = event["usage"]

                    if not choices:
                        continue

                    choice = choices[0]
                    delta = choice.get("delta") or {}

                    part = delta.get("content")
                    thinking = delta.get("reasoning_content")

                    if isinstance(part, str) and part:
                        pieces.append(part)

                    if (
                        isinstance(part, str) and part
                    ) or (
                        isinstance(thinking, str) and thinking
                    ):
                        # Approximate live count.
                        generated += 1

                    if choice.get("finish_reason"):
                        reason = choice["finish_reason"]

                    now = time.monotonic()

                    if now - last_emit >= 1:
                        speed = generated / max(
                            0.001,
                            now - started,
                        )

                        _emit(
                            progress,
                            "generating_tokens",
                            (
                                f"Qwen: chunk {batch_index}/"
                                f"{batch_total} | "
                                f"~{generated} tokens | "
                                f"{speed:.1f} tok/s"
                            ),
                            base_percent
                            + percent_span
                            * min(
                                generated / max(1, max_tokens),
                                0.95,
                            ),
                            processed=batch_index - 1,
                            total=batch_total,
                            unit="chunks",
                            speed=speed,
                        )

                        last_emit = now

            finally:
                close = getattr(stream, "close", None)

                if callable(close):
                    close()

            text = "".join(pieces)

            if not text.strip():
                raise RuntimeError(
                    "AI model returned no visible content "
                    "(possibly spent tokens on reasoning). "
                    "Use a Qwen instruct/no-thinking model "
                    "or disable thinking."
                )

            if not usage:
                usage = {
                    "completion_tokens": generated,
                }

            # Keep generated text even when finish_reason
            # is length. Caller can validate or split it.
            return {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": text,
                        },
                        "finish_reason": reason or "stop",
                    }
                ],
                "usage": usage,
            }


runtime = LocalRuntime()


def model_path(
    provider: str,
    selected: str,
) -> Path:
    entries = local_models(provider)

    if not entries:
        raise FileNotFoundError(
            f"No local {provider} GGUF model detected"
        )

    if not selected:
        if len(entries) != 1:
            raise ValueError(
                "Multiple models detected. "
                "Select a model in the node."
            )

        selected = entries[0]["id"]

    for entry in entries:
        if entry["id"] == selected:
            return Path(entry["path"])

    raise FileNotFoundError(
        f"Selected local model not found: {selected}"
    )


def _smart_chunks(value: Any) -> list[dict] | None:
    if (
        not isinstance(value, dict)
        or value.get("method") != "smart_context"
    ):
        return None

    chunks = value.get("chunks")

    if not isinstance(chunks, list) or not chunks:
        raise ValueError(
            "Smart Context returned no chunks"
        )

    prepared = []

    for index, chunk in enumerate(chunks):
        if not isinstance(chunk, dict):
            continue

        raw = str(chunk.get("text") or "").strip()

        if not raw:
            continue

        words = raw.split()
        references = chunk.get("references") or []

        aligned = (
            isinstance(references, list)
            and len(references) == len(words)
            and all(
                isinstance(ref, dict)
                and isinstance(
                    ref.get("start"),
                    (float, int),
                )
                and isinstance(
                    ref.get("end"),
                    (float, int),
                )
                for ref in references
            )
        )

        records = []

        if aligned:
            for offset in range(0, len(words), 12):
                refs = references[offset:offset + 12]

                start = float(refs[0]["start"])
                end = float(refs[-1]["end"])

                segment = " ".join(
                    words[offset:offset + 12]
                )

                records.append({
                    "text": (
                        f"[{start:.2f}-{end:.2f}] "
                        f"{segment}"
                    ),
                    "start": start,
                    "end": end,
                })

        else:
            first = next(
                (
                    ref.get("start")
                    for ref in references
                    if isinstance(ref, dict)
                    and isinstance(
                        ref.get("start"),
                        (int, float),
                    )
                ),
                None,
            )

            last = next(
                (
                    ref.get("end")
                    for ref in reversed(references)
                    if isinstance(ref, dict)
                    and isinstance(
                        ref.get("end"),
                        (int, float),
                    )
                ),
                None,
            )

            if first is None:
                first = chunk.get("start")

            if last is None:
                last = chunk.get("end")

            start = (
                float(first)
                if isinstance(first, (int, float))
                else None
            )

            end = (
                float(last)
                if isinstance(last, (int, float))
                else None
            )

            if (
                start is not None
                and end is not None
                and end > start
            ):
                # Bounds are known, but per-word
                # timing is not trustworthy.
                records = [{
                    "text": (
                        f"[{start:.2f}-{end:.2f}] "
                        f"{raw}"
                    ),
                    "start": start,
                    "end": end,
                }]
            else:
                records = [{
                    "text": raw,
                    "start": None,
                    "end": None,
                }]

        prepared.append({
            "id": (
                chunk.get("id")
                or f"chunk_{index + 1}"
            ),
            "records": records,
        })

    if not prepared:
        raise ValueError(
            "Smart Context chunks have no text"
        )

    return prepared


def _split_records(
    records: list[dict],
    limit: int,
    count_tokens,
) -> list[list[dict]]:
    """
    Make bounded input packets without
    inventing time bounds.
    """
    packets: list[list[dict]] = []
    current: list[dict] = []

    for record in records:
        if count_tokens(record["text"]) > limit:
            if current:
                packets.append(current)
                current = []

            raise ValueError(
                "Smart Context produced an oversized "
                "record without sufficiently granular "
                "word timestamps. Repair Smart Context "
                "references first."
            )

        trial = "\n".join(
            item["text"]
            for item in current + [record]
        )

        if (
            current
            and count_tokens(trial) > limit
        ):
            packets.append(current)
            current = []

        current.append(record)

    if current:
        packets.append(current)

    return packets


def _get_content(
    response: dict,
    response_format: str,
) -> tuple[str, Any]:
    choices = response.get("choices") or []

    if not choices:
        raise RuntimeError(
            "AI response contains no choices"
        )

    text = (
        choices[0].get("message") or {}
    ).get("content", "")

    if not isinstance(text, str) or not text.strip():
        raise RuntimeError(
            "AI returned empty content"
        )

    text = text.strip()

    if response_format != "json":
        return text, None

    try:
        return text, json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            "AI response is not valid JSON"
        ) from exc


def _normal_highlights(
    value: Any,
    bounds: tuple[
        float | None,
        float | None,
    ],
) -> list[dict]:
    if (
        not isinstance(value, dict)
        or not isinstance(
            value.get("highlights"),
            list,
        )
    ):
        raise ValueError(
            "Qwen must return JSON with a highlights array"
        )

    first, last = bounds
    valid = []

    for item in value["highlights"]:
        if not isinstance(item, dict):
            continue

        try:
            start = float(item["start"])
            end = float(item["end"])
        except (
            KeyError,
            TypeError,
            ValueError,
        ):
            continue

        if not (
            math.isfinite(start)
            and math.isfinite(end)
            and 0 <= start < end
        ):
            continue

        if (
            first is not None
            and start < first - 0.05
        ):
            continue

        if (
            last is not None
            and end > last + 0.05
        ):
            continue

        valid.append({
            **item,
            "start": round(start, 3),
            "end": round(end, 3),
        })

    return valid


def _deduplicate_highlights(
    highlights: list[dict],
) -> list[dict]:
    result = []

    ordered = sorted(
        highlights,
        key=lambda item: (
            item["start"],
            item["end"],
        ),
    )

    for item in ordered:
        duplicate = any(
            abs(
                item["start"] - old["start"]
            ) < 0.5
            and abs(
                item["end"] - old["end"]
            ) < 0.5
            for old in result
        )

        if not duplicate:
            result.append(item)

    return result


def _cache_table():
    """
    Lazy MySQL-backed cache.
    No filesystem JSON/SHA256 checkpoints.
    """
    from sqlalchemy import (
        Column,
        DateTime,
        MetaData,
        String,
        Table,
        Text,
        func,
    )
    from sqlalchemy.dialects.mysql import LONGTEXT

    metadata = MetaData()

    return Table(
        "workflow_ai_batch_cache",
        metadata,
        Column(
            "cache_key",
            String(64),
            primary_key=True,
        ),
        Column(
            "provider",
            String(32),
            nullable=False,
        ),
        Column(
            "model",
            String(255),
            nullable=False,
        ),
        Column(
            "payload",
            Text().with_variant(
                LONGTEXT(),
                "mysql",
            ),
            nullable=False,
        ),
        Column(
            "created_at",
            DateTime(),
            nullable=False,
            server_default=func.now(),
        ),
    )


def _cache_get(cache_key: str) -> dict | None:
    global _CACHE_READY

    from sqlalchemy import select
    from app.core.Database import engine

    table = _cache_table()

    with _CACHE_LOCK:
        if not _CACHE_READY:
            table.metadata.create_all(
                engine,
                tables=[table],
                checkfirst=True,
            )
            _CACHE_READY = True

    with engine.connect() as connection:
        row = connection.execute(
            select(table.c.payload).where(
                table.c.cache_key == cache_key
            )
        ).first()

    if not row:
        return None

    try:
        data = json.loads(row[0])
    except (TypeError, ValueError):
        return None

    return (
        data
        if isinstance(data, dict)
        else None
    )


def _cache_put(
    cache_key: str,
    provider: str,
    model: str,
    payload: dict,
) -> None:
    from sqlalchemy import insert
    from sqlalchemy.exc import IntegrityError
    from app.core.Database import engine

    table = _cache_table()

    record = {
        "cache_key": cache_key,
        "provider": provider,
        "model": model,
        "payload": json.dumps(
            payload,
            ensure_ascii=False,
        ),
    }

    try:
        with engine.begin() as connection:
            connection.execute(
                insert(table).values(**record)
            )
    except IntegrityError:
        # Another worker already saved this batch.
        pass


def _job_hash(*values: Any) -> str:
    payload = json.dumps(
        [CACHE_VERSION, *values],
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()


def _packet_bounds(
    records: list[dict],
) -> tuple[
    float | None,
    float | None,
]:
    first = next(
        (
            record.get("start")
            for record in records
            if record.get("start") is not None
        ),
        None,
    )

    last = next(
        (
            record.get("end")
            for record in reversed(records)
            if record.get("end") is not None
        ),
        None,
    )

    return first, last


def _batch_smart_context(
    provider: str,
    source: str,
    selected_model: str,
    chunks: list[dict],
    system_prompt: str,
    user_prompt: str,
    context_size: int,
    threads: int,
    temperature: float,
    max_tokens: int,
    response_format: str,
    progress: ProgressCallback | None = None,
    cancelled: CancelCallback | None = None,
) -> dict:
    highlights_mode = (
        response_format == "json"
        and "highlight" in (
            system_prompt + user_prompt
        ).lower()
    )

    path = None
    base = ""
    key = ""

    if source == "local":
        path = model_path(
            provider,
            selected_model,
        )

        selected_model = path.relative_to(
            MODELS_ROOT
            / provider_config(provider)["folder"]
        ).as_posix()

        with runtime.lock:
            model = runtime.load(
                path,
                context_size,
                threads,
            )

            def count_tokens(text: str) -> int:
                return runtime.count_tokens(
                    model,
                    text,
                )

    else:
        if not selected_model:
            raise ValueError(
                "Select an API model"
            )

        base, key = api_settings(provider)

        def count_tokens(text: str) -> int:
            return max(
                1,
                len(text.encode("utf-8")) // 2,
            )

    instruction = user_prompt.strip()

    if highlights_mode:
        instruction += (
            "\n\nSelect up to THREE meaningful "
            "highlights from THIS batch only. "
            "Return only a compact JSON object: "
            '{"highlights":[{"start":12.5,'
            '"end":18.0,"reason":"brief reason",'
            '"summary":"brief factual summary"}]}. '
            "Use absolute input timestamps in seconds, "
            "not relative timestamps. "
            "Each reason must be at most 15 words and "
            "each factual summary at most 30 words. "
            "Use only evidence from the input; "
            "never invent events or times. "
            'If none qualify, return {"highlights":[]}. '
            "Do not explain your reasoning or "
            "write text outside JSON."
        )

    # Qwen3 can disable excessive reasoning.
    qwen_no_think = (
        provider == "qwen"
        and "qwen3" in selected_model.lower()
    )

    output_budget = min(
        max_tokens,
        1024 if highlights_mode else max_tokens,
        max(128, context_size // 4),
    )

    prompt_tokens = count_tokens(
        system_prompt + "\n" + instruction
    )

    available_input = (
        context_size
        - output_budget
        - prompt_tokens
        - 512
    )

    if available_input < 256:
        raise ValueError(
            "System/User Prompt leaves too little "
            "model context for transcript"
        )

    # Keep input batches relatively small.
    input_budget = min(
        int(available_input * 0.8),
        900 if highlights_mode else available_input,
    )

    jobs: list[dict] = []

    for chunk in chunks:
        _check_cancelled(cancelled)

        packets = _split_records(
            chunk["records"],
            input_budget,
            count_tokens,
        )

        for packet in packets:
            jobs.append({
                "chunk_id": chunk["id"],
                "records": packet,
            })

    if not jobs:
        raise ValueError(
            "Smart Context produced no processing jobs"
        )

    total = len(jobs)

    _emit(
        progress,
        "context_ready",
        f"Prepared {total} bounded Qwen batches",
        5,
        processed=0,
        total=total,
        unit="chunks",
        force=True,
    )

    highlights: list[dict] = []
    parts: list[dict] = []

    usage_total = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    }

    completed = 0

    def infer(
        packet: list[dict],
        batch_number: int,
        strict: bool = False,
    ) -> tuple[str, Any, dict]:
        content = "\n".join(
            record["text"]
            for record in packet
        )

        request = instruction

        if strict and highlights_mode:
            request += (
                "\nReturn at most ONE highlight "
                "with a very short reason and summary."
            )

        messages = []

        if system_prompt:
            messages.append({
                "role": "system",
                "content": system_prompt,
            })

        message_text = (
            request
            + "\n\nInput data:\n"
            + content
        )

        # For Qwen3, place /no_think at the end.
        if qwen_no_think:
            message_text += "\n/no_think"

        messages.append({
            "role": "user",
            "content": message_text,
        })

        _check_cancelled(cancelled)

        if source == "local":
            response = runtime.chat(
                path=path,
                messages=messages,
                context_size=context_size,
                threads=threads,
                temperature=temperature,
                max_tokens=output_budget,
                response_format=response_format,
                progress=progress,
                cancelled=cancelled,
                batch_index=batch_number,
                batch_total=total,
                base_percent=(
                    5 + 90 * (batch_number - 1) / total
                ),
                percent_span=90 / total,
            )

        else:
            payload = {
                "model": selected_model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": output_budget,
                "stream": False,
            }

            if response_format == "json":
                payload["response_format"] = {
                    "type": "json_object",
                }

            response = http_json(
                f"{base}/chat/completions",
                key,
                payload,
                timeout=600,
            )

        choices = response.get("choices") or [{}]
        finish = choices[0].get("finish_reason")

        text, parsed = _get_content(
            response,
            response_format,
        )

        if (
            finish == "length"
            and response_format == "text"
        ):
            raise ValueError(
                "AI output exceeded max_output_tokens"
            )

        if highlights_mode:
            candidates = _normal_highlights(
                parsed,
                _packet_bounds(packet),
            )

            if (
                parsed.get("highlights")
                and not candidates
            ):
                raise ValueError(
                    "Qwen returned invalid/out-of-bounds "
                    "highlight timestamps"
                )

            maximum = 1 if strict else 3

            if len(candidates) > maximum:
                raise ValueError(
                    "Qwen returned too many highlights "
                    "for one batch"
                )

        return (
            text,
            parsed,
            response.get("usage") or {},
        )

    def process(
        packet: list[dict],
        batch_number: int,
        depth: int = 0,
    ) -> list[tuple[str, Any, dict]]:
        signature = _job_hash(
            provider,
            source,
            selected_model,
            system_prompt,
            instruction,
            temperature,
            context_size,
            output_budget,
            response_format,
            packet,
        )

        if highlights_mode:
            cached = _cache_get(signature)

            if (
                isinstance(cached, dict)
                and isinstance(
                    cached.get("highlights"),
                    list,
                )
            ):
                _emit(
                    progress,
                    "cache_reused",
                    (
                        f"Reused saved Qwen batch "
                        f"{batch_number}/{total}"
                    ),
                    5 + 90 * (batch_number - 1) / total,
                    processed=batch_number - 1,
                    total=total,
                    unit="chunks",
                    force=True,
                )

                return [
                    (
                        json.dumps(
                            {
                                "highlights": (
                                    cached["highlights"]
                                )
                            },
                            ensure_ascii=False,
                        ),
                        {
                            "highlights": (
                                cached["highlights"]
                            )
                        },
                        {},
                    )
                ]

        try:
            text, parsed, usage = infer(
                packet,
                batch_number,
                strict=depth >= 2,
            )

        except (ValueError, RuntimeError) as exc:
            # Split only recoverable output errors.
            # Never retry infrastructure errors blindly.
            cause = str(exc).lower()

            recoverable = any(
                term in cause
                for term in (
                    "max_output_tokens",
                    "not valid json",
                    "invalid/out-of-bounds",
                    "too many highlights",
                    "no visible content",
                )
            )

            if (
                not highlights_mode
                or not recoverable
                or len(packet) < 2
                or depth >= 4
            ):
                raise

            midpoint = len(packet) // 2

            _emit(
                progress,
                "splitting_batch",
                (
                    "Response too long/invalid; "
                    "reducing input batch"
                ),
                5 + 90 * (batch_number - 1) / total,
                processed=batch_number - 1,
                total=total,
                unit="chunks",
                force=True,
            )

            results = (
                process(
                    packet[:midpoint],
                    batch_number,
                    depth + 1,
                )
                + process(
                    packet[midpoint:],
                    batch_number,
                    depth + 1,
                )
            )

            combined = _deduplicate_highlights([
                item
                for _, part, _ in results
                for item in part.get("highlights", [])
            ])

            # Save the parent as well so future runs
            # do not retry the oversized packet.
            _cache_put(
                signature,
                provider,
                selected_model,
                {"highlights": combined},
            )

            return results

        if highlights_mode:
            candidates = _normal_highlights(
                parsed,
                _packet_bounds(packet),
            )

            # Persist each valid batch before proceeding.
            _cache_put(
                signature,
                provider,
                selected_model,
                {"highlights": candidates},
            )

        return [(text, parsed, usage)]

    for index, job in enumerate(jobs):
        _check_cancelled(cancelled)

        number = index + 1

        _emit(
            progress,
            "processing_chunk",
            (
                f"Processing Qwen chunk "
                f"{number}/{total}"
            ),
            5 + 90 * index / total,
            processed=index,
            total=total,
            unit="chunks",
            force=True,
        )

        results = process(
            job["records"],
            number,
        )

        for text, parsed, usage in results:
            for field in usage_total:
                usage_total[field] += int(
                    usage.get(field) or 0
                )

            if highlights_mode:
                highlights.extend(
                    _normal_highlights(
                        parsed,
                        _packet_bounds(
                            job["records"]
                        ),
                    )
                )

            else:
                parts.append({
                    "chunk_id": job["chunk_id"],
                    "part": number,
                    "text": text,
                    "json": parsed,
                })

        completed += 1

        _emit(
            progress,
            "chunk_completed",
            (
                f"Qwen chunk {number}/{total} "
                "completed"
            ),
            5 + 90 * completed / total,
            processed=completed,
            total=total,
            unit="chunks",
            force=True,
        )

    if highlights_mode:
        merged = {
            "highlights": _deduplicate_highlights(
                highlights
            )
        }

        return {
            "provider": provider,
            "source": source,
            "model": selected_model,
            "text": json.dumps(
                merged,
                ensure_ascii=False,
            ),
            "json": merged,
            "highlights": merged["highlights"],
            "finish_reason": "stop",
            "usage": usage_total,
            "batch": {
                "processed_parts": total,
                "source_chunks": len(chunks),
                "total_parts": total,
            },
        }

    merged = {"parts": parts}

    return {
        "provider": provider,
        "source": source,
        "model": selected_model,
        "text": json.dumps(
            merged,
            ensure_ascii=False,
        ),
        "json": merged,
        "finish_reason": "stop",
        "usage": usage_total,
        "batch": {
            "processed_parts": total,
            "source_chunks": len(chunks),
            "total_parts": total,
        },
    }


def execute_ai(
    provider: str,
    settings: dict,
    outputs: dict,
    progress: ProgressCallback | None = None,
    cancelled: CancelCallback | None = None,
) -> dict:
    provider_config(provider)

    source = str(
        settings.get("model_source") or "local"
    ).lower()

    if source not in {"local", "api"}:
        raise ValueError(
            "Execution source must be local or api"
        )

    selected_model = str(
        settings.get("model") or ""
    ).strip()

    user_prompt = str(
        settings.get("prompt") or ""
    )

    system_prompt = str(
        settings.get("system_prompt") or ""
    ).strip()

    input_value = selected_input(
        outputs,
        str(settings.get("input_path") or ""),
    )

    temperature = float(
        settings.get("temperature", 0.2)
    )

    max_tokens = int(
        settings.get("max_output_tokens", 2048)
    )

    context_size = int(
        settings.get("context_size", 4096)
    )

    threads = int(
        settings.get("threads", 4)
    )

    response_format = str(
        settings.get("response_format") or "text"
    )

    if not 0 <= temperature <= 2:
        raise ValueError(
            "Invalid temperature"
        )

    if not 1 <= max_tokens <= 16384:
        raise ValueError(
            "Invalid max output tokens"
        )

    if not 512 <= context_size <= 32768:
        raise ValueError(
            "Invalid context size"
        )

    if not 1 <= threads <= 16:
        raise ValueError(
            "Invalid CPU thread count"
        )

    if response_format not in {"text", "json"}:
        raise ValueError(
            "Invalid response format"
        )

    _check_cancelled(cancelled)

    chunks = _smart_chunks(input_value)

    if chunks is not None:
        return _batch_smart_context(
            provider,
            source,
            selected_model,
            chunks,
            system_prompt,
            user_prompt,
            context_size,
            threads,
            temperature,
            max_tokens,
            response_format,
            progress,
            cancelled,
        )

    # Normal single-request AI mode is preserved.
    input_text = text_from_input(input_value)

    if input_text:
        user_prompt = (
            user_prompt
            + "\n\nInput data:\n"
            + input_text
        ).strip()

    if not user_prompt.strip():
        raise ValueError(
            "Provide a prompt or connect an input"
        )

    if len(user_prompt) > 300000:
        raise ValueError(
            "Prompt exceeds the safety size limit"
        )

    if (
        provider == "qwen"
        and "qwen3" in selected_model.lower()
    ):
        user_prompt += "\n/no_think"

    messages = []

    if system_prompt:
        messages.append({
            "role": "system",
            "content": system_prompt,
        })

    messages.append({
        "role": "user",
        "content": user_prompt,
    })

    _emit(
        progress,
        "loading_model",
        "Preparing AI model",
        2,
        force=True,
    )

    if source == "local":
        path = model_path(
            provider,
            selected_model,
        )

        response = runtime.chat(
            path,
            messages,
            context_size,
            threads,
            temperature,
            max_tokens,
            response_format,
            progress,
            cancelled,
            1,
            1,
            5,
            90,
        )

        selected_model = path.relative_to(
            MODELS_ROOT
            / provider_config(provider)["folder"]
        ).as_posix()

    else:
        if not selected_model:
            raise ValueError(
                "Select an API model"
            )

        base, key = api_settings(provider)

        payload = {
            "model": selected_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }

        if response_format == "json":
            payload["response_format"] = {
                "type": "json_object",
            }

        _emit(
            progress,
            "api_request",
            "Waiting for AI API response",
            10,
            force=True,
        )

        response = http_json(
            f"{base}/chat/completions",
            key,
            payload,
            timeout=600,
        )

    _check_cancelled(cancelled)

    text, parsed = _get_content(
        response,
        response_format,
    )

    choices = response.get("choices") or [{}]
    finish = choices[0].get("finish_reason")

    if finish == "length":
        raise ValueError(
            "AI output exceeded max_output_tokens. "
            "This input is not Smart Context; "
            "connect the structured Smart Context "
            "output to enable bounded batches."
        )

    _emit(
        progress,
        "finalizing",
        "AI response ready",
        98,
        force=True,
    )

    return {
        "provider": provider,
        "source": source,
        "model": selected_model,
        "text": text,
        "json": parsed,
        "finish_reason": finish,
        "usage": response.get("usage") or {},
    }


def general_settings() -> dict:
    return {
        "model_source": "local",
        "model": "",
        "system_prompt": "",
        "prompt": "",
        "input_path": "",
        "temperature": 0.2,
        "max_output_tokens": 2048,
        "context_size": 4096,
        "threads": 4,
        "response_format": "text",
    }


def general_fields() -> dict:
    return {
        "model_source": {
            "type": "string",
            "title": "Execution Source",
            "enum": ["local", "api"],
            "default": "local",
        },
        "model": {
            "type": "string",
            "title": "AI Model",
        },
        "system_prompt": {
            "type": "string",
            "title": "System Prompt",
            "widget": "textarea",
        },
        "prompt": {
            "type": "string",
            "title": "User Prompt",
            "widget": "textarea",
        },
        "input_path": {
            "type": "string",
            "title": "Input from Previous Node",
            "widget": "upstream",
            "accepts": ["text", "json"],
        },
        "temperature": {
            "type": "number",
            "title": "Temperature",
            "minimum": 0,
            "maximum": 2,
        },
        "max_output_tokens": {
            "type": "integer",
            "title": "Max Output Tokens",
            "minimum": 1,
            "maximum": 16384,
        },
        "context_size": {
            "type": "integer",
            "title": "Local Context Size",
            "minimum": 512,
            "maximum": 32768,
        },
        "threads": {
            "type": "integer",
            "title": "CPU Threads",
            "minimum": 1,
            "maximum": 16,
        },
        "response_format": {
            "type": "string",
            "title": "Response Format",
            "enum": ["text", "json"],
        },
    }
