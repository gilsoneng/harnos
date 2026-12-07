#!/bin/sh
# Seleciona o provedor upstream sem imprimir chaves ou endpoints no log do container.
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
  ollama)
    # Ollama local (OpenAI-compat em /v1). Do container, o host é host.docker.internal
    # no Docker Desktop (Windows/Mac); no Linux, defina OLLAMA_API_BASE manualmente.
    export LITELLM_UPSTREAM_API_KEY="${OLLAMA_API_KEY:-ollama}"
    export LITELLM_UPSTREAM_API_BASE="${OLLAMA_API_BASE:-http://host.docker.internal:11434/v1}"
    export LITELLM_UPSTREAM_FAST_MODEL="openai/${OLLAMA_FAST_MODEL:-llama3.2:3b}"
    export LITELLM_UPSTREAM_SMART_MODEL="openai/${OLLAMA_SMART_MODEL:-qwen2.5:7b}"
    export LITELLM_UPSTREAM_EMBED_MODEL="openai/${OLLAMA_EMBED_MODEL:-nomic-embed-text}"
    ;;
  *)
    echo "HARNESS_MODEL_PROVIDER deve ser 'openai', 'foundry' ou 'ollama'." >&2
    exit 64
    ;;
esac

# Override por-alias (perfil híbrido): se LITELLM_<ALIAS>_API_BASE etc. estiverem
# definidos, aquele alias usa outro upstream; senão cai no upstream compartilhado
# acima. Com nada definido, o comportamento é idêntico ao de antes (single upstream).
export LITELLM_FAST_MODEL="${LITELLM_FAST_MODEL:-$LITELLM_UPSTREAM_FAST_MODEL}"
export LITELLM_FAST_API_BASE="${LITELLM_FAST_API_BASE:-$LITELLM_UPSTREAM_API_BASE}"
export LITELLM_FAST_API_KEY="${LITELLM_FAST_API_KEY:-$LITELLM_UPSTREAM_API_KEY}"
export LITELLM_SMART_MODEL="${LITELLM_SMART_MODEL:-$LITELLM_UPSTREAM_SMART_MODEL}"
export LITELLM_SMART_API_BASE="${LITELLM_SMART_API_BASE:-$LITELLM_UPSTREAM_API_BASE}"
export LITELLM_SMART_API_KEY="${LITELLM_SMART_API_KEY:-$LITELLM_UPSTREAM_API_KEY}"
export LITELLM_EMBED_MODEL="${LITELLM_EMBED_MODEL:-$LITELLM_UPSTREAM_EMBED_MODEL}"
export LITELLM_EMBED_API_BASE="${LITELLM_EMBED_API_BASE:-$LITELLM_UPSTREAM_API_BASE}"
export LITELLM_EMBED_API_KEY="${LITELLM_EMBED_API_KEY:-$LITELLM_UPSTREAM_API_KEY}"

# Apelidos por função: triage segue o fast; judge, long e batch seguem o smart,
# salvo LITELLM_<APELIDO>_MODEL/_API_BASE/_API_KEY no .env.
export LITELLM_TRIAGE_MODEL="${LITELLM_TRIAGE_MODEL:-$LITELLM_FAST_MODEL}"
export LITELLM_TRIAGE_API_BASE="${LITELLM_TRIAGE_API_BASE:-$LITELLM_FAST_API_BASE}"
export LITELLM_TRIAGE_API_KEY="${LITELLM_TRIAGE_API_KEY:-$LITELLM_FAST_API_KEY}"
export LITELLM_JUDGE_MODEL="${LITELLM_JUDGE_MODEL:-$LITELLM_SMART_MODEL}"
export LITELLM_JUDGE_API_BASE="${LITELLM_JUDGE_API_BASE:-$LITELLM_SMART_API_BASE}"
export LITELLM_JUDGE_API_KEY="${LITELLM_JUDGE_API_KEY:-$LITELLM_SMART_API_KEY}"
export LITELLM_LONG_MODEL="${LITELLM_LONG_MODEL:-$LITELLM_SMART_MODEL}"
export LITELLM_LONG_API_BASE="${LITELLM_LONG_API_BASE:-$LITELLM_SMART_API_BASE}"
export LITELLM_LONG_API_KEY="${LITELLM_LONG_API_KEY:-$LITELLM_SMART_API_KEY}"
export LITELLM_BATCH_MODEL="${LITELLM_BATCH_MODEL:-$LITELLM_SMART_MODEL}"
export LITELLM_BATCH_API_BASE="${LITELLM_BATCH_API_BASE:-$LITELLM_SMART_API_BASE}"
export LITELLM_BATCH_API_KEY="${LITELLM_BATCH_API_KEY:-$LITELLM_SMART_API_KEY}"

# Configuração final: tag 'privado' nos deployments locais e cache de prefixo em
# modelo Anthropic (render_litellm_config.py). Falha aqui = LiteLLM não sobe.
python /app/render_litellm_config.py /app/litellm.yaml /tmp/litellm.rendered.yaml

exec litellm --config /tmp/litellm.rendered.yaml --host "${LITELLM_HOST:-0.0.0.0}" --port 4000
