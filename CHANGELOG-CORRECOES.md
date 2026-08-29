# Correções aplicadas — Fases 0 e 1

Data: 2026-08-08. Base: PLANO-DE-CORRECAO-E-MELHORIA.md.
Estado: **38 testes offline verdes, `ruff check` limpo, `docker compose config` válido.**

## Fase 0 — Estabilizar
- **A1 — CI real.** `.github/workflows/ci.yml`: instala `[dev,mcp,memory,ui]` (antes só `dev,mcp`),
  roda `pytest -q -m "not integration"`, adiciona passo `ruff check`, e um job `integration`
  opt-in (workflow_dispatch) que valida o compose e roda a suíte real com `OPENAI_API_KEY`.
- **A2 — apply resiliente a falha parcial.** `engine.py::reconcile` grava o state em `finally`,
  preservando os recursos já aplicados e carregando o state anterior dos não processados; o
  recurso que falha é registrado com `health: failed` + `error` antes de reerguer a exceção.
- **A3 — state resiliente.** `state.py`: escrita atômica (tmp + rename) e leitura protegida —
  state corrompido é movido para `state.json.corrupt` e o motor recomeça em vez de abortar.
- **M5 — lint.** `ruff` adicionado (config em `pyproject.toml`, passo no CI); imports mortos
  removidos de `ui/service.py`; config órfã de pytest (`asyncio_default_fixture_loop_scope`)
  removida (nenhum teste usa pytest-asyncio).
- **H1 — higiene.** `.gitignore` passa a ignorar `**/node_modules/` e `*.tsbuildinfo`.
  (Falta apenas `git init` — operação local sua.)

## Fase 1 — Fechar contratos
- **M1 — CLI alinhada à SPEC.** `plan`/`status`/`drift` ganham `--json` (saída estruturada,
  destrava UI e automação); `plan`/`apply` ganham `--target <id>` (aplica o componente e o
  fecho das suas dependências, como o `-target` do Terraform — via `graph.closure`).
- **M2 — sem efeito colateral frágil.** A coleta de servidores MCP em `mcp_server.desired`
  virou idempotente (dedupe por id): chamadas repetidas/fora de ordem não duplicam mais
  servidores na config de cliente.
- **M3 — doctor mais rígido.** Valida formato dos segredos sensíveis
  (`LANGFUSE_ENCRYPTION_KEY` = 64 hex; `LANGFUSE_SALT`/`NEXTAUTH_SECRET` com tamanho mínimo)
  no preflight, em vez de só checar presença.

## Revisado e descartado
- **M4 (modelos LiteLLM).** Falso alarme: `gpt-5.6-sol`, `gpt-5-mini` e
  `text-embedding-3-small` são identificadores OpenAI válidos e vigentes (verificado). Sem mudança.

## Ainda pendente (precisa de você)
- **A4 / Fase 2 (live).** Subir o stack real (LiteLLM/pgvector/BGE/Langfuse) com
  `OPENAI_API_KEY` e rodar `HARNESS_RUN_INTEGRATION=1 pytest -m integration`. O `config` do
  compose já foi validado offline; falta a execução com chave real.
- **Fase 3 (escala).** Locking de state, bindings de escopo global (`~/.claude`), plugin/marketplace.
