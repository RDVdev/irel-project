#!/usr/bin/env bash
set -euo pipefail

# Run this script from the project root.
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

sudo apt update
sudo apt install ffmpeg python3-venv python3-pip -y

if [[ ! -d "${PROJECT_ROOT}/venv" ]]; then
  python3 -m venv "${PROJECT_ROOT}/venv"
fi

# shellcheck disable=SC1091
source "${PROJECT_ROOT}/venv/bin/activate"

pip install --upgrade pip
pip install -r "${PROJECT_ROOT}/requirements.txt"

echo "Setup complete. Next steps:"
echo "1) source venv/bin/activate"
echo "2) Fill data/sources/videos.yaml with 5 real links"
echo "3) Run: python ingest.py"
echo "4) Run: python pipeline.py"
