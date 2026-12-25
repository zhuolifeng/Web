#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p evidence
docker compose up -d --wait
for script in 01_seed 02_aggregate; do
  docker compose exec -T mongo mongosh --quiet --file "/hw9/$script.js" | tee "evidence/$script.txt"
done
python3 scripts/render_evidence.py
