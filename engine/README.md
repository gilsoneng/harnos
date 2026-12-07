# HarnOS 0.2

Reconciliador declarativo para aplicar `components.yaml` e operar um harness portátil em
Claude Code, Codex, Cursor e OpenCode. A integração local usa LiteLLM, pgvector,
BGE/TEI e Langfuse v4, mantendo fallbacks offline para a memória.

## Instalação

```powershell
cd engine
python -m pip install -e ".[dev,mcp,memory]"
```

## Primeiro uso no Windows

```powershell
Copy-Item stack\.env.example stack\.env
# Edite stack\.env: selecione openai ou foundry e preencha os requisitos do provedor.
harness --project .. doctor
harness --project .. plan
harness --project .. apply --auto-approve
harness --project .. status
```

O Docker Desktop precisa estar iniciado. O primeiro `apply` pode levar alguns minutos:
Langfuse executa migrações e o TEI baixa o modelo BGE. Todas as portas publicadas ficam
em `127.0.0.1`.

## Painel visual local

Instale o extra de interface e abra o painel a partir da raiz do projeto:

```powershell
cd engine
python -m pip install -e ".[ui,dev,mcp,memory]"
cd ..
harness --project . ui
```

O navegador abre em `http://127.0.0.1:8765`. O painel fica restrito a `127.0.0.1`,
exige uma sessão efêmera criada pelo comando e mantém chaves mascaradas. Ele oferece
doctor, plano/aplicação confirmada, topologia, configuração, indexação/recall de
memória, logs Docker e resumo do Langfuse. A jornada em blocos diferencia módulos ativos,
habilitados, inoperáveis e inativos; cada estado informa o motivo e a próxima ação. Use
`Tour desta página` para orientação contextual e `Demonstração desta página` para explorar
sem alterar YAML, `.env`, Docker ou o projeto ativo. Fechar o navegador não interrompe um job.

## Memória

```powershell
$env:HARNESS_DATABASE_URL='postgresql://harness:SENHA@127.0.0.1:5432/harness_memory'
$env:HARNESS_LITELLM_URL='http://127.0.0.1:4000'
$env:HARNESS_RERANK_URL='http://127.0.0.1:8080'
$env:LITELLM_MASTER_KEY='sua-chave-local'
python -m core_lib.cli memory-index .
```

`recall(query, kind="auto", k=5)` manté o contrato anterior. No caminho semântico,
recupera top-50 no pgvector e reranqueia top-k no BGE. Falha no gateway, banco ou
reranker produz resposta degradada e fallback automático.

## Linux (perfil local, Ollama no host)

Testado em Ubuntu com Docker 29 (snap) e Compose v5, sem Docker Desktop e sem sudo.

```bash
cd engine && python3 -m venv .venv && .venv/bin/pip install -e ".[dev,mcp,memory]"
ollama pull llama3.2:3b && ollama pull qwen2.5:14b
# Em stack/.env, use o bloco "LINUX + PERFIL LOCAL" de stack/.env.example.
.venv/bin/harness --project .. doctor
.venv/bin/harness --project .. plan && .venv/bin/harness --project .. apply --auto-approve
```

- **Ollama fora do alcance dos contêineres:** com ufw em DROP e Ollama em 127.0.0.1, o
  `host.docker.internal` não funciona. `stack/docker-compose.linux-local.yml` põe o LiteLLM na
  rede do host (escutando só em 127.0.0.1:4000). Ligue com
  `HARNESS_COMPOSE_OVERRIDES=engine/stack/docker-compose.linux-local.yml`; o `doctor` confere o arquivo.
  Alternativa com sudo: liberar a porta 11434 para 172.16.0.0/12 no ufw e `OLLAMA_HOST=0.0.0.0`.
- **Embeddings locais:** `COMPOSE_PROFILES=local` sobe o TEI (BAAI/bge-m3, 127.0.0.1:8081,
  dimensão 1024). Use `HARNESS_EMBED_DIM=1024`; trocar o modelo exige reindexar.
- **Docker via snap:** não monta pastas ocultas do home; mantenha o projeto fora delas.
- **Modelos novos do Ollama** (ex.: gemma3:12b) podem exigir Ollama mais recente (erro 412 no pull).

## Comandos

- `harness init`: cria projeto completo, incluindo stack e Memory MCP.
- `harness doctor`: verifica Docker, Compose, segredos, arquivos, portas e disco.
- `harness validate | plan | apply | status | drift`: ciclo IaC.
- `harness destroy ID`: para o serviço sem remover volumes persistentes.
- `harness tasks new | list | show | approve | cancel | import-fila`: quadro de tarefas em `ledger/`.
- `harness dispatch once | run`: despachante sem modelo (teto por cartão, aprovação, dado privado só
  local). Executores: `claude-code` (`claude -p`, assinatura), `codex` e `script`
  (`ledger/scripts-permitidos.yaml`). Agenda cron em `ledger/agenda.yaml` (extra `dispatch`).
  Migração do FILA.md: `docs/MIGRAR-FILA.md`.
- `harness keys list | info NOME | create [NOME...]`: chaves do gateway por cliente, com teto de gasto
  (ver `docs/PERFIS-PROVEDOR.md`).

## Testes

```powershell
python -m pytest -q -m "not integration"
$env:HARNESS_RUN_INTEGRATION='1'
python -m pytest -q -m integration
```

A suíte integrada usa a API OpenAI e pode gerar custo. Requer Docker Desktop iniciado e
`stack/.env` preenchido.

## Troubleshooting

- `docker-engine FAIL`: abra o Docker Desktop e aguarde `docker version` mostrar Server.
- `segredos FAIL`: compare `stack/.env` com `.env.example`; valores nunca entram no state.
- porta `WARN`: aceitável se o serviço correspondente já estiver ativo e saudável.
- TEI demora: o primeiro download do BGE fica persistido no volume `tei_cache`.
- Inspeção: `docker compose -f stack/docker-compose.yml --env-file stack/.env ps`.
