"""Validation for named agent and browser connection ports."""
from __future__ import annotations

from .ConnectionTypes import AGENT_PORTS, BROWSER_PORTS, BROWSER_PROVIDERS


def _browser_port_accepts(source_type: str, port: str) -> bool:
    if port == "browser-session":
        return source_type.startswith("pickle.") or "session" in source_type or "cookie" in source_type
    if port == "browser-tabs":
        return source_type in {"browser.live_preview", "browser.inspector"} or "tab" in source_type
    if port == "browser-recovery":
        return source_type in {"browser.error_handler", "browser.verification"}
    return (
        port == "browser-commands"
        and source_type.startswith("browser.")
        and source_type not in BROWSER_PROVIDERS
        and source_type not in {
            "browser.live_preview", "browser.inspector",
            "browser.error_handler", "browser.verification",
        }
    )


def validate_typed_connections(node: dict, by_id: dict[str, dict]) -> None:
    ident = str(node["id"])
    settings = node.get("settings") or {}
    typed = settings.get("__cliptora_ui_target_handles", {})
    if not isinstance(typed, dict):
        raise ValueError(f"Invalid typed connections for {ident}")

    for source_id, port in typed.items():
        if not isinstance(source_id, str) or source_id not in node.get("depends_on", []):
            raise ValueError(f"Typed connection must reference a dependency of {ident}")
        source_type = by_id[source_id]["type"]
        if node["type"] == "ai.agent" and port in AGENT_PORTS:
            if port == "chat_model" and source_type != "ai.chat_model":
                raise ValueError(f"Chat Model port of {ident} requires ai.chat_model")
            if port == "memory" and "memory" not in source_type:
                raise ValueError(f"Memory port of {ident} requires a memory node")
            if port == "tool" and (
                source_type in {"ai.chat_model", "ai.agent"} or "trigger" in source_type
            ):
                raise ValueError(f"Tool port of {ident} requires an executable tool")
            continue
        if node["type"] in BROWSER_PROVIDERS and port in BROWSER_PORTS:
            if not _browser_port_accepts(source_type, str(port)):
                label = str(port).removeprefix("browser-").replace("-", " ").title()
                raise ValueError(f"{label} port of {ident} does not accept {source_type}")
            continue
        raise ValueError(f"Unsupported typed connection on {ident}")

    if list(typed.values()).count("chat_model") > 1:
        raise ValueError(f"AI Agent {ident} accepts only one Chat Model")
