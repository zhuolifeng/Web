#!/usr/bin/env bash
# 从原工程启动演示库、模型和 Spring Boot，等接口就绪后建索引。前端另开终端。
set -euo pipefail
cd "$(dirname "$0")/../.."
HW=hw11-milvus
PY="$HOME/.cache/bookstore-hw11/venv/bin/python"
if [[ ! -f backend/pom.xml ]]; then
  echo "请从原书城工程启动。仅解压提交包时，请按 HW11_MILVUS.md 的 --sample 方式复现向量库。" >&2
  exit 1
fi
for url in http://127.0.0.1:8112/health http://127.0.0.1:8080/api/v1/books; do
  if curl -s --max-time 2 "$url" >/dev/null; then
    echo "已有服务在响应 $url，请先确认端口或采用分步启动。" >&2
    exit 1
  fi
done
bash "$HW/scripts/setup.sh"
docker compose -f "$HW/docker-compose.yml" up -d --wait
mvn -q -f backend/pom.xml -DskipTests package
cleanup() {
  for pid in "${app:-}" "${model:-}"; do
    if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; fi
  done
}
trap cleanup EXIT
trap 'exit 130' INT TERM
"$PY" "$HW/scripts/embedding_server.py" &
model=$!
java -jar backend/target/bookstore-backend-0.0.1-SNAPSHOT.jar --spring.profiles.active=hw11 &
app=$!
wait_for() {
  for ((i=0; i<300; ++i)); do
    if curl --max-time 3 -fs "$1" >/dev/null; then return; fi
    if ! kill -0 "$model" "$app" 2>/dev/null; then echo "服务启动失败，请查看上方日志" >&2; exit 1; fi
    sleep 1
  done
  echo "等待 $1 超时" >&2
  exit 1
}
wait_for http://127.0.0.1:8112/health
wait_for http://127.0.0.1:8080/api/v1/books
"$PY" "$HW/scripts/index_books.py"
echo "已就绪。另开终端执行 cd frontend && npm start，打开 http://localhost:3000/semantic-search"
echo "Ctrl+C 停止 Spring Boot 和 BGE，Docker 容器单独用 docker compose 停止。"
wait "$app"
