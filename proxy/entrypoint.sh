#!/usr/bin/env bash
# Runs vLLM (loopback only) and the proxy (public) in one container. If either
# process exits, the other is stopped so the restart policy recovers both.
set -euo pipefail

: "${API_KEY:?API_KEY must be set}"
: "${MODEL_NAME:?MODEL_NAME must be set}"

# Read from the environment so the key does not appear in the process list.
export VLLM_API_KEY="$API_KEY"

vllm serve "$MODEL_NAME" \
    --host 127.0.0.1 \
    --port 8000 \
    --dtype "${DTYPE:-bfloat16}" \
    --max-model-len "${MAX_MODEL_LEN:-2048}" \
    --max-num-seqs "${MAX_NUM_SEQS:-4}" \
    "$@" &

# The proxy has its own environment and must not inherit vLLM's preloads.
env -u LD_PRELOAD \
    HF_HOME=/opt/proxy-models \
    HF_HUB_OFFLINE=1 \
    OMP_NUM_THREADS="${PROXY_THREADS:-2}" \
    /opt/proxy-venv/bin/uvicorn main:app \
    --app-dir /opt/proxy --host 0.0.0.0 --port 8080 &

stop() { kill -TERM $(jobs -p) 2>/dev/null || true; }
trap 'stop; wait; exit 0' TERM INT

status=0
wait -n || status=$?
stop
wait || true
# A service process exiting on its own is always a failure.
exit $((status == 0 ? 1 : status))
