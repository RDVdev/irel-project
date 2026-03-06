"""Filesystem and metadata utilities for ingestion and pipeline execution."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import yaml


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, payload: Any, indent: int = 2) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=indent)
        f.write("\n")


def write_text(path: Path, text: str) -> None:
    ensure_dir(path.parent)
    path.write_text(text, encoding="utf-8")


def load_yaml(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def slugify(text: str, max_len: int = 48) -> str:
    value = text.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    value = re.sub(r"^-+|-+$", "", value)
    if not value:
        value = "video"
    return value[:max_len]


def short_hash(text: str, n: int = 10) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:n]


def canonical_video_id(spec: dict[str, Any], index: int) -> str:
    explicit = spec.get("id")
    if explicit:
        return slugify(str(explicit), max_len=64)
    url = str(spec.get("url", "")).strip()
    return f"video-{index:02d}-{short_hash(url)}"


def normalize_video_specs(raw_specs: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for idx, spec in enumerate(raw_specs, start=1):
        if not isinstance(spec, dict):
            raise ValueError(f"Invalid entry at index {idx}: expected object")

        url = str(spec.get("url", "")).strip()
        if not url:
            raise ValueError(f"Missing 'url' in entry {idx}")

        languages = spec.get("languages")
        if not isinstance(languages, list) or not languages:
            raise ValueError(f"Missing or invalid 'languages' in entry {idx}")

        norm_languages = [str(lang).strip() for lang in languages if str(lang).strip()]
        if not norm_languages:
            raise ValueError(f"Empty 'languages' in entry {idx}")

        item = {
            "id": canonical_video_id(spec, idx),
            "url": url,
            "languages": norm_languages,
            "topic": str(spec.get("topic", "")).strip(),
            "notes": str(spec.get("notes", "")).strip(),
        }
        normalized.append(item)

    return normalized


def load_video_specs(path: Path) -> list[dict[str, Any]]:
    payload = load_yaml(path)
    if not isinstance(payload, list):
        raise ValueError("Video source file must be a YAML list")
    return normalize_video_specs(payload)
