"""Whisper transcription utilities."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import whisper


class WhisperTranscriber:
    def __init__(self, model_name: str = "large-v3", device: str = "auto", language: str | None = None):
        self.model_name = model_name
        self.device = self._resolve_device(device)
        self.language = language
        self.model = whisper.load_model(model_name, device=self.device)
        self.fp16 = self.device == "cuda"

    @staticmethod
    def _resolve_device(device: str) -> str:
        if device in {"cpu", "cuda"}:
            return device
        if device != "auto":
            raise ValueError("device must be one of: auto, cpu, cuda")

        try:
            import torch

            return "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:
            return "cpu"

    def transcribe(self, audio_path: Path) -> dict[str, Any]:
        result = self.model.transcribe(
            str(audio_path),
            fp16=self.fp16,
            language=self.language,
            task="transcribe",
            verbose=False,
        )

        segments = []
        for seg in result.get("segments", []):
            segments.append(
                {
                    "id": seg.get("id"),
                    "start": float(seg.get("start", 0.0)),
                    "end": float(seg.get("end", 0.0)),
                    "text": str(seg.get("text", "")).strip(),
                }
            )

        return {
            "text": str(result.get("text", "")).strip(),
            "language": str(result.get("language", "unknown")),
            "segments": segments,
            "model": self.model_name,
            "device": self.device,
        }
