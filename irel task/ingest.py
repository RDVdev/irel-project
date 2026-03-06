#!/usr/bin/env python3
"""Download educational videos and normalize their audio for transcription."""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path
from typing import Any

from yt_dlp import YoutubeDL

from irel_pipeline.io_utils import ensure_dir, load_video_specs, utc_now_iso, write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("data/sources/videos.yaml"), help="YAML file with video URLs and languages")
    parser.add_argument("--manifest", type=Path, default=Path("data/manifest.json"), help="Where to write processed manifest JSON")
    parser.add_argument(
        "--errors",
        type=Path,
        default=Path("data/manifest_errors.json"),
        help="Where to write per-video ingestion failures",
    )
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw_audio"), help="Directory for raw downloaded audio")
    parser.add_argument("--audio-dir", type=Path, default=Path("data/audio"), help="Directory for normalized wav audio")
    parser.add_argument("--overwrite", action="store_true", help="Redownload and reconvert even if output exists")
    parser.add_argument("--keep-raw", action="store_true", help="Do not delete raw downloaded audio files")
    parser.add_argument("--fail-fast", action="store_true", help="Stop immediately on first failed URL")
    return parser.parse_args()


def require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found. Install it with: sudo apt install ffmpeg")


def _resolve_downloaded_path(info: dict[str, Any], raw_dir: Path, video_id: str) -> Path:
    requested = info.get("requested_downloads")
    if isinstance(requested, list) and requested:
        maybe_path = requested[0].get("filepath")
        if maybe_path:
            return Path(maybe_path)

    filename = info.get("_filename")
    if filename:
        return Path(filename)

    matches = sorted(raw_dir.glob(f"{video_id}.*"))
    if matches:
        return matches[0]

    raise FileNotFoundError(f"Could not locate downloaded file for {video_id}")


def normalize_audio(input_path: Path, output_path: Path) -> None:
    ensure_dir(output_path.parent)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(input_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        str(output_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"ffmpeg failed for {input_path}:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )


def download_and_prepare(
    spec: dict[str, Any],
    raw_dir: Path,
    audio_dir: Path,
    overwrite: bool,
    keep_raw: bool,
) -> dict[str, Any]:
    video_id = spec["id"]
    target_audio = audio_dir / f"{video_id}.wav"

    if target_audio.exists() and not overwrite:
        return {
            "video_id": video_id,
            "video_url": spec["url"],
            "languages": spec["languages"],
            "topic": spec.get("topic", ""),
            "notes": spec.get("notes", ""),
            "audio_path": str(target_audio),
            "downloaded_at_utc": utc_now_iso(),
            "status": "reused",
        }

    ensure_dir(raw_dir)
    ensure_dir(audio_dir)

    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": str(raw_dir / f"{video_id}.%(ext)s"),
        "quiet": False,
        "noplaylist": True,
        "no_warnings": True,
    }

    with YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(spec["url"], download=True)

    downloaded_path = _resolve_downloaded_path(info, raw_dir, video_id)
    normalize_audio(downloaded_path, target_audio)

    if downloaded_path.exists() and not keep_raw:
        downloaded_path.unlink(missing_ok=True)

    return {
        "video_id": video_id,
        "video_url": spec["url"],
        "languages": spec["languages"],
        "topic": spec.get("topic", ""),
        "notes": spec.get("notes", ""),
        "audio_path": str(target_audio),
        "title": str(info.get("title", "")).strip(),
        "duration_seconds": int(info.get("duration") or 0),
        "downloaded_at_utc": utc_now_iso(),
        "status": "downloaded",
    }


def main() -> None:
    args = parse_args()
    require_ffmpeg()

    specs = load_video_specs(args.input)
    if len(specs) < 5:
        print(
            f"Warning: {args.input} currently has {len(specs)} entries. "
            "Task requires 5 videos for final submission."
        )

    manifest: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for i, spec in enumerate(specs, start=1):
        print(f"[{i}/{len(specs)}] Processing {spec['id']} -> {spec['url']}")
        try:
            item = download_and_prepare(
                spec=spec,
                raw_dir=args.raw_dir,
                audio_dir=args.audio_dir,
                overwrite=args.overwrite,
                keep_raw=args.keep_raw,
            )
            manifest.append(item)
        except Exception as exc:
            error_item = {
                "video_id": spec.get("id", "unknown"),
                "video_url": spec.get("url", ""),
                "error": str(exc),
                "status": "failed",
                "failed_at_utc": utc_now_iso(),
            }
            failures.append(error_item)
            print(f"[{i}/{len(specs)}] Failed {spec.get('id', 'unknown')}: {exc}")
            if args.fail_fast:
                raise

    write_json(args.manifest, manifest)
    write_json(args.errors, failures)
    print(
        f"Wrote manifest with {len(manifest)} successful entries to {args.manifest}. "
        f"Failures: {len(failures)} (details: {args.errors})"
    )


if __name__ == "__main__":
    main()
