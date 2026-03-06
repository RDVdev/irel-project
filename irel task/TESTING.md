# Functional Testing Guide

This guide maps directly to your 4 testing phases.

## 0) One-time setup
```bash
cd "/home/devansh/sem4/irel task"
bash setup_ubuntu.sh
source venv/bin/activate
```

## Phase 1: Audio Ingestion Testing
Goal: verify URL -> downloadable audio -> normalized WAV, and robust failure handling.

### 1A) Happy path (single short video)
Create a temporary one-video source list:
```bash
cat > data/sources/phase1_valid.yaml <<'YAML'
- id: phase1-valid
  url: "https://www.youtube.com/watch?v=REPLACE_WITH_SHORT_VIDEO"
  languages: ["Hindi", "English"]
  topic: "Test"
  notes: "~1 min clip"
YAML
```

Run ingestion:
```bash
python ingest.py \
  --input data/sources/phase1_valid.yaml \
  --manifest data/phase1_manifest.json \
  --errors data/phase1_errors.json \
  --overwrite
```

Expected:
1. `data/audio/phase1-valid.wav` exists.
2. `data/phase1_manifest.json` has one success entry.
3. `data/phase1_errors.json` is empty (`[]`).

### 1B) Failure case (invalid URL)
```bash
cat > data/sources/phase1_invalid.yaml <<'YAML'
- id: phase1-bad
  url: "https://www.youtube.com/watch?v=this_is_not_a_real_id"
  languages: ["Hindi", "English"]
  topic: "Invalid URL test"
  notes: "Should fail cleanly"
YAML

python ingest.py \
  --input data/sources/phase1_invalid.yaml \
  --manifest data/phase1_invalid_manifest.json \
  --errors data/phase1_invalid_errors.json
```

Expected failure behavior:
1. Command finishes without Python traceback crash loop.
2. `data/phase1_invalid_manifest.json` has 0 successful entries.
3. `data/phase1_invalid_errors.json` contains clean error details.

Optional strict mode:
```bash
python ingest.py --input data/sources/phase1_invalid.yaml --fail-fast
```

## Phase 2: Whisper Transcription Testing
Goal: check code-mixed fidelity (not over-translation).

Input: use a known 30s clip with technical + colloquial Hinglish.

```bash
python - <<'PY'
from pathlib import Path
import json
from irel_pipeline.transcribe import WhisperTranscriber

audio = Path("data/audio/phase1-valid.wav")
transcriber = WhisperTranscriber(model_name="base", device="auto")
out = transcriber.transcribe(audio)

print("detected_language:", out["language"])
print("preview:\n", out["text"][:800])
Path("data/transcripts").mkdir(parents=True, exist_ok=True)
Path("data/transcripts/phase2_test.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
PY
```

Check manually:
1. English technical terms remain (e.g., "binary search", "stack", etc.).
2. Hindi filler words are preserved where spoken.
3. Output is transcription, not full semantic translation.

Tip: if quality is weak on noisy audio, test with `--whisper-model small` or `large-v3` in full pipeline.

## Phase 3: LLM Processing Testing
Goal: validate extraction, standardization, dependency logic, and strict JSON.

### 3A) Dry test without API (`mock_extract`)
```bash
python - <<'PY'
import json
from irel_pipeline.extract import mock_extract, sanitize_and_validate_payload
from irel_pipeline.dag import enforce_dag_output_shape

video_meta = {
  "video_id": "phase3-mock",
  "video_url": "https://example.com/mock",
  "languages": ["Hindi", "English"]
}

snippet = "Pehle sorted array samjho, then binary search ka mid compare logic aata hai, then complexity O(log n)."
raw = mock_extract(video_meta, snippet)
clean = sanitize_and_validate_payload(raw, video_meta)
final = enforce_dag_output_shape(clean)

print(json.dumps(final, ensure_ascii=False, indent=2))
PY
```

### 3B) Real LLM prompt test (recommended)
Set env first:
```bash
cp -n .env.example .env
# edit .env and fill OPENAI_API_KEY
set -a; source .env; set +a
```

Run isolated LLM extraction:
```bash
python - <<'PY'
import json
import os
from pathlib import Path
from irel_pipeline.extract import OpenAIJSONExtractor, load_prompt_template, build_user_prompt, sanitize_and_validate_payload
from irel_pipeline.dag import enforce_dag_output_shape

video_meta = {
  "video_id": "phase3-live",
  "video_url": "https://example.com/live",
  "languages": ["Hindi", "English"]
}

snippet = "Agar recursion samajh gaya, toh DFS ka call stack behavior clear ho jata hai. Pehle stack concept aata hai, phir DFS traversal."
system_prompt = load_prompt_template(Path("prompts/extraction_prompt.md"))
user_prompt = build_user_prompt(video_meta, snippet)

extractor = OpenAIJSONExtractor(
  model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
  api_key=os.environ["OPENAI_API_KEY"],
  base_url=os.getenv("OPENAI_BASE_URL") or None,
)
raw = extractor.extract(system_prompt=system_prompt, user_prompt=user_prompt)
clean = sanitize_and_validate_payload(raw, video_meta)
final = enforce_dag_output_shape(clean)
print(json.dumps(final, ensure_ascii=False, indent=2))
PY
```

Failure checks:
1. Standardization: `canonical_name` values should be formal English terms.
2. Dependencies: edge direction should reflect teaching order.
3. Format: output must parse as strict JSON (no chatty prose).

## Phase 4: End-to-End + Output Validation
Goal: run one full URL through ingest + pipeline + DAG/schema validation.

### 4A) Single-video end-to-end run
```bash
cat > data/sources/phase4_one.yaml <<'YAML'
- id: phase4-one
  url: "https://www.youtube.com/watch?v=REPLACE_WITH_REAL_VIDEO"
  languages: ["Hindi", "English"]
  topic: "End-to-end test"
  notes: "Single URL smoke test"
YAML

python ingest.py \
  --input data/sources/phase4_one.yaml \
  --manifest data/phase4_manifest.json \
  --errors data/phase4_errors.json \
  --overwrite

python pipeline.py \
  --manifest data/phase4_manifest.json \
  --whisper-model base \
  --max-videos 1 \
  --overwrite
```

### 4B) Validate output schema + no cycles
```bash
python scripts/validate_output.py --input data/structured/phase4-one.json
```

Expected:
1. `outputs/run_summary.json` shows success for `phase4-one`.
2. `data/structured/phase4-one.json` is valid and acyclic.
3. `outputs/graphs/phase4-one.html` opens correctly.

## Useful quick checks
```bash
# Sanity compile
python3 -m py_compile ingest.py pipeline.py irel_pipeline/*.py scripts/*.py

# See run failures quickly
python - <<'PY'
import json
from pathlib import Path
p = Path('outputs/run_summary.json')
if p.exists():
    s = json.loads(p.read_text(encoding='utf-8'))
    print('failed=', len(s.get('failed', [])))
    for item in s.get('failed', []):
        print('-', item.get('video_id'), '->', item.get('error'))
else:
    print('outputs/run_summary.json not found')
PY
```
