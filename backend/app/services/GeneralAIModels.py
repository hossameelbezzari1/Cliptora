
from __future__ import annotations

import gc
import json
import math
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from app.helpers.Transcript import input_path


PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODELS_ROOT = PROJECT_ROOT / "models"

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


# ============================================================
# PROVIDER DISCOVERY
# ============================================================

def provider_config(provider: str) -> dict:
    key = str(provider).strip().lower()

    if key not in PROVIDERS:
        raise ValueError(
            f"Unknown AI provider: {provider}"
        )

    return PROVIDERS[key]


def local_models(provider: str) -> list[dict]:
    config = provider_config(provider)
    root = (MODELS_ROOT / config["folder"]).resolve()

    if not root.is_dir():
        return []

    results = []

    for path in sorted(root.rglob("*.gguf")):
        resolved = path.resolve()

        if not resolved.is_relative_to(root):
            continue

        if not resolved.is_file():
            continue

        results.append({
            "id": resolved.relative_to(root).as_posix(),
            "name": path.name,
            "source": "local",
            "size_bytes": path.stat().st_size,
            "path": str(resolved),
        })

    return results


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
    method = "GET"

    if payload is not None:
        data = json.dumps(
            payload,
            ensure_ascii=False,
        ).encode("utf-8")

        headers["Content-Type"] = "application/json"
        method = "POST"

    request = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method=method,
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

    if not isinstance(result, dict):
        raise RuntimeError(
            "AI API returned a non-object response"
        )

    if result.get("error"):
        raise RuntimeError(
            "AI API reported an error"
        )

    return result


def api_models(provider: str) -> list[dict]:
    base, key = api_settings(provider)

    result = http_json(
        f"{base}/models",
        key,
        timeout=20,
    )

    entries = result.get("data", [])

    if not isinstance(entries, list):
        raise RuntimeError(
            "API did not return a valid model list"
        )

    models = []

    for entry in entries:
        if not isinstance(entry, dict):
            continue

        model_id = entry.get("id")

        if isinstance(model_id, str) and model_id.strip():
            models.append({
                "id": model_id,
                "name": model_id,
                "source": "api",
            })

    return sorted(
        models,
        key=lambda item: item["name"].lower(),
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


# ============================================================
# PROGRESS AND CANCELLATION
# ============================================================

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
        "stage": str(stage),
        "message": str(message),
        "progress": round(
            max(0.0, min(99.0, float(percent))),
            2,
        ),
    }

    for key, value in metrics.items():
        if value is not None:
            event[key] = value

    progress(event)


def _check_cancelled(
    cancelled: CancelCallback | None,
) -> None:
    if callable(cancelled) and cancelled():
        raise RuntimeError(
            "AI execution cancelled by user"
        )


# ============================================================
# LOCAL GGUF RUNTIME
# ============================================================

class LocalRuntime:
    """
    One GGUF model loaded at a time.

    The lock protects model loading and inference.
    Streaming emits progress without loading the
    model repeatedly.
    """

    def __init__(self):
        self.lock = threading.RLock()
        self.model = None
        self.model_path = ""
        self.context_size = 0
        self.threads = 0

    def unload(self):
        with self.lock:
            self.model = None
            self.model_path = ""
            self.context_size = 0
            self.threads = 0
            gc.collect()

    def load(
        self,
        path: Path,
        context_size: int,
        threads: int,
    ):
        with self.lock:
            if (
                self.model is not None
                and self.model_path == str(path)
                and self.context_size == context_size
                and self.threads == threads
            ):
                return self.model

            self.unload()

            try:
                from llama_cpp import Llama
            except ImportError as exc:
                raise RuntimeError(
                    "llama-cpp-python is not installed "
                    "in the CLIPTORA backend environment."
                ) from exc

            try:
                model = Llama(
                    model_path=str(path),
                    n_ctx=context_size,
                    n_threads=threads,
                    n_gpu_layers=0,
                    n_batch=128,
                    verbose=False,
                )
            except Exception as exc:
                raise RuntimeError(
                    f"Cannot load {path.name}: {exc}"
                ) from exc

            self.model = model
            self.model_path = str(path)
            self.context_size = context_size
            self.threads = threads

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
                    "type": "json_object"
                }

            stream = model.create_chat_completion(
                **kwargs
            )

            pieces = []
            finish_reason = None
            chunk_usage = {}
            generated_tokens = 0
            last_emit = 0.0
            last_counted_pieces = 0
            started = time.monotonic()

            def send_progress(force=False):
                nonlocal last_emit
                nonlocal generated_tokens
                nonlocal last_counted_pieces

                now = time.monotonic()

                if not force and now - last_emit < 0.75:
                    return

                # Count actual accumulated output text
                # with this model's tokenizer.
                if len(pieces) != last_counted_pieces:
                    generated_tokens = self.count_tokens(
                        model,
                        "".join(pieces),
                    )
                    last_counted_pieces = len(pieces)

                # The current batch's contribution is
                # an estimate, not elapsed-time progress.
                estimated_ratio = min(
                    generated_tokens / max(1, max_tokens),
                    0.95,
                )

                percent = (
                    base_percent
                    + percent_span * estimated_ratio
                )

                elapsed = max(
                    0.001,
                    now - started,
                )

                speed = generated_tokens / elapsed

                _emit(
                    progress,
                    "generating_tokens",
                    (
                        f"Qwen: chunk {batch_index}/{batch_total}"
                        f" | {generated_tokens} tokens"
                        f" | {speed:.1f} tok/s"
                    ),
                    percent,
                    processed=batch_index - 1,
                    total=batch_total,
                    unit="chunks",
                    speed=speed,
                )

                last_emit = now

            try:
                send_progress(force=True)

                for event in stream:
                    _check_cancelled(cancelled)

                    if not isinstance(event, dict):
                        continue

                    usage = event.get("usage")

                    if isinstance(usage, dict):
                        chunk_usage = usage

                    choices = event.get("choices") or []

                    if not choices:
                        continue

                    choice = choices[0]

                    delta = choice.get("delta") or {}

                    piece = delta.get("content")

                    if isinstance(piece, str) and piece:
                        pieces.append(piece)

                    reason = choice.get("finish_reason")

                    if reason:
                        finish_reason = reason

                    send_progress()

                send_progress(force=True)

            finally:
                close = getattr(stream, "close", None)

                if callable(close):
                    close()

            if len(pieces) != last_counted_pieces:
                generated_tokens = self.count_tokens(
                    model,
                    "".join(pieces),
                )

            text = "".join(pieces)

            if not text.strip():
                raise RuntimeError(
                    "AI model returned empty content"
                )

            if finish_reason == "length":
                raise ValueError(
                    "AI output exceeded max_output_tokens "
                    "before completing its response"
                )

            _emit(
                progress,
                "chunk_generated",
                (
                    f"Completed chunk {batch_index}/"
                    f"{batch_total} | "
                    f"{generated_tokens} tokens"
                ),
                base_percent + percent_span,
                processed=batch_index,
                total=batch_total,
                unit="chunks",
                force=True,
            )

            if not chunk_usage:
                chunk_usage = {
                    "completion_tokens": generated_tokens
                }

            return {
                "choices": [{
                    "message": {
                        "role": "assistant",
                        "content": text,
                    },
                    "finish_reason": finish_reason or "stop",
                }],
                "usage": chunk_usage,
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
        if len(entries) == 1:
            selected = entries[0]["id"]
        else:
            raise ValueError(
                "Multiple models detected. "
                "Select a model in the node."
            )

    for entry in entries:
        if entry["id"] == selected:
            return Path(entry["path"])

    raise FileNotFoundError(
        f"Selected local model not found: {selected}"
    )


# ============================================================
# SMART CONTEXT INPUT COMPRESSION
# ============================================================

def _smart_chunks(value: Any) -> list[dict] | None:
    if not (
        isinstance(value, dict)
        and value.get("method") == "smart_context"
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

        raw_text = str(
            chunk.get("text") or ""
        ).strip()

        if not raw_text:
            continue

        references = chunk.get("references") or []
        words = raw_text.split()

        aligned = (
            isinstance(references, list)
            and len(references) == len(words)
            and all(
                isinstance(ref, dict)
                and isinstance(
                    ref.get("start"), (float, int)
                )
                and isinstance(
                    ref.get("end"), (float, int)
                )
                for ref in references
            )
        )

        records = []

        if aligned:
            for offset in range(
                0,
                len(words),
                12,
            ):
                group = references[offset:offset + 12]

                segment = " ".join(
                    words[offset:offset + 12]
                )

                start = float(group[0]["start"])
                end = float(group[-1]["end"])

                records.append({
                    "text": (
                        f"[{start:.2f}-{end:.2f}] "
                        f"{segment}"
                    ),
                    "start": start,
                    "end": end,
                })

        else:
            start = None
            end = None

            if isinstance(references, list):
                for ref in references:
                    if (
                        isinstance(ref, dict)
                        and isinstance(
                            ref.get("start"),
                            (int, float),
                        )
                    ):
                        start = float(ref["start"])
                        break

                for ref in reversed(references):
                    if (
                        isinstance(ref, dict)
                        and isinstance(
                            ref.get("end"),
                            (int, float),
                        )
                    ):
                        end = float(ref["end"])
                        break

            records.append({
                "text": raw_text,
                "start": start,
                "end": end,
            })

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


# ============================================================
# TOKEN-AWARE CHUNKING
# ============================================================

def _split_records(
    records: list[dict],
    limit: int,
    count_tokens,
) -> list[list[dict]]:
    packets = []
    current = []

    def subdivide(record: dict) -> list[dict]:
        if count_tokens(record["text"]) <= limit:
            return [record]

        words = record["text"].split()

        if len(words) <= 1:
            raise ValueError(
                "A single input item exceeds "
                "the model context budget"
            )

        midpoint = len(words) // 2

        left = {
            "text": " ".join(words[:midpoint]),
            "start": record["start"],
            "end": None,
        }

        right = {
            "text": " ".join(words[midpoint:]),
            "start": None,
            "end": record["end"],
        }

        return subdivide(left) + subdivide(right)

    for record in records:
        for piece in subdivide(record):
            trial = current + [piece]

            trial_text = "\n".join(
                item["text"]
                for item in trial
            )

            if (
                current
                and count_tokens(trial_text) > limit
            ):
                packets.append(current)
                current = []

            current.append(piece)

    if current:
        packets.append(current)

    return packets


# ============================================================
# RESPONSE PARSING
# ============================================================

def _get_content(
    response: dict,
    response_format: str,
) -> tuple[str, Any]:
    choices = response.get("choices") or []

    if not choices:
        raise RuntimeError(
            "AI response contains no choices"
        )

    message = choices[0].get("message") or {}
    content = message.get("content", "")

    if not isinstance(content, str):
        raise RuntimeError(
            "AI returned unsupported content"
        )

    text = content.strip()

    if not text:
        raise RuntimeError(
            "AI model returned empty content"
        )

    parsed = None

    if response_format == "json":
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(
                "AI response is not valid JSON"
            ) from exc

    return text, parsed


def _normal_highlights(
    value: Any,
    bounds: tuple[
        float | None,
        float | None,
    ],
) -> list[dict]:
    if not isinstance(value, dict):
        raise ValueError(
            "Qwen must return a JSON object"
        )

    highlights = value.get("highlights")

    if not isinstance(highlights, list):
        raise ValueError(
            "Qwen must return JSON containing "
            "a highlights array"
        )

    start_bound, end_bound = bounds
    valid = []

    for item in highlights:
        if not isinstance(item, dict):
            continue

        try:
            start = float(item["start"])
            end = float(item["end"])
        except (
            KeyError,
            ValueError,
            TypeError,
        ):
            continue

        if not (
            math.isfinite(start)
            and math.isfinite(end)
        ):
            continue

        if not 0 <= start < end:
            continue

        if (
            start_bound is not None
            and start < start_bound - 0.05
        ):
            continue

        if (
            end_bound is not None
            and end > end_bound + 0.05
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
        key=lambda row: (
            row["start"],
            row["end"],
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


# ============================================================
# DYNAMIC SMART CONTEXT EXECUTION
# ============================================================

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

        selected_model = (
            path.relative_to(
                MODELS_ROOT
                / provider_config(provider)["folder"]
            ).as_posix()
        )

    else:
        if not selected_model:
            raise ValueError(
                "Select an API model"
            )

        base, key = api_settings(provider)

    safe_output = min(
        max_tokens,
        max(128, context_size // 4),
    )

    instruction = user_prompt.strip()

    if highlights_mode:
        instruction += (
            "\n\nReturn strictly valid JSON "
            "with this structure: "
            '{"highlights":['
            '{"start":0.0,"end":1.0,'
            '"reason":"...",'
            '"summary":"..."}'
            "]}. "
            "Choose only scenes supported by "
            "the timestamped input. "
            "Never invent timestamps. "
            "If nothing qualifies, return "
            '{"highlights":[]}.'
        )

    _emit(
        progress,
        "preparing_context",
        "Preparing timestamped transcript batches",
        2,
        force=True,
    )

    if source == "local":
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

            instruction_tokens = count_tokens(
                system_prompt + "\n" + instruction
            )

    else:
        def count_tokens(text: str) -> int:
            return max(
                1,
                len(text.encode("utf-8")) // 2,
            )

        instruction_tokens = count_tokens(
            system_prompt + "\n" + instruction
        )

    budget = (
        context_size
        - safe_output
        - 512
        - instruction_tokens
    )

    if budget < 256:
        raise ValueError(
            "System/User Prompt plus output reserve "
            "leaves too little context for transcript"
        )

    budget = int(budget * 0.85)

    # Precompute every packet, so the total number
    # of chunks is known before inference starts.
    jobs = []

    for chunk in chunks:
        _check_cancelled(cancelled)

        packets = _split_records(
            chunk["records"],
            budget,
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

    total_jobs = len(jobs)

    _emit(
        progress,
        "context_ready",
        f"Prepared {total_jobs} Qwen batches",
        5,
        processed=0,
        total=total_jobs,
        unit="chunks",
        force=True,
    )

    all_highlights = []
    batch_results = []

    usage_total = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    }

    for index, job in enumerate(jobs):
        _check_cancelled(cancelled)

        batch_number = index + 1

        content = "\n".join(
            record["text"]
            for record in job["records"]
        )

        messages = []

        if system_prompt:
            messages.append({
                "role": "system",
                "content": system_prompt,
            })

        messages.append({
            "role": "user",
            "content": (
                instruction
                + "\n\nInput data:\n"
                + content
            ),
        })

        batch_base = (
            5.0 + 90.0 * index / total_jobs
        )

        batch_span = (
            90.0 / total_jobs
        )

        _emit(
            progress,
            "processing_chunk",
            (
                f"Processing Qwen chunk "
                f"{batch_number}/{total_jobs}"
            ),
            batch_base,
            processed=index,
            total=total_jobs,
            unit="chunks",
            force=True,
        )

        if source == "local":
            response = runtime.chat(
                path=path,
                messages=messages,
                context_size=context_size,
                threads=threads,
                temperature=temperature,
                max_tokens=safe_output,
                response_format=response_format,
                progress=progress,
                cancelled=cancelled,
                batch_index=batch_number,
                batch_total=total_jobs,
                base_percent=batch_base,
                percent_span=batch_span,
            )

        else:
            payload = {
                "model": selected_model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": safe_output,
                "stream": False,
            }

            if response_format == "json":
                payload["response_format"] = {
                    "type": "json_object"
                }

            response = http_json(
                f"{base}/chat/completions",
                key,
                payload,
                timeout=600,
            )

        text, parsed = _get_content(
            response,
            response_format,
        )

        usage = response.get("usage") or {}

        for name in usage_total:
            usage_total[name] += int(
                usage.get(name) or 0
            )

        if highlights_mode:
            packet = job["records"]

            first_start = next(
                (
                    record["start"]
                    for record in packet
                    if record["start"] is not None
                ),
                None,
            )

            last_end = next(
                (
                    record["end"]
                    for record in reversed(packet)
                    if record["end"] is not None
                ),
                None,
            )

            candidates = _normal_highlights(
                parsed,
                (first_start, last_end),
            )

            all_highlights.extend(candidates)

        else:
            batch_results.append({
                "chunk_id": job["chunk_id"],
                "part": batch_number,
                "text": text,
                "json": parsed,
            })

        _emit(
            progress,
            "chunk_completed",
            (
                f"Qwen chunk {batch_number}/"
                f"{total_jobs} completed"
            ),
            5.0 + 90.0 * batch_number / total_jobs,
            processed=batch_number,
            total=total_jobs,
            unit="chunks",
            force=True,
        )

    _emit(
        progress,
        "merging_results",
        "Merging Qwen batch outputs",
        97,
        processed=total_jobs,
        total=total_jobs,
        unit="chunks",
        force=True,
    )

    if highlights_mode:
        merged = {
            "highlights": _deduplicate_highlights(
                all_highlights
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
                "processed_parts": total_jobs,
                "source_chunks": len(chunks),
                "total_parts": total_jobs,
            },
        }

    result = {
        "parts": batch_results
    }

    return {
        "provider": provider,
        "source": source,
        "model": selected_model,
        "text": json.dumps(
            result,
            ensure_ascii=False,
        ),
        "json": result,
        "finish_reason": "stop",
        "usage": usage_total,
        "batch": {
            "processed_parts": total_jobs,
            "source_chunks": len(chunks),
            "total_parts": total_jobs,
        },
    }


# ============================================================
# MAIN EXECUTION
# ============================================================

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
        raise ValueError("Invalid temperature")

    if not 1 <= max_tokens <= 16384:
        raise ValueError("Invalid max output tokens")

    if not 512 <= context_size <= 32768:
        raise ValueError("Invalid context size")

    if not 1 <= threads <= 16:
        raise ValueError("Invalid CPU thread count")

    if response_format not in {"text", "json"}:
        raise ValueError("Invalid response format")

    _check_cancelled(cancelled)

    chunks = _smart_chunks(input_value)

    if chunks is not None:
        return _batch_smart_context(
            provider=provider,
            source=source,
            selected_model=selected_model,
            chunks=chunks,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            context_size=context_size,
            threads=threads,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
            progress=progress,
            cancelled=cancelled,
        )

    # Keep normal execution for other AI nodes.
    input_text = text_from_input(input_value)

    if input_text:
        if user_prompt.strip():
            user_prompt += (
                "\n\nInput data:\n" + input_text
            )
        else:
            user_prompt = input_text

    if not user_prompt.strip():
        raise ValueError(
            "Provide a prompt or connect an input"
        )

    if len(user_prompt) > 300000:
        raise ValueError(
            "Prompt exceeds the safety size limit"
        )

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
            path=path,
            messages=messages,
            context_size=context_size,
            threads=threads,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
            progress=progress,
            cancelled=cancelled,
            batch_index=1,
            batch_total=1,
            base_percent=5.0,
            percent_span=90.0,
        )

        selected_model = (
            path.relative_to(
                MODELS_ROOT
                / provider_config(provider)["folder"]
            ).as_posix()
        )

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
                "type": "json_object"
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
        "finish_reason": choices[0].get(
            "finish_reason"
        ),
        "usage": response.get("usage") or {},
    }


# ============================================================
# NODE SETTINGS
# ============================================================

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
