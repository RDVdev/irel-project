# iREL Recruitment Task 2026
## The Code-Mixed Pedagogical Flow Extractor

This repository implements a full NLP pipeline for extracting concept dependencies from code-mixed educational videos.

The pipeline performs:
1. Audio ingestion from public video URLs.
2. Speech-to-text transcription with Whisper.
3. Concept extraction and linguistic standardization using an LLM.
4. Prerequisite mapping into a directed acyclic graph (DAG).
5. Machine-readable JSON + HTML graph output for each video.

## Why This Output Structure
I use a strict JSON DAG per video because it is:
1. Machine-readable and easy to validate (`jsonschema`).
2. Naturally aligned with prerequisite reasoning (directed edges).
3. Easy to visualize (`pyvis`) and compare across videos.
4. Flexible enough to include normalization evidence (`aliases`, `rationale`, `confidence`).

## Architecture
1. `ingest.py`
Downloads best audio via `yt-dlp`, normalizes to mono 16kHz WAV using `ffmpeg`, and writes `data/manifest.json`.

2. `pipeline.py`
Loads manifest, transcribes each audio file with Whisper, sends transcript to an LLM prompt for extraction, validates schema, enforces DAG constraints, and writes outputs.

3. Post-processing
If LLM output has noisy fields, the code sanitizes and re-maps concept IDs, prunes invalid edges, and enforces acyclicity.

4. Visualization
Each DAG is rendered as an interactive HTML graph.

## Repo Structure
```text
.
├── ingest.py
├── pipeline.py
├── requirements.txt
├── .env.example
├── videos.example.yaml
├── prompts/
│   └── extraction_prompt.md
├── data/
│   └── sources/
│       └── videos.yaml
├── irel_pipeline/
│   ├── io_utils.py
│   ├── transcribe.py
│   ├── extract.py
│   ├── dag.py
│   ├── visualize.py
│   └── schemas.py
└── outputs/
```

## Ubuntu Setup
```bash
sudo apt update && sudo apt install ffmpeg python3-venv python3-pip -y

cd "irel task"
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

One-command alternative:
```bash
bash setup_ubuntu.sh
```

### Optional: GPU Acceleration for Whisper
If CUDA is installed and available, Whisper will run much faster.
Set `--whisper-device cuda` when running `pipeline.py`.

## Configuration
1. Fill your 5 source links and language declarations in `data/sources/videos.yaml`.
2. For API-backed extraction, copy `.env.example` to `.env` and set keys:
```bash
cp .env.example .env
# edit .env: OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL
```

## Run The Pipeline
1. Download and normalize audio:
```bash
python ingest.py --input data/sources/videos.yaml --manifest data/manifest.json
```

2. Run full transcription + extraction (LLM mode):
```bash
python pipeline.py \
  --manifest data/manifest.json \
  --whisper-model large-v3 \
  --llm-model gpt-4.1-mini
```

3. Dry run without API key (heuristic fallback):
```bash
python pipeline.py --manifest data/manifest.json --mock-llm --whisper-model base
```

Optional Makefile shortcuts:
```bash
make check
make ingest
make pipeline
make validate OUTPUT=data/structured/<video-id>.json
```

Detailed phase-wise testing commands are documented in `TESTING.md`.

## Output Files
For each video ID `X`:
1. Transcript text: `data/transcripts/X.txt`
2. Transcript metadata: `data/transcripts/X.json`
3. Structured DAG JSON: `data/structured/X.json`
4. Graph visualization: `outputs/graphs/X.html`

Run summary:
- `outputs/run_summary.json`

## Expected JSON Output Shape
```json
{
  "video_id": "hinglish-dsa-basics",
  "video_url": "https://...",
  "languages": ["Hindi", "English"],
  "concepts": [
    {
      "id": "stack",
      "canonical_name": "Stack",
      "aliases": ["stack", "plate stack analogy"],
      "summary": "LIFO data structure."
    }
  ],
  "dependencies": [
    {
      "source": "stack",
      "target": "dfs",
      "relation": "prerequisite",
      "confidence": 0.84,
      "rationale": "Instructor introduces stack before DFS recursion simulation."
    }
  ],
  "pedagogical_flow": ["stack", "dfs"]
}
```

## Source Disclosure (Fill Before Submission)
| Video ID | URL | Code-Mixed Languages | Domain | Notes |
|---|---|---|---|---|
| hinglish-dsa-basics | REPLACE | Hindi-English | CS | REPLACE |
| hinglish-os-process-thread | REPLACE | Hindi-English | CS | REPLACE |
| hinglish-dbms-normalization | REPLACE | Hindi-English | CS | REPLACE |
| hinglish-cn-routing | REPLACE | Hindi-English | CS | REPLACE |
| hinglish-ml-regression | REPLACE | Hindi-English | ML | REPLACE |

## Demonstration Video Checklist
1. Show the repository and key files.
2. Run `ingest.py` or show already ingested manifest/audio.
3. Run `pipeline.py` on at least one real video.
4. Show generated `data/structured/*.json` and `outputs/graphs/*.html`.
5. Share public-view link (unlisted YouTube or public Drive).

## Submission Checklist
1. Public GitHub repository with code, `requirements.txt`, and this README.
2. Demo video link proving pipeline execution and output generation.

Suggested git commands:
```bash
git branch -m main
git add .
git commit -m "Implement code-mixed pedagogical flow extraction pipeline"
git remote add origin git@github.com:devanshbansal/irel-recruitment-2026.git
git push -u origin main
```

Task note: missing either repo link or demo link leads to automatic disqualification.
