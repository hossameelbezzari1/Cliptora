from __future__ import annotations

from app.services.telegram.FileManager import (
    FileManager,
)

from .TelegramNodeBase import (
    TelegramNodeBase,
    COMMON,
    metadata,
    string_field,
)


FIELDS = {
    "telegram.get_file_info": {
        "file_id": string_field(
            "Telegram File ID"
        ),
    },

    "telegram.download_file": {
        "file_id": string_field(
            "Telegram File ID"
        ),

        "filename": string_field(
            "Output Filename (Optional)"
        ),
    },
}


SPECS = {
    "telegram.get_file_info": (
        "Telegram Get File Info",
        "file-search",
    ),

    "telegram.download_file": (
        "Telegram Download File",
        "download",
    ),
}


class TelegramFilesNode(TelegramNodeBase):

    family = "telegram_files"
    group = "Telegram"

    operations = {
        key: metadata(
            spec[0],
            spec[1],
            FIELDS[key],
        )
        for key, spec in SPECS.items()
    }

    parameter_fields = {
        key: {
            **fields,
            **COMMON,
        }
        for key, fields in FIELDS.items()
    }

    def execute_operation(
        self,
        operation,
        node,
        outputs,
        source,
        workdir,
    ):

        config = self.config(
            node,
            outputs,
        )

        manager = FileManager(
            self.client(config),
            workdir,
            source,
        )

        file_id = config.get("file_id")

        if operation == "telegram.get_file_info":

            info = manager.get_info(
                file_id
            )

            return {
                "ok": True,
                "file": info,
                "file_id": info.get(
                    "file_id"
                ),
                "file_unique_id": info.get(
                    "file_unique_id"
                ),
                "file_size": info.get(
                    "file_size"
                ),
                "file_path": info.get(
                    "file_path"
                ),
            }

        if operation == "telegram.download_file":

            return manager.download(
                file_id,
                config.get("filename") or "",
                cancelled=node.get(
                    "_cancelled_callback"
                ),
                progress=node.get(
                    "_progress_callback"
                ),
            )

        raise ValueError(
            f"Unknown file operation: {operation}"
        )