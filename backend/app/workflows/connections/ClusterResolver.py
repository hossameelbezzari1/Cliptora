"""Resolve weakly connected workflow clusters without mutating the graph."""
from __future__ import annotations


def resolve_clusters(nodes: list[dict]) -> list[list[str]]:
    adjacency = {str(node["id"]): set(node.get("depends_on") or []) for node in nodes}
    for target, sources in tuple(adjacency.items()):
        for source in sources:
            adjacency.setdefault(source, set()).add(target)
    clusters: list[list[str]] = []
    unseen = set(adjacency)
    while unseen:
        start = min(unseen)
        pending = [start]
        cluster: set[str] = set()
        while pending:
            current = pending.pop()
            if current in cluster:
                continue
            cluster.add(current)
            pending.extend(adjacency.get(current, ()))
        unseen.difference_update(cluster)
        clusters.append(sorted(cluster))
    return clusters
