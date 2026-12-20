"""Resolve presentation sub-nodes from persisted target handles."""
from __future__ import annotations

from .Connection import Connection


def resolve_subnodes(node: dict) -> dict[str, list[Connection]]:
    result: dict[str, list[Connection]] = {}
    for source_id in node.get("depends_on") or []:
        connection = Connection.from_nodes(source_id, node)
        result.setdefault(connection.target_handle, []).append(connection)
    return result
