#!/bin/sh
# Start a free open model on this machine. Usage: local-model.sh HUGGING_FACE_NAME CONTEXT THINKING_TOKENS
mkdir -p ~/models
docker run -d --name llm --network host --user "$(id -u):$(id -g)" \
  -v ~/models:/models -e LLAMA_CACHE=/models -e HF_HOME=/models -e HOME=/models \
  ghcr.io/ggml-org/llama.cpp:server@sha256:39d531ef01cf30b251ab62fcab590bd8476e8a47f03f371ac6b0830859759365 \
  -hf "$1" --no-mmproj --ctx-size "$2" --parallel 1 --reasoning-budget "$3" --host 127.0.0.1 --port 8080
for _ in $(seq 240); do
  curl -sf http://127.0.0.1:8080/health && exit 0
  docker ps -q --filter name=llm | grep -q . || break
  sleep 5
done
docker logs llm 2>&1 | tail -50
exit 1
