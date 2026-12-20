from __future__ import annotations

import binascii
import json
import struct
import zlib
from pathlib import Path
from typing import Any


WIDTH = 1280
HEIGHT = 720

COLORS = {
    "background": (15, 18, 28),
    "grid": (27, 32, 46),
    "edge": (82, 92, 116),
    "pending": (82, 92, 116),
    "queued": (234, 179, 8),
    "running": (59, 130, 246),
    "waiting_input": (139, 92, 246),
    "completed": (35, 179, 112),
    "failed": (239, 68, 68),
    "skipped": (148, 163, 184),
    "cancelled": (100, 116, 139),
    "border": (226, 232, 240),
}


def _chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", binascii.crc32(kind + data) & 0xFFFFFFFF)
    )


def _write_png(path: Path, pixels: bytearray) -> None:
    rows = bytearray()
    stride = WIDTH * 3
    for y in range(HEIGHT):
        rows.append(0)
        rows.extend(pixels[y * stride:(y + 1) * stride])
    header = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)
    value = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header)
    value += _chunk(b"IDAT", zlib.compress(bytes(rows), 7))
    value += _chunk(b"IEND", b"")
    path.write_bytes(value)


def _set(pixels: bytearray, x: int, y: int, color: tuple[int, int, int]) -> None:
    if 0 <= x < WIDTH and 0 <= y < HEIGHT:
        offset = (y * WIDTH + x) * 3
        pixels[offset:offset + 3] = bytes(color)


def _rect(pixels: bytearray, left: int, top: int, width: int, height: int,
          color: tuple[int, int, int]) -> None:
    left, top = max(0, left), max(0, top)
    right, bottom = min(WIDTH, left + width), min(HEIGHT, top + height)
    row = bytes(color) * max(0, right - left)
    for y in range(top, bottom):
        offset = (y * WIDTH + left) * 3
        pixels[offset:offset + len(row)] = row


def _line(pixels: bytearray, x0: int, y0: int, x1: int, y1: int,
          color: tuple[int, int, int], thickness: int = 2) -> None:
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    error = dx + dy
    while True:
        for ox in range(-(thickness // 2), thickness // 2 + 1):
            for oy in range(-(thickness // 2), thickness // 2 + 1):
                _set(pixels, x0 + ox, y0 + oy, color)
        if x0 == x1 and y0 == y1:
            return
        twice = 2 * error
        if twice >= dy:
            error += dy
            x0 += sx
        if twice <= dx:
            error += dx
            y0 += sy


def _node_positions(nodes: list[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    raw = []
    for index, node in enumerate(nodes):
        position = node.get("position") if isinstance(node.get("position"), dict) else {}
        x = position.get("x") if isinstance(position.get("x"), (int, float)) else (index % 5) * 240
        y = position.get("y") if isinstance(position.get("y"), (int, float)) else (index // 5) * 150
        raw.append((str(node.get("id") or index), float(x), float(y)))
    if not raw:
        return {}
    min_x, max_x = min(row[1] for row in raw), max(row[1] for row in raw)
    min_y, max_y = min(row[2] for row in raw), max(row[2] for row in raw)
    scale_x = 1000 / max(1, max_x - min_x)
    scale_y = 540 / max(1, max_y - min_y)
    scale = min(scale_x, scale_y, 1.8)
    return {
        ident: (80 + int((x - min_x) * scale), 100 + int((y - min_y) * scale))
        for ident, x, y in raw
    }


def render_workflow_snapshot(run: Any, destination: Path) -> Path:
    """Render a path-safe PNG summary of the persisted run snapshot."""
    try:
        nodes = json.loads(run.workflow_json or "[]")
        results = json.loads(run.results_json or "{}")
    except (TypeError, ValueError, json.JSONDecodeError):
        nodes, results = [], {}
    nodes = [node for node in nodes if isinstance(node, dict)][:100]
    results = results if isinstance(results, dict) else {}
    positions = _node_positions(nodes)
    pixels = bytearray(COLORS["background"] * (WIDTH * HEIGHT))

    for x in range(0, WIDTH, 40):
        _line(pixels, x, 0, x, HEIGHT - 1, COLORS["grid"], 1)
    for y in range(0, HEIGHT, 40):
        _line(pixels, 0, y, WIDTH - 1, y, COLORS["grid"], 1)

    for node in nodes:
        target = positions.get(str(node.get("id")))
        if target is None:
            continue
        for dependency in node.get("depends_on") or []:
            source = positions.get(str(dependency))
            if source is not None:
                _line(pixels, source[0] + 150, source[1] + 32,
                      target[0], target[1] + 32, COLORS["edge"], 3)

    for node in nodes:
        ident = str(node.get("id") or "")
        position = positions.get(ident)
        if position is None:
            continue
        detail = results.get(ident) if isinstance(results.get(ident), dict) else {}
        state = str(detail.get("state") or (
            "running" if ident == getattr(run, "current_node", None) else "pending"
        ))
        color = COLORS.get(state, COLORS["pending"])
        x, y = position
        _rect(pixels, x - 3, y - 3, 156, 70, COLORS["border"])
        _rect(pixels, x, y, 150, 64, color)
        _rect(pixels, x + 10, y + 12, 18, 18, COLORS["background"])
        _rect(pixels, x + 10, y + 38, 110, 8, COLORS["background"])

    progress = max(0, min(100, int(getattr(run, "progress", 0) or 0)))
    _rect(pixels, 60, 36, 1160, 18, COLORS["pending"])
    _rect(pixels, 60, 36, int(1160 * progress / 100), 18,
          COLORS.get(str(getattr(run, "state", "running")), COLORS["running"]))

    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    _write_png(destination, pixels)
    return destination
