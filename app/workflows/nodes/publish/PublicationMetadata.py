from __future__ import annotations

import json
import os
import subprocess
import sys

from pathlib import Path
from typing import Any

from app.core.Config import PROJECT_ROOT as ROOT
from app.core.Database import SessionLocal
from app.models import WorkflowRun
from app.workflows.engine.InputResolver import resolve_input_path
from app.workflows.engine.Node import Node
from app.services.telegram.MetadataResolver import MetadataResolver
from app.workflows.storage.MediaStorage import models_root


class PublicationMetadataNode(Node):
    family = "publication_metadata"
    group = "Publish"
    icon = "lucide:wand-sparkles"

    operations = {
        "publish.publication_metadata": {
            "label": "AI Publication Metadata",
            "icon": "lucide:wand-sparkles",
            "description": (
                "Generate title, description, tags, hashtags, and thumbnail "
                "guidance from workflow narration or a transcript."
            ),
            "settings": {
                "language": "Arabic",
                "run_id_path": "",
                "metadata_mode": "smart_merge",
                "required_metadata_fields": ["title", "description", "tags", "hashtags"],
                "metadata_defaults": {},
            },
            "input_types": ["json"],
            "output_types": ["json"],
            "output_contract": {
                "type": "object",
                "required": ["metadata", "source_run_id"],
                "properties": {
                    "source_run_id": {"type": "integer"},
                    "metadata": {
                        "type": "object",
                        "required": ["title", "description"],
                        "properties": {
                            "title": {"type": "string"},
                            "description": {"type": "string"},
                        },
                    },
                },
            },
        }
    }

    parameter_fields = {
        "publish.publication_metadata": {
            "language": {
                "type": "string",
                "title": "Publication Language",
                "default": "Arabic",
                "description": "Language used for the generated metadata.",
            },
            "run_id_path": {
                "type": "string",
                "title": "Source Run",
                "widget": "upstream",
                "accepts": ["json"],
                "description": (
                    "Optional workflow run ID. Connect a Project node to use "
                    "its linked workflow automatically."
                ),
            },
            "metadata_mode": {
                "type": "string", "title": "Metadata Mode",
                "enum": ["manual", "ai_generate", "smart_merge", "ai_improve", "ask_if_missing"],
                "default": "smart_merge",
            },
            "required_metadata_fields": {
                "type": "array", "title": "Required Fields", "items": {"type": "string"},
            },
            "metadata_defaults": {
                "type": "object", "title": "Workflow Metadata Defaults",
            },
        }
    }

    @staticmethod
    def _source_run_id(
        node: dict[str, Any],
        outputs: dict[str, Any],
        workdir: Path,
    ) -> int:
        settings = node.get("settings") or {}
        configured_path = str(settings.get("run_id_path") or "").strip()

        if configured_path:
            value = resolve_input_path(outputs, configured_path)
            if type(value) is not int or value < 1:
                raise ValueError("Source Run must resolve to a workflow run ID")
            return value

        candidates: set[int] = set()
        for dependency_id in node.get("depends_on") or []:
            output = outputs.get(dependency_id)
            if not isinstance(output, dict):
                continue

            linked = output.get("linked_workflow")
            if isinstance(linked, dict):
                run_id = linked.get("run_id")
                if type(run_id) is int and run_id > 0:
                    candidates.add(run_id)

            run_id = output.get("run_id")
            if type(run_id) is int and run_id > 0:
                candidates.add(run_id)

        if len(candidates) > 1:
            raise ValueError(
                "Multiple connected workflow runs found. Select Source Run."
            )
        if candidates:
            return candidates.pop()

        try:
            run_id = int(workdir.name)
        except (TypeError, ValueError) as exc:
            raise ValueError("AI Publication Metadata requires a workflow run") from exc
        if run_id < 1:
            raise ValueError("AI Publication Metadata requires a workflow run")
        return run_id

    def execute_operation(
        self,
        operation: str,
        node: dict[str, Any],
        outputs: dict[str, Any],
        source: Path | None,
        workdir: Path,
    ) -> dict[str, Any]:
        run_id = self._source_run_id(node, outputs, workdir)

        from app.workflows.nodes.core.Project import workspace_identity
        owner_id, _project_id = workspace_identity(workdir)

        with SessionLocal() as db:
            run = db.get(WorkflowRun, run_id)
            if run is None or run.user_id != owner_id:
                raise ValueError("Source workflow run was not found")
            try:
                nodes = json.loads(run.workflow_json)
            except (TypeError, json.JSONDecodeError) as exc:
                raise ValueError("Source workflow run has an invalid definition") from exc

        if not isinstance(nodes, list):
            raise ValueError("Source workflow run has an invalid definition")

        settings = node.get("settings") or {}
        language = str(settings.get("language") or "Arabic")
        supplied: dict[str, Any] = {}
        project_values: dict[str, Any] = {}
        enhanced_input = any(
            key in settings
            for key in ("metadata_mode", "required_metadata_fields", "metadata_defaults")
        )
        for dependency_id in node.get("depends_on") or []:
            output = outputs.get(dependency_id)
            if not isinstance(output, dict):
                continue
            runtime = output.get("runtime_inputs")
            if isinstance(runtime, dict):
                supplied.update(runtime)
                enhanced_input = True
            metadata = output.get("metadata")
            provenance = output.get("metadata_provenance")
            if isinstance(metadata, dict):
                enhanced_input = True
                if isinstance(provenance, dict):
                    for key, value in metadata.items():
                        detail = provenance.get(key)
                        if isinstance(detail, dict) and detail.get("source") == "telegram":
                            supplied.setdefault(key, value)
                        else:
                            project_values.setdefault(key, value)
                else:
                    project_values.update(metadata)
        if not enhanced_input:
            return {
                "source_run_id": run_id,
                "metadata": generate_metadata(
                    run_id=run_id,
                    nodes=nodes,
                    language=language,
                ),
            }

        defaults = settings.get("metadata_defaults") if isinstance(settings.get("metadata_defaults"), dict) else {}
        effective_language = str(supplied.get("language") or language).strip() or "Arabic"
        defaults = {"language": effective_language, **defaults}
        required = settings.get("required_metadata_fields") or ["title", "description", "tags", "hashtags"]
        if not isinstance(required, list) or any(not isinstance(item, str) for item in required):
            raise ValueError("Required metadata fields must be a string list")

        def generate(fields, _context):
            generated = generate_metadata(run_id=run_id, nodes=nodes, language=effective_language)
            return {field: generated[field] for field in fields if field in generated}

        resolution = MetadataResolver.resolve(
            mode=str(settings.get("metadata_mode") or "smart_merge"),
            user_values=supplied,
            project_values=project_values,
            workflow_defaults=defaults,
            required_fields=required,
            ai_generate=generate,
        )
        return {
            "source_run_id": run_id,
            "metadata": resolution["values"],
            "metadata_provenance": resolution["fields"],
            "metadata_resolution": {
                "mode": resolution["mode"], "missing": resolution["missing"],
                "complete": resolution["complete"],
                "needs_user_input": resolution["needs_user_input"],
            },
        }


SYSTEM_PROMPT = """
You are a professional YouTube metadata specialist.

Analyze the supplied video narration or transcript.

Generate accurate and engaging publication metadata.

Rules:

- Write in Arabic unless another language is requested.
- Title must contain no more than 100 characters.
- Description must contain no more than 5000 characters.
- Make the title attractive but accurate.
- Do not invent characters, movie names or events.
- Avoid misleading clickbait.
- Avoid revealing the ending unnecessarily.
- Generate relevant tags and hashtags.
- Include relevant hashtags in the description.
- Thumbnail text must be short and readable.
- Thumbnail prompt must describe a cinematic composition.
- Return valid JSON only.

Required structure:

{
    "title": "",
    "description": "",
    "tags": [],
    "hashtags": [],
    "thumbnail_text": "",
    "thumbnail_prompt": "",
    "category": "",
    "language": "",
    "summary": ""
}
""".strip()


def _collect_text(value: Any) -> list[str]:

    if isinstance(value, str):

        value = value.strip()

        return [value] if value else []

    if isinstance(value, list):

        result = []

        for item in value:
            result.extend(_collect_text(item))

        return result

    if isinstance(value, dict):

        for key in (
            "text",
            "narration",
            "transcript",
            "segments",
            "chunks",
            "items",
            "results",
        ):

            if key in value:

                result = _collect_text(value[key])

                if result:
                    return result

    return []


def _find_content(
    value: Any,
    key: str,
    depth: int = 0,
) -> list[str]:

    if depth > 8:
        return []

    if isinstance(value, list):

        result = []

        for item in value:

            result.extend(
                _find_content(
                    item,
                    key,
                    depth + 1,
                )
            )

        return result

    if isinstance(value, dict):

        if key in value:

            result = _collect_text(value[key])

            if result:
                return result

        result = []

        for name in (
            "json",
            "data",
            "output",
            "result",
            "items",
            "results",
            "chunks",
        ):

            if name in value:

                result.extend(
                    _find_content(
                        value[name],
                        key,
                        depth + 1,
                    )
                )

        return result

    return []


def load_video_content(
    run_id: int,
    nodes: list[dict],
) -> str:

    from app.workflows.storage.WorkflowArtifactStore import (
        load_record,
    )

    candidates = []

    for node in nodes:

        node_id = node.get("id")

        if not node_id:
            continue

        record = load_record(
            run_id=run_id,
            node_id=node_id,
        )

        if record is None:
            continue

        payload, _fingerprint = record

        for key, priority in (
            ("narration", 3),
            ("transcript", 2),
            ("segments", 1),
        ):

            parts = _find_content(
                payload,
                key,
            )

            if not parts:
                continue

            unique = list(
                dict.fromkeys(parts)
            )

            text = "\n".join(unique).strip()

            if len(text) >= 50:

                candidates.append((
                    priority,
                    len(text),
                    text,
                ))

    if not candidates:

        raise ValueError(
            "AI Metadata: no usable narration or "
            "transcript found in the linked workflow."
        )

    candidates.sort(
        key=lambda item: (
            item[0],
            item[1],
        ),
        reverse=True,
    )

    return candidates[0][2]


def resolve_qwen_python() -> Path:

    configured = os.environ.get(
        "CLIPTORA_QWEN_PYTHON"
    )

    candidates = []

    if configured:
        candidates.append(Path(configured))
    else:

        candidates.extend([
            ROOT / ".venv-qwen/Scripts/python.exe",
            ROOT / "backend/.venv-qwen/Scripts/python.exe",
            ROOT / ".venv-qwen/bin/python",
            Path(sys.executable),
        ])

    for candidate in candidates:

        if candidate.is_file():

            check = subprocess.run(
                [
                    str(candidate),
                    "-c",
                    "import llama_cpp",
                ],
                capture_output=True,
                timeout=30,
            )

            if check.returncode == 0:
                return candidate.resolve()

    raise ValueError(
        "Qwen Python environment not found. "
        "Configure CLIPTORA_QWEN_PYTHON."
    )


def resolve_model() -> Path:

    configured = os.environ.get(
        "CLIPTORA_QWEN_MODEL"
    )

    if configured:

        model = Path(configured).resolve()

        if model.is_file():
            return model

        raise ValueError(
            "Configured Qwen model does not exist"
        )

    candidates = set()

    for directory in (
        models_root() / "llm",
        models_root(),
        ROOT / "models",
    ):

        if not directory.is_dir():
            continue

        for model in directory.rglob("*.gguf"):

            name = model.name.lower()

            if (
                "qwen3-4b" in name
                and "q4_k_m" in name
            ):

                candidates.add(
                    model.resolve()
                )

    if len(candidates) == 1:

        return next(iter(candidates))

    if not candidates:

        raise ValueError(
            "Qwen3-4B-Q4_K_M model not found. "
            "Configure CLIPTORA_QWEN_MODEL."
        )

    raise ValueError(
        "Multiple Qwen models found. "
        "Configure CLIPTORA_QWEN_MODEL."
    )


def _sample_content(
    text: str,
    limit: int = 12000,
) -> str:

    if len(text) <= limit:
        return text

    # Preserve excerpts from beginning, middle and end.

    size = limit // 3

    middle = len(text) // 2

    return "\n\n[...]\n\n".join([
        text[:size],
        text[
            middle - size // 2:
            middle + size // 2
        ],
        text[-size:],
    ])


def _parse_json(text: str) -> dict:

    decoder = json.JSONDecoder()

    for index, character in enumerate(text):

        if character != "{":
            continue

        try:

            result, _ = decoder.raw_decode(
                text[index:]
            )

            if (
                isinstance(result, dict)
                and isinstance(
                    result.get("title"),
                    str,
                )
                and isinstance(
                    result.get("description"),
                    str,
                )
            ):

                return result

        except json.JSONDecodeError:
            continue

    raise ValueError(
        "Qwen did not return valid publication metadata"
    )


def validate_metadata(data: dict) -> dict:

    title = str(
        data.get("title") or ""
    ).strip()

    description = str(
        data.get("description") or ""
    ).strip()

    if not title or not description:

        raise ValueError(
            "AI title or description is empty"
        )

    def clean_list(key):

        value = data.get(key, [])

        if not isinstance(value, list):
            return []

        return list(dict.fromkeys(
            item.strip()
            for item in value
            if isinstance(item, str)
            and item.strip()
        ))

    return {
        "title": title[:100],
        "description": description[:5000],
        "tags": clean_list("tags")[:30],
        "hashtags": clean_list("hashtags")[:10],
        "thumbnail_text": str(
            data.get("thumbnail_text") or ""
        )[:80],
        "thumbnail_prompt": str(
            data.get("thumbnail_prompt") or ""
        )[:2000],
        "category": str(
            data.get("category") or ""
        ),
        "language": str(
            data.get("language") or ""
        ),
        "summary": str(
            data.get("summary") or ""
        ),
    }


def generate_metadata(
    *,
    run_id: int,
    nodes: list[dict],
    language: str = "Arabic",
) -> dict:

    content = load_video_content(
        run_id,
        nodes,
    )

    python = resolve_qwen_python()

    model = resolve_model()

    payload = {
        "model": str(model),
        "language": language,
        "content": _sample_content(content),
    }

    env = dict(os.environ)

    env["PYTHONIOENCODING"] = "utf-8"

    process = subprocess.run(
        [
            str(python),
            str(Path(__file__).resolve()),
            "--worker",
        ],
        input=json.dumps(
            payload,
            ensure_ascii=False,
        ),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=3600,
    )

    if process.returncode != 0:

        raise RuntimeError(
            "AI metadata generation failed: "
            + process.stderr[-1500:]
        )

    return validate_metadata(
        _parse_json(process.stdout)
    )


def _worker():

    from llama_cpp import Llama

    payload = json.loads(
        sys.stdin.read()
    )

    llm = Llama(
        model_path=payload["model"],
        n_ctx=8192,
        n_threads=max(
            1,
            min(6, os.cpu_count() or 4),
        ),
        n_batch=128,
        n_gpu_layers=0,
        verbose=False,
    )

    content = payload["content"]

    # Fit transcript into the available context.

    tokens = llm.tokenize(
        content.encode("utf-8"),
        add_bos=False,
    )

    if len(tokens) > 4500:

        tokens = (
            tokens[:1500]
            + tokens[
                len(tokens) // 2 - 750:
                len(tokens) // 2 + 750
            ]
            + tokens[-1500:]
        )

        content = llm.detokenize(
            tokens
        ).decode(
            "utf-8",
            errors="ignore",
        )

    response = llm.create_chat_completion(
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": (
                    "Generate metadata in "
                    + payload["language"]
                    + ".\n\nVIDEO CONTENT:\n"
                    + content
                    + "\n\n/no_think"
                ),
            },
        ],
        temperature=0.5,
        max_tokens=1600,
    )

    output = response["choices"][0][
        "message"
    ]["content"]

    metadata = validate_metadata(
        _parse_json(output or "")
    )

    print(
        json.dumps(
            metadata,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":

    if "--worker" in sys.argv:
        _worker()
