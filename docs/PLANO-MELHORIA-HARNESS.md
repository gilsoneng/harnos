# Plano de melhoria do Harness — versão final (pronta para execução)

**Data:** 2026-08-09 · **Escopo:** motor IaC (`engine/harness`), providers, CLI, stack Docker (LiteLLM/pgvector/TEI-BGE/Langfuse). **Foco:** confiabilidade + arquitetura de modelos (provedor gerenciado, híbrido e local/offline). Sem pesquisa de UX — só engenharia.

---

## Status: Fase 2 CONCLUÍDA (2026-08-09)

Suíte de integração verde contra o stack real + Foundry (`pytest -m integration` = 2 passed). Provado:
- Stack sobe inteiro e saudável; doctor verde.
- `fast`/`smart` (gpt-5.6-terra) e embeddings (text-embedding-3-small, 1536d) respondem pelo Foundry.
- Memória ponta a ponta: indexar → recall → `via: pgvector+bge`; fallback gracioso para `pgvector` (`degraded`) com o reranker parado; apply idempotente (2º apply = noop).
- Observabilidade: chat pelo LiteLLM gera trace consultável no Langfuse v4.

Achados corrigidos na Fase 2 (documentados para não se repetir):
- **Embeddings do Foundry não passam pelo LiteLLM** — vão direto à rota `/models/embeddings` do recurso; logo, só o **chat** gera trace no Langfuse.
- **Langfuse v4 mudou a API pública**: `/api/public/traces` (antigo) → `/api/public/v2/*`.
- **Chaves do Langfuse**: o init headless recusou placeholders curtos; as chaves foram geradas pela UI e postas na `.env`.
- **Reranker (TEI CPU)** precisa de alguns minutos para aquecer o modelo; rodar a suíte só com ele `healthy`. Os testes de integração foram ajustados para refletir tudo isso.

Pendência pontual: `.github/workflows/ci.yml` ainda a commitar à mão. (O warning do `asyncio_default_fixture_loop_scope` já foi silenciado no `pyproject`.)

---

## Status: Frentes B e C — IMPLEMENTADAS (validação offline) (2026-08-09)

Implementado de forma **backward-compatible** (nada muda sem opt-in) e validado offline; pernas com Docker/rede marcadas para validar na máquina. Ver `docs/PERFIS-PROVEDOR.md`.

**Frente B — perfis de provedor + embeddings locais:**
- `start-litellm.sh` + `litellm.yaml`: upstream por-alias e provider `ollama`; default `foundry` byte-a-byte igual ao de antes (4 casos validados).
- `indexer.py` (template + demo): rota de embedding local (TEI/Ollama) e dimensão de vetor configurável (`HARNESS_EMBED_DIM`); default preservado.
- `docker-compose.yml`: serviço `embeddings` (TEI) atrás do profile `local` (não sobe no `up` normal); `docker compose config` válido.
- `.env.example`: perfis managed/hybrid/local documentados (comentados).
- **A validar na máquina:** Ollama vivo (hybrid/local), TEI de embeddings, e a medição local-vs-pago (H-010).

**Frente C — escala:**
- **Locking de state** (`state.py`/`engine.py`): lock atômico cross-platform em `apply`; stale-lock auto-removido; `HARNESS_NO_LOCK=1` desativa. Testado offline.
- **Bindings de escopo global** (`client_binding.py`): `~/.claude`, `~/.cursor`, etc., opt-in via `HARNESS_CLIENT_SCOPE`/`HARNESS_CLIENT_GLOBAL`. Testado offline. (Caminhos globais a conferir por cliente.)
- **Empacotamento:** `plugin.harness.yaml` anotado com os perfis; bundle de marketplace instalável fica como follow-up (precisa do tooling de plugin).
- Novos testes offline: `tests/test_scaling_and_profiles.py`.

**Rodar na máquina ao voltar:** `python -m pytest -q -m "not integration"` (deve continuar verde, incl. os novos testes) e a suíte de integração da Fase 2 (managed/Foundry) para confirmar que nada regrediu.

---

## 1. O que já está pronto (Fases 0–1, implementadas e testadas)

- **State resiliente:** escrita atômica (`tmp`+rename), gravação incremental por recurso em `try/finally`, recuperação de `state.json` corrompido (move p/ `.corrupt`).
- **Contratos da CLI:** flags `--json` (plan/status/drift) e `--target <id>` com fecho de dependências.
- **Doctor endurecido:** validação de formato dos segredos (`LANGFUSE_ENCRYPTION_KEY` 64 hex, etc.).
- **Idempotência de MCP:** `desired()` deduplica servidores antes de escrever config de cliente.
- **Qualidade:** `ruff` configurado + passo de lint; imports mortos removidos; `.gitignore` completo (`node_modules`, `*.tsbuildinfo`).
- **CI:** instala extras `[dev,mcp,memory,ui]`, roda lint + `pytest -m "not integration"`, job `integration` opt-in.
- Resultado verificado: **38 testes offline verdes, `ruff` limpo, `docker compose config` válido.**

**Pendência pontual:** `.github/workflows/ci.yml` precisa ser commitado à mão (o bridge bloqueia `.github/workflows/`).

---

## 2. Decisões travadas (seguir sem rediscutir)

| ID | Decisão |
|---|---|
| **P-1** | Provedor de modelos = **Microsoft Foundry** (família GPT-5.6). Roteamento por alias `fast` / `smart` / `embed`. Atribuição exata de modelo por alias é confirmada na Fase 2. |
| **P-2** | **Perfis de provedor** como camada ortogonal às capacidades: **managed** (default pago), **hybrid** (small model local via Ollama, resto no provedor), **local-offline** (tudo local, sem rede externa). |
| **P-3** | **Ollama** é opção de **modo avançado**; o default fácil permanece provedor pago + **TEI local** para embeddings/rerank. Não adiciona decisão ao caminho simples. |
| **P-4** | **Embeddings locais via TEI** substituem o embedding pago no perfil local; qualidade a ser medida antes de virar default recomendado. |
| **P-5** | **Assinaturas de cliente (Codex/Claude/Cursor) não são credenciais de backend** — é o cliente que consome o Harness na própria cota; o backend usa API key/local. |

---

## 3. Roadmap de execução

### Frente A — Fase 2: provar a integração real *(precisa da chave do Foundry + Docker)*
1. Subir o stack completo uma vez (LiteLLM, pgvector, TEI/BGE, Langfuse v4) e rodar a suíte `integration`.
2. **Fixar os identificadores de modelo** do Foundry por alias (`fast`/`smart`/`embed`) + smoke test que faz uma chamada mínima a cada alias.
3. Provar o caminho de memória fim-a-fim: indexar corpus → recall semântico com fonte → derrubar o reranker e confirmar fallback (`degraded`).
4. Confirmar traces chegando ao Langfuse.
5. Transformar isso num gate de CI opt-in reproduzível.

### Frente B — Perfis de provedor (managed / hybrid / local-offline)
1. Implementar o roteamento por perfil no gateway: cada perfil remapeia `fast`/`smart`/`embed` e a `network_policy`; o perfil **sobrescreve** os defaults, não coexiste com managed.
2. Integrar o **runtime Ollama** como provider local (modo avançado, escolha livre de modelo).
3. Configurar o **TEI para servir embeddings locais** além do reranker.
4. **Medir embedding local (TEI/BGE/nomic) vs. `text-embedding-3-small`** em recall de fixture → decide se o local vira default recomendado.
5. Auditar onde `fast`/`smart`/`embed` são chamados internamente, para saber quanto do custo some indo local.

### Frente C — Fase 3: escala e distribuição
1. **Locking de state** contra `apply` concorrente.
2. Bindings de escopo **global por usuário** (`~/.claude`, `~/.cursor`) + decisão sobre `config-propagation`.
3. Empacotar tronco + módulos como **plugin/marketplace interno**.

---

## 4. Sequência sugerida

```
Frente B (auditoria + perfis + Ollama/TEI)  ──►  Frente A (Fase 2 com a chave)  ──►  Frente C (escala)
        independente da chave                     precisa Foundry + Docker            sob demanda
```

**Começar por aqui:** como a Fase 2 depende da chave do Foundry (ainda não acessível nesta sessão), o primeiro passo sem bloqueio é a **Frente B** — auditar as chamadas de modelo e implementar o roteamento por perfil. Quando a chave estiver disponível, roda-se a Frente A.

---

## 5. Métricas de sucesso

- **CI:** verde reproduzível num push limpo; regressão introduzida de propósito é pega.
- **Recuperação:** `apply` interrompido no meio → `plan` seguinte descreve o que falta sem recriar o que subiu.
- **Integração:** um comando único sobe o stack, prova memória (`via: pgvector+bge`), prova fallback (`degraded`) e trace no Langfuse.
- **Perfis:** managed, hybrid e local-offline sobem e roteiam corretamente; local-offline passa no teste "modo avião" (sem rede externa).
- **Custo:** perfil local roda com custo de token zero; embedding local medido vs. pago.

---

## 6. Itens fora do escopo de execução agora

- Descoberta/pesquisa de UX (personas, sessões, protótipo) — parada; artefatos ficam em `docs/ux-discovery/` como referência, não como trabalho ativo.
- Renomeação do projeto (HarnOS) — decidida à parte; aplicar só quando quiser, não bloqueia a execução.
