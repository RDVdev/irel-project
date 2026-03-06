#!/usr/bin/env python3
"""Validate structured pipeline output against schema and DAG constraints."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import jsonschema
import networkx as nx

# Allow running as a standalone script from any working directory.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from irel_pipeline.schemas import DAG_OUTPUT_SCHEMA


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Path to structured JSON output")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    with args.input.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    jsonschema.validate(instance=payload, schema=DAG_OUTPUT_SCHEMA)

    concept_ids = {c["id"] for c in payload.get("concepts", [])}
    graph = nx.DiGraph()
    graph.add_nodes_from(concept_ids)

    for edge in payload.get("dependencies", []):
        src = edge.get("source")
        dst = edge.get("target")
        if src not in concept_ids or dst not in concept_ids:
            raise ValueError(f"Dependency references unknown concepts: {src} -> {dst}")
        graph.add_edge(src, dst)

    if not nx.is_directed_acyclic_graph(graph):
        raise ValueError("Cycle detected in dependencies graph")

    print("Validation passed")
    print(f"video_id={payload.get('video_id')}")
    print(f"concepts={len(payload.get('concepts', []))}")
    print(f"dependencies={len(payload.get('dependencies', []))}")


if __name__ == "__main__":
    main()
