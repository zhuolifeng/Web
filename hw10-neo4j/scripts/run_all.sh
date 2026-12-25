#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p evidence
docker compose up -d --wait
run_cypher() {
  docker compose exec -T neo4j cypher-shell -u neo4j -p "${NEO4J_PASSWORD:-bookstore10}" --format plain < "$1"
}
run_cypher scripts/01_init.cypher
run_cypher scripts/02_check.cypher | tee evidence/graph-check.txt
