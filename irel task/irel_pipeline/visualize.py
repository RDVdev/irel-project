"""Visualization helpers for DAG output."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pyvis.network import Network

from .io_utils import ensure_dir


def render_dag_html(payload: dict[str, Any], output_path: Path) -> None:
    ensure_dir(output_path.parent)

    net = Network(height="760px", width="100%", directed=True, bgcolor="#ffffff", font_color="#111111")
    net.set_options(
        """
        {
          "nodes": {
            "shape": "box",
            "font": {"size": 17, "face": "Georgia"},
            "borderWidth": 2,
            "color": {
              "border": "#1d3557",
              "background": "#f1faee",
              "highlight": {"border": "#e63946", "background": "#ffe5d9"}
            }
          },
          "edges": {
            "arrows": {"to": {"enabled": true}},
            "color": {"color": "#457b9d"},
            "smooth": false,
            "font": {"size": 12, "align": "middle"}
          },
          "physics": {
            "enabled": true,
            "solver": "barnesHut",
            "barnesHut": {"gravitationalConstant": -25000, "springLength": 180}
          }
        }
        """
    )

    concept_index = {concept["id"]: concept for concept in payload["concepts"]}

    for concept_id, concept in concept_index.items():
        aliases = ", ".join(concept.get("aliases", [])[:3])
        title_parts = [concept.get("summary", "")]
        if aliases:
            title_parts.append(f"Aliases: {aliases}")
        title = "\n".join(part for part in title_parts if part)
        net.add_node(concept_id, label=concept.get("canonical_name", concept_id), title=title)

    for dep in payload.get("dependencies", []):
        source = dep.get("source")
        target = dep.get("target")
        confidence = dep.get("confidence", 0.0)
        rationale = dep.get("rationale", "")
        label = f"{float(confidence):.2f}"
        net.add_edge(source, target, label=label, title=rationale)

    net.write_html(str(output_path), open_browser=False)
