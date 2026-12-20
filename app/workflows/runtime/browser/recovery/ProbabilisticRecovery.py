from __future__ import annotations

import json
import math
import time

from collections import Counter
from statistics import fmean, pvariance
from typing import Any


READ_ONLY_COMMANDS = frozenset({
    "wait",
    "extract_text",
})

INTERACTIVE_COMMANDS = frozenset({
    "click",
    "double_click",
    "fill",
    "type",
    "press",
    "hover",
    "select",
    "check",
    "uncheck",
})

FILE_COMMANDS = frozenset({
    "select_file",
    "upload_media",
})


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _target_key(target: Any) -> str:

    if isinstance(target, str):
        return json.dumps(
            {
                "strategy": "css",
                "value": target.strip(),
            },
            sort_keys=True,
        )

    if isinstance(target, dict):

        data = dict(target)

        data.setdefault("strategy", "css")

        if data["strategy"] == "css":
            data = {
                "strategy": "css",
                "value": str(
                    data.get("value", "")
                ).strip(),
            }

        return json.dumps(
            data,
            sort_keys=True,
            default=str,
        )

    return ""


def _unresolved(target: Any) -> bool:

    text = json.dumps(
        target,
        default=str,
    )

    return "{{" in text or "}}" in text


def _softmax(values: list[float]) -> list[float]:

    if not values:
        return []

    maximum = max(values)

    exponents = [
        math.exp(value - maximum)
        for value in values
    ]

    total = sum(exponents)

    return [
        value / total
        for value in exponents
    ]


def _entropy(probabilities: list[float]) -> float:

    if len(probabilities) <= 1:
        return 0.0

    entropy = -sum(
        probability * math.log(probability)
        for probability in probabilities
        if probability > 0
    )

    return _clamp(
        entropy / math.log(len(probabilities))
    )


def _probe(page, target: Any) -> dict[str, Any]:

    from app.workflows.nodes.browser.Browser import _selector

    observation = {
        "known": False,
        "count": 0,
        "attached": False,
        "visible": False,
        "enabled": False,
        "editable": False,
        "file_input": False,
        "unique": False,
        "actionability_known": False,
        "receives_pointer_events": None,
        "blocked": False,
        "hit_ratio": None,
    }

    if target is None or _unresolved(target):
        return observation

    try:

        locator = _selector(page, target)

        count = locator.count()

        observation["known"] = True
        observation["count"] = count
        observation["attached"] = count > 0
        observation["unique"] = count == 1

        if count == 0:
            return observation

        # Multiple matches are considered ambiguous.

        if count != 1:
            return observation

        element = locator.first

        observation["visible"] = element.is_visible(
            timeout=200
        )

        observation["enabled"] = element.is_enabled(
            timeout=200
        )

        observation["editable"] = element.is_editable(
            timeout=200
        )

        observation["file_input"] = (
            element.get_attribute(
                "type",
                timeout=200,
            ) == "file"
        )

        if observation["visible"]:

            interaction = _actionability(element)

            observation["actionability_known"] = (
                interaction["known"]
            )

            observation["receives_pointer_events"] = (
                interaction["receives_pointer_events"]
            )

            observation["blocked"] = (
                interaction["blocked"]
            )

            observation["hit_ratio"] = (
                interaction.get("hit_ratio")
            )

    except Exception:

        observation["known"] = False

    return observation


def _readiness(
    action: dict,
    observation: dict,
) -> float:

    if not observation.get("known"):
        return 0.0

    command = action.get("command")

    attached = bool(
        observation.get("attached")
    )

    visible = bool(
        observation.get("visible")
    )

    enabled = bool(
        observation.get("enabled")
    )

    unique = bool(
        observation.get("unique")
    )

    editable = bool(
        observation.get("editable")
    )

    if command == "wait":

        state = action.get(
            "state",
            "visible",
        )

        conditions = {
            "visible": visible and unique,
            "hidden": not attached or (
                unique and not visible
            ),
            "attached": attached and unique,
            "detached": not attached,
        }

        return float(
            conditions.get(state, False)
        )

    if command in FILE_COMMANDS:

        return float(
            attached
            and unique
            and enabled
            and observation.get("file_input")
        )

    if command in {"fill", "type"}:

        return float(
            unique
            and visible
            and enabled
            and editable
        )

    if command == "hover":

        return float(
            unique and visible
        )

    if command in INTERACTIVE_COMMANDS:

        if command in {
            "click",
            "double_click",
            "check",
            "uncheck",
        }:

            if observation.get("blocked"):
                return 0.0

        return float(
            unique
            and visible
            and enabled
        )

    if command == "extract_text":

        return float(
            unique and attached
        )

    return 0.0




def classify_exception(
    exc: BaseException,
) -> str:

    name = type(exc).__name__.lower()

    message = str(exc).lower()

    if isinstance(exc, ValueError):
        return "validation_error"

    if (
        "targetclosed" in name
        or "target page, context or browser has been closed" in message
        or "browser has been closed" in message
    ):
        return "session_lost"

    if (
        "intercepts pointer events" in message
        or "intercepted" in message
    ):
        return "interaction_blocked"

    if (
        "not attached" in message
        or "detached" in message
    ):
        return "element_detached"

    if (
        "strict mode violation" in message
    ):
        return "ambiguous_target"

    if (
        "invalid selector" in message
        or "unexpected token" in message
        or "unknown engine" in message
    ):
        return "invalid_selector"

    if "timeout" in name:
        return "timeout"

    if (
        "execution context was destroyed" in message
        or "navigation" in message
        or "net::err_" in message
    ):
        return "navigation_error"

    return "unknown_error"


def page_is_alive(page) -> bool:

    try:
        if page is None or page.is_closed():
            return False

        browser = page.context.browser

        return (
            browser is None
            or browser.is_connected()
        )

    except Exception:
        return False


def find_replacement_page(
    context,
    expected_url: str,
):

    try:

        pages = [
            page
            for page in context.pages
            if page_is_alive(page)
        ]

    except Exception:

        return None

    # Only consider pages matching the previous URL.
    # Never automatically navigate to another website.

    matching = [
        page
        for page in pages
        if page.url == expected_url
    ]

    if len(matching) == 1:

        return matching[0]

    return None


def _actionability(locator) -> dict:

    result = {
        "known": False,
        "receives_pointer_events": None,
        "in_viewport": False,
        "blocked": False,
    }

    try:

        evidence = locator.evaluate(
            """element => {
                const rect = element.getBoundingClientRect();

                const left = Math.max(0, rect.left);
                const right = Math.min(
                    window.innerWidth,
                    rect.right
                );

                const top = Math.max(0, rect.top);
                const bottom = Math.min(
                    window.innerHeight,
                    rect.bottom
                );

                if (right <= left || bottom <= top) {
                    return {
                        known: false,
                        receives_pointer_events: null,
                        in_viewport: false,
                        blocked: false
                    };
                }

                const width = right - left;
                const height = bottom - top;

                const points = [
                    [left + width / 2, top + height / 2],
                    [left + width / 4, top + height / 4],
                    [left + width * 0.75, top + height / 4],
                    [left + width / 4, top + height * 0.75],
                    [left + width * 0.75, top + height * 0.75]
                ];

                function deepHit(x, y) {
                    let hit = document.elementFromPoint(x, y);

                    while (hit && hit.shadowRoot) {
                        const nested =
                            hit.shadowRoot.elementFromPoint(x, y);

                        if (!nested || nested === hit) {
                            break;
                        }

                        hit = nested;
                    }

                    return hit;
                }

                function belongsTo(hit, target) {
                    let current = hit;

                    while (current) {
                        if (current === target) {
                            return true;
                        }

                        current =
                            current.parentElement ||
                            current.getRootNode()?.host ||
                            null;
                    }

                    return false;
                }

                const matches = points.filter(
                    ([x, y]) => belongsTo(
                        deepHit(x, y),
                        element
                    )
                ).length;

                return {
                    known: true,
                    receives_pointer_events:
                        matches > 0,
                    in_viewport: true,
                    blocked: matches === 0,
                    hit_ratio:
                        matches / points.length
                };
            }""",
            timeout=350,
        )

        if isinstance(evidence, dict):
            result.update(evidence)

    except Exception:
        pass

    return result


class ProbabilisticRecovery:

    def __init__(
        self,
        *,
        max_scan_seconds: float = 5.0,
        max_commands: int = 60,
    ):

        self.max_scan_seconds = max_scan_seconds

        self.max_commands = max_commands

    def analyze(
        self,
        *,
        page,
        actions: list[dict],
        failed_index: int,
        history: dict,
        node_id: str,
    ) -> dict[str, Any]:

        started = time.monotonic()

        if not page_is_alive(page):

            return {
                "decision": "stop",
                "reason": "Browser session is no longer alive",
                "error_type": "session_lost",
                "browser_alive": False,
                "resume_index": None,
                "candidates": [],
            }

        size = len(actions)

        if (
            not actions
            or failed_index < 0
            or failed_index >= size
        ):
            return {
                "decision": "stop",
                "reason": "Invalid recovery context",
                "candidates": [],
            }

        # Calculate target rarity from the real sequence.

        keys = [
            _target_key(action.get("target"))
            for action in actions
        ]

        frequencies = Counter(
            key for key in keys if key
        )

        observations: dict[str, dict] = {}

        candidates: dict[int, dict] = {}

        visited: set[int] = set()

        distances = []

        # Scan nearby commands first, then expand outward.

        order = sorted(
            range(size),
            key=lambda index: (
                abs(index - failed_index),
                index,
            ),
        )

        for index in order:

            if len(visited) >= self.max_commands:
                break

            if (
                time.monotonic() - started
                >= self.max_scan_seconds
            ):
                break

            visited.add(index)

            action = actions[index]

            target = action.get("target")

            key = keys[index]

            if not key:
                continue

            if key not in observations:

                observations[key] = _probe(
                    page,
                    target,
                )

            observation = observations[key]

            readiness = _readiness(
                action,
                observation,
            )

            distance = abs(
                index - failed_index
            )

            distances.append(distance)

            rarity = math.log(
                (size + 1)
                / (frequencies[key] + 1)
            )

            rarity /= max(
                math.log(size + 1),
                1e-9,
            )

            previous_result = history.get(
                f"{node_id}:{index}",
                {},
            )

            status = previous_result.get(
                "status",
                "pending",
            )

            candidates[index] = {
                "index": index,
                "command": action.get(
                    "command",
                    "",
                ),
                "ready": readiness,
                "rarity": _clamp(rarity),
                "known": observation["known"],
                "unique": observation["unique"],
                "distance": distance,
                "previous_status": status,
                "observation": observation,
            }

        if not candidates:

            return {
                "decision": "stop",
                "reason": "No observable command targets",
                "candidates": [],
            }

        # Adaptive distance scale, based on the actual scan.

        distance_scale = max(
            1.0,
            fmean(distances),
        )

        feature_rows: dict[int, dict] = {}

        for index, candidate in candidates.items():

            # Neighbourhood is based on target rarity,
            # not a fixed page structure.

            radius = max(
                1,
                math.ceil(
                    math.log2(size + 1)
                ),
            )

            neighbours = [
                other
                for other_index, other
                in candidates.items()
                if other_index != index
                and abs(other_index - index) <= radius
                and other["known"]
            ]

            neighbour_scores = []
            neighbour_weights = []

            for other in neighbours:

                separation = abs(
                    other["index"] - index
                )

                weight = (
                    (1 + other["rarity"])
                    / separation
                )

                neighbour_scores.append(
                    weight * other["ready"]
                )

                neighbour_weights.append(weight)

            context_score = (
                sum(neighbour_scores)
                / sum(neighbour_weights)
                if neighbour_weights
                else 0.5
            )

            history_score = {

                "completed": 0.0,

                "skipped": 0.25,

                "failed": 0.5,

                "pending": 1.0,

                "running": 0.25,

            }.get(
                candidate["previous_status"],
                0.5,
            )

            feature_rows[index] = {

                "readiness": candidate["ready"],

                "actionability": (
                    float(
                        candidate["observation"]["hit_ratio"]
                    )
                    if (
                        candidate["command"] in {
                            "click",
                            "double_click",
                            "check",
                            "uncheck",
                            "hover",
                        }
                        and candidate["observation"].get(
                            "hit_ratio"
                        ) is not None
                    )
                    else candidate["ready"]
                ),

                "uniqueness": float(
                    candidate["unique"]
                ),

                "rarity": candidate["rarity"],

                "context": context_score,

                "history": history_score,

                "proximity": math.exp(
                    -candidate["distance"]
                    / distance_scale
                ),
            }

        # Dynamic feature weighting.
        # Features with greater discriminatory variance
        # receive greater weight.

        names = list(
            next(iter(feature_rows.values()))
        )

        coverage = (
            sum(
                int(item["known"])
                for item in candidates.values()
            )
            / len(candidates)
        )

        information = {}

        for name in names:

            values = [
                row[name]
                for row in feature_rows.values()
            ]

            variance = (
                pvariance(values)
                if len(values) > 1
                else 0.0
            )

            information[name] = math.sqrt(
                variance
            )

            if name in {
                "readiness",
                "uniqueness",
                "context",
                "actionability",
            }:

                information[name] *= coverage

        total_information = sum(
            information.values()
        )

        if total_information > 0:

            weights = {
                name: value / total_information
                for name, value
                in information.items()
            }

        else:

            weights = {
                name: 1 / len(names)
                for name in names
            }

        ranked = []

        for index, candidate in candidates.items():

            features = feature_rows[index]

            score = sum(
                weights[name] * features[name]
                for name in names
            )

            # An unavailable target cannot be executable,
            # regardless of the statistical ranking.

            score *= candidate["ready"]

            ranked.append({
                **candidate,
                "score": round(score, 6),
                "features": features,
            })

        ranked.sort(
            key=lambda item: (
                item["score"],
                -item["distance"],
            ),
            reverse=True,
        )

        # Normalized relative likelihood, not a calibrated
        # real-world probability of successful execution.

        executable = [
            item for item in ranked
            if item["ready"] > 0
        ]

        relative = _softmax([
            item["score"]
            for item in executable
        ])

        for item, probability in zip(
            executable,
            relative,
        ):

            item["relative_probability"] = round(
                probability,
                6,
            )

        ambiguity = _entropy(relative)

        candidate_margin = (
            executable[0]["score"] -
            executable[1]["score"]
            if len(executable) >= 2
            else (
                executable[0]["score"]
                if executable
                else 0.0
            )
        )

        score_values = [
            candidate["score"]
            for candidate in executable
        ]

        score_mean = (
            fmean(score_values)
            if score_values
            else 0.0
        )

        score_deviation = (
            math.sqrt(pvariance(score_values))
            if len(score_values) >= 2
            else 0.0
        )

        separation = (
            candidate_margin / score_deviation
            if score_deviation > 0
            else 0.0
        )

        blocked_commands = [
            item["index"]
            for item in ranked
            if item["observation"].get("blocked")
        ]

        best = (
            executable[0]
            if executable
            else None
        )

        failed = candidates.get(
            failed_index
        )

        # Only read-only waits may be recovered automatically.
        # Never repeat an upload, click, submit or navigation
        # merely because another command target looks ready.

        decision = "stop"

        reason = (
            "No safe automatic recovery"
        )

        resume_index = None

        if (
            actions[failed_index].get("command") == "wait"
            and failed is not None
            and failed["ready"] == 1.0
        ):

            decision = "verify_wait"

            reason = (
                "The failed wait condition is now satisfied"
            )

            resume_index = failed_index

        elif best is not None:

            decision = "recommend"

            resume_index = best["index"]

            reason = (
                "Matching command detected; "
                "side effects require verification"
            )

        return {

            "decision": decision,

            "reason": reason,

            "browser_alive": True,

            "candidate_margin": round(
                candidate_margin,
                6,
            ),

            "score_mean": round(
                score_mean,
                6,
            ),

            "score_deviation": round(
                score_deviation,
                6,
            ),

            "statistical_separation": round(
                separation,
                6,
            ),

            "blocked_commands": blocked_commands,

            "failed_index": failed_index,

            "resume_index": resume_index,

            "ambiguity": round(
                ambiguity,
                6,
            ),

            "scanned_commands": len(visited),

            "known_coverage": round(
                coverage,
                6,
            ),

            "dynamic_weights": {
                key: round(value, 6)
                for key, value
                in weights.items()
            },

            "candidates": ranked[:10],

            "elapsed_seconds": round(
                time.monotonic() - started,
                3,
            ),

        }