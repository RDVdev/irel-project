"""Concept extraction, normalization, and schema validation helpers."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

import jsonschema
from .schemas import DAG_OUTPUT_SCHEMA

_STOPWORDS = {
    "the",
    "and",
    "for",
    "that",
    "this",
    "with",
    "from",
    "into",
    "what",
    "when",
    "where",
    "which",
    "will",
    "would",
    "then",
    "than",
    "about",
    "also",
    "have",
    "has",
    "had",
    "can",
    "could",
    "should",
    "you",
    "your",
    "they",
    "them",
    "their",
    "our",
    "just",
    "very",
    "more",
    "less",
    "only",
    "okay",
    "acha",
    "accha",
    "haan",
    "nahi",
    "nahiin",
    "matlab",
    "toh",
    "aur",
    "ek",
    "hai",
    "hain",
    "tha",
    "thi",
}


def load_prompt_template(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _extract_json_text(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?", "", stripped).strip()
        stripped = re.sub(r"```$", "", stripped).strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        return stripped

    # Fallback for responses that contain text around the JSON object.
    match = re.search(r"\{.*\}", stripped, flags=re.DOTALL)
    if not match:
        raise ValueError("Could not locate JSON object in model output")
    return match.group(0)


def _normalize_concept_id(value: str, fallback_index: int) -> str:
    raw = value.strip().lower() if value else f"c{fallback_index}"
    cleaned = re.sub(r"[^a-z0-9_]+", "_", raw)
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned:
        cleaned = f"c{fallback_index}"
    if cleaned[0].isdigit():
        cleaned = f"c_{cleaned}"
    return cleaned


def _clamp_confidence(value: Any) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        numeric = 0.5
    return max(0.0, min(1.0, numeric))


def _coerce_concepts(raw_concepts: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_concepts, list):
        return []

    concepts: list[dict[str, Any]] = []
    used_ids: set[str] = set()

    for idx, item in enumerate(raw_concepts, start=1):
        if not isinstance(item, dict):
            continue

        canonical = str(item.get("canonical_name") or item.get("name") or "").strip()
        if not canonical:
            continue

        concept_id = _normalize_concept_id(str(item.get("id") or canonical), idx)
        while concept_id in used_ids:
            concept_id = f"{concept_id}_{idx}"
        used_ids.add(concept_id)

        aliases = item.get("aliases")
        if isinstance(aliases, list):
            aliases = [str(a).strip() for a in aliases if str(a).strip()]
        elif isinstance(aliases, str) and aliases.strip():
            aliases = [aliases.strip()]
        else:
            aliases = []

        summary = str(item.get("summary") or item.get("description") or "").strip()
        if not summary:
            summary = f"Found in transcript discussion around {canonical}."

        concepts.append(
            {
                "id": concept_id,
                "canonical_name": canonical,
                "aliases": aliases,
                "summary": summary,
            }
        )

    return concepts


def _coerce_dependencies(raw_deps: Any, concepts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(raw_deps, list):
        return []

    by_id = {c["id"]: c["id"] for c in concepts}
    by_name = {c["canonical_name"].strip().lower(): c["id"] for c in concepts}

    deps: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    for item in raw_deps:
        if not isinstance(item, dict):
            continue

        source_raw = str(item.get("source") or item.get("prerequisite") or "").strip()
        target_raw = str(item.get("target") or item.get("dependent") or item.get("next") or "").strip()
        if not source_raw or not target_raw:
            continue

        source = by_id.get(source_raw) or by_name.get(source_raw.lower())
        target = by_id.get(target_raw) or by_name.get(target_raw.lower())
        if not source or not target or source == target:
            continue

        key = (source, target)
        if key in seen:
            continue
        seen.add(key)

        deps.append(
            {
                "source": source,
                "target": target,
                "relation": "prerequisite",
                "confidence": _clamp_confidence(item.get("confidence", 0.65)),
                "rationale": str(item.get("rationale") or item.get("reason") or "Pedagogical dependency inferred from lecture order.").strip(),
            }
        )

    return deps


def sanitize_and_validate_payload(raw_payload: dict[str, Any], video_meta: dict[str, Any]) -> dict[str, Any]:
    concepts = _coerce_concepts(raw_payload.get("concepts"))
    if not concepts:
        raise ValueError("Extractor returned no concepts")

    deps = _coerce_dependencies(raw_payload.get("dependencies"), concepts)

    flow_raw = raw_payload.get("pedagogical_flow")
    concept_ids = [c["id"] for c in concepts]
    flow: list[str] = []
    if isinstance(flow_raw, list):
        name_to_id = {c["canonical_name"].lower(): c["id"] for c in concepts}
        id_set = set(concept_ids)
        for entry in flow_raw:
            token = str(entry).strip()
            mapped = token if token in id_set else name_to_id.get(token.lower())
            if mapped and mapped not in flow:
                flow.append(mapped)
    for concept_id in concept_ids:
        if concept_id not in flow:
            flow.append(concept_id)

    payload = {
        "video_id": str(raw_payload.get("video_id") or video_meta["video_id"]),
        "video_url": str(raw_payload.get("video_url") or video_meta["video_url"]),
        "languages": video_meta["languages"],
        "concepts": concepts,
        "dependencies": deps,
        "pedagogical_flow": flow,
    }

    jsonschema.validate(instance=payload, schema=DAG_OUTPUT_SCHEMA)
    return payload


class OpenAIJSONExtractor:
    def __init__(
        self,
        model: str,
        api_key: str,
        base_url: str | None = None,
        timeout_seconds: float = 180.0,
    ):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ImportError(
                "openai package is required for API extraction mode. "
                "Install dependencies from requirements.txt or run with --mock-llm."
            ) from exc

        self.model = model
        self.client = OpenAI(api_key=api_key, base_url=base_url, timeout=timeout_seconds)

    def extract(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )

        content = response.choices[0].message.content or "{}"
        json_text = _extract_json_text(content)
        return json.loads(json_text)


def mock_extract(video_meta: dict[str, Any], transcript_text: str, max_concepts: int = 8) -> dict[str, Any]:
    text = transcript_text or ""
    lowered = text.lower()
    tokens = re.findall(r"[a-z][a-z0-9\-]{2,}", lowered)
    counts = Counter(token for token in tokens if token not in _STOPWORDS)

    if not counts:
        fallback = [
            {
                "id": "c1",
                "canonical_name": "Lesson Overview",
                "aliases": ["overview"],
                "summary": "Fallback concept because transcript was sparse.",
            }
        ]
        return {
            "video_id": video_meta["video_id"],
            "video_url": video_meta["video_url"],
            "languages": video_meta["languages"],
            "concepts": fallback,
            "dependencies": [],
            "pedagogical_flow": ["c1"],
        }

    candidates = [token for token, _ in counts.most_common(max_concepts * 4)]
    chosen: list[str] = []
    used_stems: set[str] = set()

    for token in candidates:
        stem = token[:6]
        if stem in used_stems:
            continue
        used_stems.add(stem)
        chosen.append(token)
        if len(chosen) >= max_concepts:
            break

    concept_terms = sorted(chosen, key=lambda t: lowered.find(t))
    concepts: list[dict[str, Any]] = []
    for idx, term in enumerate(concept_terms, start=1):
        pretty = term.replace("-", " ").title()
        concepts.append(
            {
                "id": f"c{idx}",
                "canonical_name": pretty,
                "aliases": [term],
                "summary": f"Frequently discussed term derived from transcript: {term}.",
            }
        )

    dependencies: list[dict[str, Any]] = []
    for idx in range(len(concepts) - 1):
        source = concepts[idx]["id"]
        target = concepts[idx + 1]["id"]
        dependencies.append(
            {
                "source": source,
                "target": target,
                "relation": "prerequisite",
                "confidence": 0.45,
                "rationale": "Heuristic sequence based on first appearance in transcript.",
            }
        )

    return {
        "video_id": video_meta["video_id"],
        "video_url": video_meta["video_url"],
        "languages": video_meta["languages"],
        "concepts": concepts,
        "dependencies": dependencies,
        "pedagogical_flow": [c["id"] for c in concepts],
    }


def build_user_prompt(video_meta: dict[str, Any], transcript_text: str) -> str:
    transcript_compact = transcript_text.strip()
    return (
        f"video_id: {video_meta['video_id']}\n"
        f"video_url: {video_meta['video_url']}\n"
        f"declared_languages: {', '.join(video_meta['languages'])}\n\n"
        "Transcript:\n"
        f"{transcript_compact}\n"
    )
