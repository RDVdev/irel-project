.PHONY: setup check ingest pipeline mock validate

setup:
	bash setup_ubuntu.sh

check:
	python3 -m py_compile ingest.py pipeline.py irel_pipeline/*.py

ingest:
	python ingest.py --input data/sources/videos.yaml --manifest data/manifest.json

pipeline:
	python pipeline.py --manifest data/manifest.json --whisper-model large-v3

mock:
	python pipeline.py --manifest data/manifest.json --mock-llm --whisper-model base

validate:
	@if [ -z "$(OUTPUT)" ]; then echo "Usage: make validate OUTPUT=data/structured/<video-id>.json"; exit 1; fi
	python scripts/validate_output.py --input "$(OUTPUT)"
