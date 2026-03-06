"""Graph normalization helpers to enforce acyclic prerequisite relationships."""

from __future__ import annotations

from typing import Any

import networkx as nx


def _safe_confidence(dep: dict[str, Any]) -> float:
    value = dep.get("confidence", 0.0)
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = 0.0
    return max(0.0, min(1.0, value))


def enforce_acyclic_dependencies(
    concepts: list[dict[str, Any]], dependencies: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[str]]:
    concept_ids = [c["id"] for c in concepts]
    concept_set = set(concept_ids)
    graph = nx.DiGraph()
    graph.add_nodes_from(concept_ids)

    selected: list[dict[str, Any]] = []
    sorted_deps = sorted(dependencies, key=_safe_confidence, reverse=True)

    for dep in sorted_deps:
        source = dep.get("source")
        target = dep.get("target")
        if source not in concept_set or target not in concept_set:
            continue
        if source == target:
            continue

        graph.add_edge(source, target)
        if nx.is_directed_acyclic_graph(graph):
            selected.append(dep)
        else:
            graph.remove_edge(source, target)

    if graph.number_of_edges() == 0:
        topological_order = concept_ids
    else:
        topological_order = list(nx.topological_sort(graph))

    return selected, topological_order


def enforce_dag_output_shape(payload: dict[str, Any]) -> dict[str, Any]:
    concepts = payload.get("concepts", [])
    deps = payload.get("dependencies", [])
    selected_deps, topo_order = enforce_acyclic_dependencies(concepts, deps)
    payload["dependencies"] = selected_deps
    payload["pedagogical_flow"] = topo_order
    return payload
