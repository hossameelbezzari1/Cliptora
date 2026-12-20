from __future__ import annotations

import io
import json
import math
import os
import pickle
import re
import shutil
import tempfile

from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

from app.workflows.engine.Node import Node
from app.workflows.engine.InputResolver import resolve_input_path


from app.core.Config import PROJECT_ROOT
from app.workflows.storage.MediaStorage import (
    browser_sessions_root,
    storage_root as cliptora_storage_root,
)

STORAGE_ROOT = browser_sessions_root()
LEGACY_STORAGE_ROOT = cliptora_storage_root() / "pickle"

MAX_FILE_SIZE = 32 * 1024 * 1024

FILE_LOCK = RLock()


class RestrictedUnpickler(pickle.Unpickler):

    def find_class(self, module, name):
        raise pickle.UnpicklingError(
            "Loading external Python classes is not allowed"
        )

    def persistent_load(self, pid):
        raise pickle.UnpicklingError(
            "Persistent objects are not allowed"
        )


def normalize_name(value: Any) -> str:
    value = str(value or "").strip().lower()
    value = value.removeprefix("@")

    if not re.fullmatch(
        r"[a-z0-9][a-z0-9_-]{0,79}", value
    ):
        raise ValueError(
            "Platform and account must contain only "
            "letters, numbers, underscores or hyphens"
        )

    return value


def storage_root() -> Path:
    STORAGE_ROOT.mkdir(
        parents=True,
        exist_ok=True,
    )

    if STORAGE_ROOT.is_symlink():
        raise ValueError("Invalid storage directory")

    return STORAGE_ROOT.resolve()


def storage_roots() -> list[Path]:
    roots = [storage_root()]
    if LEGACY_STORAGE_ROOT.exists():
        if LEGACY_STORAGE_ROOT.is_symlink():
            raise ValueError("Invalid legacy storage directory")
        roots.append(LEGACY_STORAGE_ROOT.resolve())
    return roots


def account_path(
    platform: str,
    account: str,
    extension: str = ".pkl",
) -> Path:

    platform = normalize_name(platform)
    account = normalize_name(account)

    root = storage_root()

    path = root / f"{platform}_{account}{extension}"

    if path.is_symlink():
        raise ValueError("Symbolic links are not allowed")

    if not path.resolve().is_relative_to(root):
        raise ValueError("Invalid storage path")

    if not path.exists():
        for legacy_root in storage_roots()[1:]:
            legacy_path = legacy_root / path.name
            if legacy_path.is_symlink():
                raise ValueError("Symbolic links are not allowed")
            if legacy_path.is_file() and legacy_path.resolve().is_relative_to(legacy_root):
                return legacy_path

    return path


def validate_data(
    value: Any,
    depth: int = 0,
) -> None:

    if depth > 100:
        raise ValueError("Data nesting limit exceeded")

    if value is None:
        return

    if type(value) in (str, bool, int):
        return

    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError("Non-finite number")
        return

    if type(value) is list:
        for item in value:
            validate_data(item, depth + 1)
        return

    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError(
                    "Dictionary keys must be strings"
                )

            validate_data(item, depth + 1)

        return

    raise TypeError(
        f"Unsupported data type: {type(value).__name__}"
    )


def atomic_write(
    path: Path,
    content: bytes,
    overwrite: bool = False,
) -> None:

    if len(content) > MAX_FILE_SIZE:
        raise ValueError("Maximum file size exceeded")

    if path.exists() and not overwrite:
        raise FileExistsError(
            "Account file already exists"
        )

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=path.parent,
            prefix=".pickle_",
            suffix=".tmp",
            delete=False,
        ) as temp:

            temp_path = Path(temp.name)

            temp.write(content)
            temp.flush()

            os.fsync(temp.fileno())

        os.replace(temp_path, path)

    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink(missing_ok=True)


def save_data(
    path: Path,
    data: Any,
    overwrite: bool = False,
    protocol: int = pickle.HIGHEST_PROTOCOL,
) -> None:

    validate_data(data)

    if not 0 <= protocol <= pickle.HIGHEST_PROTOCOL:
        raise ValueError("Unsupported Pickle protocol")

    content = pickle.dumps(
        data,
        protocol=protocol,
    )

    atomic_write(
        path,
        content,
        overwrite,
    )


def load_data(path: Path) -> Any:

    if not path.is_file():
        raise FileNotFoundError(
            "Account file does not exist"
        )

    with path.open("rb") as file:
        content = file.read(MAX_FILE_SIZE + 1)

    if len(content) > MAX_FILE_SIZE:
        raise ValueError("Maximum file size exceeded")

    stream = io.BytesIO(content)

    result = RestrictedUnpickler(stream).load()

    if stream.read(1):
        raise ValueError("Unexpected trailing data")

    validate_data(result)

    return result


def deep_merge(first: Any, second: Any) -> Any:

    if isinstance(first, dict) and isinstance(second, dict):

        result = deepcopy(first)

        for key, value in second.items():

            if key in result:
                result[key] = deep_merge(
                    result[key],
                    value,
                )
            else:
                result[key] = deepcopy(value)

        return result

    if isinstance(first, list) and isinstance(second, list):
        return deepcopy(first) + deepcopy(second)

    return deepcopy(second)


def extract_data(data: Any, path: str) -> Any:

    if not path:
        return data

    parts = re.findall(
        r"[^.\[\]]+",
        path,
    )

    current = data

    for part in parts:

        if isinstance(current, list):
            current = current[int(part)]

        elif isinstance(current, dict):
            current = current[part]

        else:
            raise ValueError("Invalid data path")

    return current


def file_info(path: Path) -> dict:

    exists = path.is_file()

    result = {
        "name": path.name,
        "path": path.relative_to(PROJECT_ROOT).as_posix(),
        "extension": path.suffix,
        "exists": exists,
        "size_bytes": 0,
        "modified_at": None,
    }

    if exists:

        stat = path.stat()

        result.update({
            "size_bytes": stat.st_size,
            "modified_at": datetime.fromtimestamp(
                stat.st_mtime,
                tz=timezone.utc,
            ).isoformat(),
        })

    return result


def input_data(
    cfg: dict,
    outputs: dict,
) -> Any:

    path = str(
        cfg.get("input_path") or ""
    ).strip()

    if path:
        return resolve_input_path(
            outputs,
            path,
        )

    raw = cfg.get("value_json", "")

    if isinstance(raw, str) and raw.strip():
        return json.loads(raw)

    if not isinstance(raw, str):
        return raw

    if len(outputs) == 1:
        return next(iter(outputs.values()))

    raise ValueError(
        "Select an input path or provide JSON data"
    )


def resolve_setting(
    value: Any,
    outputs: dict,
) -> Any:

    if isinstance(value, str):

        match = re.fullmatch(
            r"\{\{\s*(.*?)\s*\}\}",
            value.strip(),
        )

        if match:
            return resolve_input_path(
                outputs,
                match.group(1),
            )

    return value


OPERATION_INFO = {
    "save": ("Save", "save"),
    "load": ("Load", "folder-open"),
    "update": ("Update", "file-pen"),
    "append": ("Append", "list-plus"),
    "merge": ("Merge", "merge"),
    "extract": ("Extract", "list-filter"),
    "exists": ("Exists", "file-check"),
    "delete": ("Delete", "trash-2"),
    "clear": ("Clear", "eraser"),
    "copy": ("Copy", "copy"),
    "move": ("Move", "file-output"),
    "rename": ("Rename", "pencil"),
    "info": ("Info", "info"),
    "validate": ("Validate", "shield-check"),
    "list_files": ("List Files", "files"),
    "to_json": ("To JSON", "file-json"),
    "from_json": ("From JSON", "file-code"),
}


INPUT_OPERATIONS = {
    "save",
    "update",
    "append",
}

DESTINATION_OPERATIONS = {
    "copy",
    "move",
    "rename",
    "merge",
}

WRITE_OPERATIONS = {
    "save",
    "update",
    "append",
    "merge",
    "clear",
    "from_json",
}


def build_settings(operation: str) -> dict:

    settings = {}

    if operation != "list_files":

        settings.update({
            "platform": "",
            "account_name": "",
        })

    else:

        settings["platform_filter"] = ""

    if operation in INPUT_OPERATIONS:

        settings.update({
            "input_path": "",
            "value_json": "",
        })

    if operation in DESTINATION_OPERATIONS:

        settings.update({
            "target_platform": "",
            "target_account_name": "",
        })

    if operation in WRITE_OPERATIONS:

        settings["protocol"] = (
            pickle.HIGHEST_PROTOCOL
        )

    if operation in {
        "save",
        "copy",
        "move",
        "rename",
        "to_json",
        "from_json",
    }:

        settings["overwrite"] = False

    if operation == "extract":
        settings["data_path"] = ""

    if operation in {"delete", "clear"}:
        settings["confirm"] = False

    return settings


def build_fields(operation: str) -> dict:

    settings = build_settings(operation)

    definitions = {

        "platform": {
            "type": "string",
            "title": "Platform",
            "description": "Any website or platform",
            "placeholder": "tiktok",
        },

        "account_name": {
            "type": "string",
            "title": "Account Name",
            "placeholder": "karim",
            "description": "Generates platform_account.pkl",
        },

        "platform_filter": {
            "type": "string",
            "title": "Platform Filter",
            "description": "Leave empty to list all accounts",
        },

        "input_path": {
            "type": "string",
            "title": "Input Path",
            "description": "Path to previous node output",
        },

        "value_json": {
            "type": "string",
            "title": "JSON Data",
            "widget": "textarea",
        },

        "target_platform": {
            "type": "string",
            "title": "Target Platform",
        },

        "target_account_name": {
            "type": "string",
            "title": "Target Account",
        },

        "overwrite": {
            "type": "boolean",
            "title": "Overwrite Existing File",
        },

        "protocol": {
            "type": "integer",
            "title": "Pickle Protocol",
            "minimum": 0,
            "maximum": pickle.HIGHEST_PROTOCOL,
        },

        "data_path": {
            "type": "string",
            "title": "Data Path",
            "placeholder": "items[0].name",
        },

        "confirm": {
            "type": "boolean",
            "title": "Confirm Destructive Operation",
        },
    }

    return {
        key: {
            **definitions[key],
            "default": value,
        }
        for key, value in settings.items()
    }


class PickleNode(Node):

    family = "pickle"
    group = "Pickle"
    icon = "brand:pickle"

    operations = {
        f"pickle.{operation}": {

            "label": f"Pickle - {label}",

            "icon": "brand:pickle",

            "settings": build_settings(operation),

            "input_types": ["json"],

            "output_types": ["json"],

        }

        for operation, (label, icon)
        in OPERATION_INFO.items()
    }

    parameter_fields = {
        f"pickle.{operation}": build_fields(operation)
        for operation in OPERATION_INFO
    }

    def execute_operation(
        self,
        operation,
        node,
        outputs,
        source,
        workdir,
    ):

        cfg = {
            key: resolve_setting(value, outputs)
            for key, value in (
                node.get("settings") or {}
            ).items()
        }

        action = operation.split(".")[-1]

        with FILE_LOCK:

            return self.run_operation(
                action,
                cfg,
                outputs,
            )

    def run_operation(
        self,
        action: str,
        cfg: dict,
        outputs: dict,
    ) -> dict:

        if action == "list_files":
            return self.list_files(cfg)

        path = account_path(
            cfg.get("platform"),
            cfg.get("account_name"),
        )

        protocol = int(
            cfg.get(
                "protocol",
                pickle.HIGHEST_PROTOCOL,
            )
        )

        overwrite = cfg.get("overwrite") is True

        result = {
            "success": True,
            "operation": f"pickle.{action}",
            "platform": normalize_name(
                cfg.get("platform")
            ),
            "account_name": normalize_name(
                cfg.get("account_name")
            ),
        }

        # SAVE

        if action == "save":

            data = input_data(cfg, outputs)

            save_data(
                path,
                data,
                overwrite,
                protocol,
            )

        # LOAD

        elif action == "load":

            data = load_data(path)

            result["data"] = data

        # UPDATE

        elif action == "update":

            current = load_data(path)

            new_data = input_data(cfg, outputs)

            data = deep_merge(
                current,
                new_data,
            )

            save_data(
                path,
                data,
                True,
                protocol,
            )

        # APPEND

        elif action == "append":

            data = load_data(path)

            if not isinstance(data, list):
                raise TypeError(
                    "Append requires a list"
                )

            incoming = input_data(cfg, outputs)

            if isinstance(incoming, list):
                data.extend(incoming)
            else:
                data.append(incoming)

            save_data(
                path,
                data,
                True,
                protocol,
            )

        # MERGE

        elif action == "merge":

            target = self.target_path(cfg)

            if target == path:
                raise ValueError(
                    "Source and target must be different"
                )

            data = deep_merge(
                load_data(path),
                load_data(target),
            )

            save_data(
                path,
                data,
                True,
                protocol,
            )

            result["merged_from"] = file_info(
                target
            )

        # EXTRACT

        elif action == "extract":

            result["data"] = extract_data(
                load_data(path),
                str(cfg.get("data_path") or ""),
            )

        # EXISTS

        elif action == "exists":

            result["exists"] = path.is_file()

        # DELETE

        elif action == "delete":

            if cfg.get("confirm") is not True:
                raise ValueError(
                    "Delete confirmation is required"
                )

            path.unlink(missing_ok=True)

        # CLEAR

        elif action == "clear":

            if cfg.get("confirm") is not True:
                raise ValueError(
                    "Clear confirmation is required"
                )

            current = load_data(path)

            if isinstance(current, list):
                data = []
            elif isinstance(current, dict):
                data = {}
            else:
                data = None

            save_data(
                path,
                data,
                True,
                protocol,
            )

        # COPY / MOVE / RENAME

        elif action in {
            "copy",
            "move",
            "rename",
        }:

            if not path.is_file():
                raise FileNotFoundError(
                    "Source account does not exist"
                )

            target = self.target_path(cfg)

            if target == path:
                raise ValueError(
                    "Source and target must be different"
                )

            if target.exists() and not overwrite:
                raise FileExistsError(
                    "Target account already exists"
                )

            if action == "copy":

                if path.stat().st_size > MAX_FILE_SIZE:
                    raise ValueError(
                        "Maximum file size exceeded"
                    )

                atomic_write(
                    target,
                    path.read_bytes(),
                    overwrite,
                )

            else:

                os.replace(
                    path,
                    target,
                )

            result["target"] = file_info(
                target
            )

        # INFO

        elif action == "info":

            pass

        # VALIDATE

        elif action == "validate":

            try:

                data = load_data(path)

                result["valid"] = True

                result["data_type"] = (
                    type(data).__name__
                )

            except (
                OSError,
                ValueError,
                TypeError,
                EOFError,
                pickle.UnpicklingError,
                RecursionError,
            ):

                result["valid"] = False

                result["success"] = False

                result["error"] = (
                    "Invalid or unsupported Pickle file"
                )

        # TO JSON

        elif action == "to_json":

            data = load_data(path)

            target = path.with_suffix(".json")

            if target.is_symlink():
                raise ValueError(
                    "Symbolic links are not allowed"
                )

            content = json.dumps(
                data,
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            ).encode("utf-8")

            atomic_write(
                target,
                content,
                overwrite,
            )

            result["target"] = file_info(
                target
            )

        # FROM JSON

        elif action == "from_json":

            json_path = path.with_suffix(".json")

            if json_path.is_symlink():
                raise ValueError(
                    "Symbolic links are not allowed"
                )

            if not json_path.is_file():
                raise FileNotFoundError(
                    "JSON account file not found"
                )

            if json_path.stat().st_size > MAX_FILE_SIZE:
                raise ValueError(
                    "Maximum file size exceeded"
                )

            data = json.loads(
                json_path.read_text(
                    encoding="utf-8"
                )
            )

            save_data(
                path,
                data,
                overwrite,
                protocol,
            )

        else:

            raise ValueError(
                f"Unknown Pickle operation: {action}"
            )

        result["file"] = file_info(path)

        if "data" in result:
            result["data_type"] = type(
                result["data"]
            ).__name__

        return result

    @staticmethod
    def target_path(cfg: dict) -> Path:

        return account_path(

            cfg.get("target_platform")
            or cfg.get("platform"),

            cfg.get("target_account_name"),
        )

    @staticmethod
    def list_files(cfg: dict) -> dict:

        roots = storage_roots()

        platform_filter = str(
            cfg.get("platform_filter") or ""
        ).strip()

        if platform_filter:
            platform_filter = normalize_name(
                platform_filter
            )

        files = []

        seen = set()
        for path in (path for root in roots for path in sorted(root.glob("*.pkl"))):

            if path.name in seen:
                continue

            if path.is_symlink():
                continue

            if not path.is_file():
                continue

            if platform_filter and not path.name.startswith(
                f"{platform_filter}_"
            ):
                continue

            seen.add(path.name)
            files.append(file_info(path))

        return {
            "success": True,
            "operation": "pickle.list_files",
            "directory": "storage/pickle",
            "count": len(files),
            "files": files,
        }
