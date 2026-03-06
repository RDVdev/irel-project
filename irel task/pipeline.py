#!/usr/bin/env python3
"""Run transcription + concept DAG extraction for each video in the manifest."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

import jsonschema
from dotenv import load_dotenv

from irel_pipeline.dag import enforce_dag_output_shape
from irel_pipeline.extract import (
    OpenAIJSONExtractor,
    build_user_prompt,
    load_prompt_template,
    mock_extract,
    sanitize_and_validate_payload,
)
from irel_pipeline.io_utils import read_json, utc_now_iso, write_json, write_text
from irel_pipeline.schemas import DAG_OUTPUT_SCHEMA
from irel_pipeline.transcribe import WhisperTranscriber
from irel_pipeline.visualize import render_dag_html


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("data/manifest.json"), help="Manifest from ingest.py")
    parser.add_argument("--prompt", type=Path, default=Path("prompts/extraction_prompt.md"), help="System prompt for extraction")
    parser.add_argument("--transcripts-dir", type=Path, default=Path("data/transcripts"), help="Where to store transcript files")
    parser.add_argument("--structured-dir", type=Path, default=Path("data/structured"), help="Where to store final JSON DAG outputs")
    parser.add_argument("--graphs-dir", type=Path, default=Path("outputs/graphs"), help="Where to store DAG HTML visualizations")
    parser.add_argument("--summary", type=Path, default=Path("outputs/run_summary.json"), help="Summary report path")

    parser.add_argument("--whisper-model", type=str, default="large-v3", help="Whisper model name")
    parser.add_argument(
        "--whisper-device",
        type=str,
        default="auto",
        choices=["auto", "cpu", "cuda"],
        help="Transcription device",
    )
    parser.add_argument("--whisper-language", type=str, default=None, help="Force Whisper language (optional)")

    parser.add_argument("--llm-model", type=str, default=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"), help="LLM model for extraction")
    parser.add_argument("--api-key-env", type=str, default="OPENAI_API_KEY", help="Env var name for LLM API key")
    parser.add_argument("--base-url-env", type=str, default="OPENAI_BASE_URL", help="Env var name for OpenAI-compatible base URL")

    parser.add_argument("--max-transcript-chars", type=int, default=24000, help="Trim transcript sent to LLM")
    parser.add_argument("--max-videos", type=int, default=0, help="Process only first N videos (0 = all)")
    parser.add_argument("--overwrite", action="store_true", help="Recompute transcripts/outputs even if files exist")
    parser.add_argument("--mock-llm", action="store_true", help="Use heuristic extractor instead of API calls")
    return parser.parse_args()


def trim_transcript(text: str, max_chars: int) -> str:
    cleaned = text.strip()
    if len(cleaned) <= max_chars:
        return cleaned
    head = cleaned[:max_chars]
    marker = "\n\n[Transcript truncated to fit LLM context window.]"
    return head + marker


def load_manifest(path: Path) -> list[dict[str, Any]]:
    payload = read_json(path)
    if not isinstance(payload, list):
        raise ValueError("Manifest must be a JSON list")
    return payload


def ensure_video_meta(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "video_id": str(item["video_id"]),
        "video_url": str(item["video_url"]),
        "languages": [str(x) for x in item.get("languages", []) if str(x).strip()] or ["Unknown"],
    }


def run() -> None:
    load_dotenv()
    args = parse_args()

    entries = load_manifest(args.manifest)
    if args.max_videos > 0:
        entries = entries[: args.max_videos]

    if not entries:
        raise ValueError("Manifest is empty. Run ingest.py first.")

    system_prompt = load_prompt_template(args.prompt)
    transcriber = WhisperTranscriber(
        model_name=args.whisper_model,
        device=args.whisper_device,
        language=args.whisper_language,
    )

    extractor: OpenAIJSONExtractor | None = None
    if not args.mock_llm:
        api_key = os.getenv(args.api_key_env, "").strip()
        if not api_key:
            raise ValueError(
                f"Missing API key. Set env var {args.api_key_env} or run with --mock-llm for dry runs."
            )
        base_url = os.getenv(args.base_url_env, "").strip() or None
        extractor = OpenAIJSONExtractor(model=args.llm_model, api_key=api_key, base_url=base_url)

    summary = {
        "run_started_at_utc": utc_now_iso(),
        "whisper_model": args.whisper_model,
        "whisper_device": args.whisper_device,
        "llm_model": "mock" if args.mock_llm else args.llm_model,
        "processed": [],
        "failed": [],
    }

    for index, item in enumerate(entries, start=1):
        video_meta = ensure_video_meta(item)
        video_id = video_meta["video_id"]
        audio_path = Path(item["audio_path"])
        transcript_json_path = args.transcripts_dir / f"{video_id}.json"
        transcript_txt_path = args.transcripts_dir / f"{video_id}.txt"
        structured_path = args.structured_dir / f"{video_id}.json"
        graph_path = args.graphs_dir / f"{video_id}.html"

        try:
            print(f"[{index}/{len(entries)}] {video_id}: transcribing {audio_path}")
            if transcript_json_path.exists() and transcript_txt_path.exists() and not args.overwrite:
                transcript_payload = read_json(transcript_json_path)
                transcript_text = str(transcript_payload.get("text", "")).strip()
            else:
                transcript_payload = transcriber.transcribe(audio_path)
                transcript_text = transcript_payload["text"]
                write_json(transcript_json_path, transcript_payload)
                write_text(transcript_txt_path, transcript_text)

            prompt_text = trim_transcript(transcript_text, args.max_transcript_chars)
            if args.mock_llm:
                raw_payload = mock_extract(video_meta, prompt_text)
            else:
                assert extractor is not None
                user_prompt = build_user_prompt(video_meta, prompt_text)
                raw_payload = extractor.extract(system_prompt=system_prompt, user_prompt=user_prompt)

            structured = sanitize_and_validate_payload(raw_payload, video_meta)
            structured = enforce_dag_output_shape(structured)
            jsonschema.validate(instance=structured, schema=DAG_OUTPUT_SCHEMA)

            write_json(structured_path, structured)
            render_dag_html(structured, graph_path)

            summary["processed"].append(
                {
                    "video_id": video_id,
                    "video_url": video_meta["video_url"],
                    "transcript_path": str(transcript_txt_path),
                    "structured_path": str(structured_path),
                    "graph_path": str(graph_path),
                }
            )
            print(f"[{index}/{len(entries)}] {video_id}: completed")

        except Exception as exc:
            summary["failed"].append(
                {
                    "video_id": video_id,
                    "video_url": video_meta["video_url"],
                    "error": str(exc),
                }
            )
            print(f"[{index}/{len(entries)}] {video_id}: failed -> {exc}")

    summary["run_completed_at_utc"] = utc_now_iso()
    write_json(args.summary, summary)

    print(
        f"Run finished. Success: {len(summary['processed'])}, "
        f"Failed: {len(summary['failed'])}. Summary: {args.summary}"
    )


if __name__ == "__main__":
    run()
