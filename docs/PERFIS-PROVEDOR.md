# Perfis de provedor + escala (Frentes B e C)

Guia dos perfis de modelo (managed / hybrid / local-offline), embeddings locais, locking de state e bindings de escopo global. **Tudo é opt-in: sem configurar nada, o comportamento é idêntico ao de hoje (Fase 2 verde).**

> Status: implementado e validado **offline** (lógica + config). As pernas que dependem de Docker/rede (Ollama vivo, TEI de embeddings, medição de qualidade) estão marcadas com ⚠️ **validar na máquina**.

---

## 1. Perfis de provedor de modelos

O gateway (LiteLLM) roteia três aliases — `fast`, `smart`, `embed`. Um perfil decide de onde vem cada um.

| Perfil | fast | smart | embed | Rede | Custo de token |
|---|---|---|---|---|---|
| **managed** (default) | provedor | provedor | provedor | externa | por uso |
| **hybrid** | Ollama local | provedor | provedor/TEI | mista | só no smart |
| **local** | Ollama local | Ollama local | TEI local | offline | zero |

### managed (nada muda)
`HARNESS_MODEL_PROVIDER=openai` ou `foundry`, como hoje. Continua idêntico.

### hybrid — small model local, resto no provedor
Mantenha `HARNESS_MODEL_PROVIDER=foundry` e redirecione só o alias `fast`:
```
LITELLM_FAST_MODEL=openai/llama3.2:3b
LITELLM_FAST_API_BASE=http://host.docker.internal:11434/v1
LITELLM_FAST_API_KEY=ollama
```
`smart` e `embed` seguem no Foundry. Recrie o litellm: `docker compose up -d --force-recreate litellm`. ⚠️ requer Ollama no host.

### local / offline — tudo local
```
HARNESS_MODEL_PROVIDER=ollama
OLLAMA_API_BASE=http://host.docker.internal:11434/v1   # Linux: use o IP do host
OLLAMA_FAST_MODEL=llama3.2:3b
OLLAMA_SMART_MODEL=qwen2.5:7b
```
E os embeddings locais (seção 2). ⚠️ requer Ollama no host + o TEI de embeddings.

**Linux sem Docker Desktop:** com firewall em DROP o contêiner não alcança o Ollama do host. Use
`OLLAMA_API_BASE=http://127.0.0.1:11434/v1`, `LITELLM_EMBED_API_BASE=http://127.0.0.1:8081/v1` e
`HARNESS_COMPOSE_OVERRIDES=engine/stack/docker-compose.linux-local.yml` (LiteLLM na rede do host,
só em 127.0.0.1). Detalhes em `engine/README.md`, seção "Linux".

---

### Apelidos por função, tag `privado` e chaves por cliente (fase 2)

| Apelido | Padrão (sem override) | Uso |
|---|---|---|
| `fast` / `triage` | modelo do fast | classificar, rotear, resumir curto |
| `smart` | modelo do smart | trabalho principal (reserva: `fast`) |
| `judge` | modelo do smart | revisar o smart; prefira outra família (`LITELLM_JUDGE_*`) |
| `long` | modelo do smart | janela longa; recebe `context_window_fallbacks` de fast/triage/smart |
| `batch` | modelo do smart | lotes sem pressa |
| `embed` | provedor ou TEI | embeddings |

Cada apelido aceita `LITELLM_<APELIDO>_MODEL/_API_BASE/_API_KEY` no `.env`.

**Tag `privado`.** Na partida, `stack/render_litellm_config.py` marca com `privado` todo deployment
local (modelo `ollama/…` ou endereço 127.0.0.1, localhost, host.docker.internal, `embeddings`,
`ollama`, ou hosts em `HARNESS_PRIVATE_HOSTS`). Com `enable_tag_filtering`, uma chamada com
`"metadata": {"tags": ["privado"]}` (ou cabeçalho `x-litellm-tags: privado`) só cai em modelo local; se o
apelido não tiver deployment local, o LiteLLM recusa ("Not allowed to access model due to tags
configuration"), e com o Ollama parado a chamada falha em vez de ir para a API (as reservas também
são filtradas). Nunca use a tag `default`: uma tag sem par cairia nela; o render recusa essa config.
Validado com o Router do LiteLLM 1.94.0 (API simulada, Ollama em porta fechada).

**Cache de prefixo.** O render liga `cache_control_injection_points` (mensagem de sistema) só em
modelo Anthropic (`anthropic/`, ou `bedrock/`/`vertex_ai/` com claude). `HARNESS_PROMPT_CACHE=off` desliga.
Modelos locais e OpenAI não precisam.

**Chaves por cliente.** O gateway guarda chaves e gasto no Postgres próprio (`litellm-db`,
`LITELLM_DB_PASSWORD`). `harness keys create` (sem nome: `claude-code`, `codex`, `painel`) gera uma chave
por cliente com teto `HARNESS_KEY_BUDGET_USD` por `HARNESS_KEY_BUDGET_DURATION` e os apelidos de
`HARNESS_KEY_MODELS`. A chave vai para `~/.config/harnos/keys/<nome>.key` (600) ou aparece uma vez com
`--show`; nunca entra no state. `harness keys list` e `harness keys info NOME` mostram teto e gasto.
O teto só limita modelo com preço (API); no perfil local o gasto fica em zero.

## 2. Embeddings locais (TEI ou Ollama)

O `indexer` (que roda no host) escolhe o backend por `HARNESS_EMBED_BACKEND`:

- `foundry` / `litellm` — comportamento atual (default derivado do provider).
- `tei` — servidor TEI local de embeddings (subido pelo compose, seção 4).
- `ollama` — Ollama local.

```
HARNESS_EMBED_BACKEND=tei
HARNESS_EMBED_URL=http://127.0.0.1:8081
HARNESS_EMBED_MODEL_ID=            # Ollama exige (ex.: nomic-embed-text); TEI ignora
HARNESS_EMBED_DIM=1024             # DEVE casar com o modelo — ver abaixo
```

### ⚠️ Dimensão do vetor — atenção
A tabela `memory_chunks` é criada com uma dimensão fixa. Os modelos diferem:

| Modelo | Dimensão |
|---|---|
| text-embedding-3-small (Foundry/OpenAI) | 1536 |
| BAAI/bge-m3 (TEI, default local) | 1024 |
| nomic-embed-text (Ollama) | 768 |

`HARNESS_EMBED_DIM` (default 1536) controla a dimensão da tabela. **Trocar de modelo com dimensão diferente exige reindexar do zero** (uma tabela não mistura dimensões). Para trocar:
```
# apague a tabela e reindexe
docker compose exec memory-db psql -U harness -d harness_memory -c "DROP TABLE IF EXISTS memory_chunks;"
# defina HARNESS_EMBED_DIM correto e rode a indexação de novo
```

---

## 3. Locking de state (Frente C)

`apply` agora adquire um lock (`.harness/state.lock`) para dois apply concorrentes não corromperem o `state.json`. Atômico e cross-platform. Se um apply anterior morreu e deixou o lock, ele é considerado obsoleto após 1h e removido automaticamente. Para desativar (ex.: CI single-runner): `HARNESS_NO_LOCK=1`. Se aparecer "state travado por outro apply" e você tiver certeza de que nada está rodando, apague o arquivo `.harness/state.lock`.

---

## 4. Compose: serviço de embeddings local (opt-in)

Um segundo TEI, servindo o modelo de embeddings, entra **só** com o profile `local` (não sobe no `up` normal):
```
docker compose --profile local up -d
# sobe tudo + o serviço 'embeddings' em 127.0.0.1:8081 (BAAI/bge-m3)
```
Trocar o modelo do TEI de embeddings: `HARNESS_EMBED_LOCAL_MODEL=<hf-model-id>` (lembre da dimensão).

---

## 5. Bindings de escopo global (Frente C)

Por padrão as configs de cliente são escritas no projeto (`.mcp.json`, `.cursor/mcp.json`, ...). Para escrever na config **global do usuário** (`~/.claude.json`, `~/.cursor/mcp.json`, ...):
```
HARNESS_CLIENT_SCOPE=global            # todos os clientes no escopo global
# ou seletivo:
HARNESS_CLIENT_GLOBAL=cursor,codex     # só esses no global
```
⚠️ Os caminhos globais (`GLOBAL_CLIENT_PATHS` em `providers/client_binding.py`) devem ser conferidos contra a versão vigente de cada cliente antes de usar em produção.

---

## 6. O que foi validado aqui vs. o que validar na máquina

**Validado offline (lógica + config):**
- Lock de state: conflito, liberação, remoção de lock obsoleto, bypass — testes verdes.
- Roteamento de embeddings (foundry/litellm/tei/ollama) e dimensão configurável — testes verdes.
- `start-litellm.sh`: os quatro casos (openai/foundry/ollama/híbrido) resolvem os aliases corretamente; **o default foundry ficou byte-a-byte igual ao de antes**.
- `docker compose config`: válido; `embeddings` só aparece com `--profile local`.
- Bindings globais: seleção de caminho, apply fora do projeto, health — testes verdes.
- Novos testes offline em `tests/test_scaling_and_profiles.py`.

**⚠️ Validar na sua máquina (precisa Docker/rede/Ollama):**
1. Suíte offline completa: `python -m pytest -q -m "not integration"` (deve continuar verde).
2. Suíte de integração (managed/Foundry, como na Fase 2): continua verde.
3. Perfil hybrid: instalar Ollama, `ollama pull llama3.2:3b`, setar as vars de hybrid, recriar litellm, `harness ... doctor` + um recall.
4. Perfil local: `docker compose --profile local up -d`, `HARNESS_EMBED_BACKEND=tei`, `HARNESS_EMBED_DIM=1024`, reindexar, recall offline.
5. Medir qualidade do embedding local vs. `text-embedding-3-small` (hipótese H-010) antes de adotar o local como default.
6. Bindings globais: conferir os caminhos por cliente.

---

## 7. Frente C-3 — empacotamento (status)

`plugin.harness.yaml` foi anotado com os perfis. O empacotamento como plugin/marketplace instalável de fato (bundle + registro) é o próximo passo e precisa do tooling de plugin para ser validado — não dá para exercitar offline aqui.
