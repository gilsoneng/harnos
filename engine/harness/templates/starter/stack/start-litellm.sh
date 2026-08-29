#!/bin/sh
set -eu
case "${HARNESS_MODEL_PROVIDER:-openai}" in
  openai)
    : "${OPENAI_API_KEY:?OPENAI_API_KEY é obrigatória quando HARNESS_MODEL_PROVIDER=openai}"
    export LITELLM_UPSTREAM_API_KEY="$OPENAI_API_KEY"
    export LITELLM_UPSTREAM_API_BASE="https://api.openai.com/v1"
    export LITELLM_UPSTREAM_FAST_MODEL="openai/${OPENAI_FAST_MODEL:-gpt-5-mini}"
    export LITELLM_UPSTREAM_SMART_MODEL="openai/${OPENAI_SMART_MODEL:-gpt-5-mini}"
    export LITELLM_UPSTREAM_EMBED_MODEL="openai/${OPENAI_EMBED_MODEL:-text-embedding-3-small}"
    ;;
  foundry)
    : "${FOUNDRY_API_KEY:?FOUNDRY_API_KEY é obrigatória quando HARNESS_MODEL_PROVIDER=foundry}"
    : "${FOUNDRY_PROJECT_ENDPOINT:?FOUNDRY_PROJECT_ENDPOINT é obrigatório quando HARNESS_MODEL_PROVIDER=foundry}"
    : "${FOUNDRY_FAST_MODEL:?FOUNDRY_FAST_MODEL é obrigatório quando HARNESS_MODEL_PROVIDER=foundry}"
    : "${FOUNDRY_SMART_MODEL:?FOUNDRY_SMART_MODEL é obrigatório quando HARNESS_MODEL_PROVIDER=foundry}"
    : "${FOUNDRY_EMBED_MODEL:?FOUNDRY_EMBED_MODEL é obrigatório quando HARNESS_MODEL_PROVIDER=foundry}"
    export LITELLM_UPSTREAM_API_KEY="$FOUNDRY_API_KEY"
    export LITELLM_UPSTREAM_API_BASE="${FOUNDRY_PROJECT_ENDPOINT%/}/openai/v1"
    export LITELLM_UPSTREAM_FAST_MODEL="openai/$FOUNDRY_FAST_MODEL"
    export LITELLM_UPSTREAM_SMART_MODEL="openai/$FOUNDRY_SMART_MODEL"
    export LITELLM_UPSTREAM_EMBED_MODEL="openai/$FOUNDRY_EMBED_MODEL"
    ;;
  *) echo "HARNESS_MODEL_PROVIDER deve ser 'openai' ou 'foundry'." >&2; exit 64 ;;
esac
exec litellm --config /app/litellm.yaml --port 4000
