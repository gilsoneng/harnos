# Pontos de exploração e decisão

## Decisões tomadas

| # | Decisão | Por quê | Alternativa recusada |
|---|---|---|---|
| D1 | Harness **pega carona** nos clientes existentes, não é agente próprio | Objetivo é abrir o mesmo projeto em 4 clientes | Construir loop próprio (LangGraph/CrewAI) = virar 5º cliente |
| D2 | **MCP** como interface de ferramentas | Único padrão que os 4 clientes falam | Function calling nativo (amarra ao fornecedor) |
| D3 | **AGENTS.md** como instrução única | Padrão aberto lido pelos 4 | Manter CLAUDE.md/.cursorrules separados |
| D4 | Lógica na **lib central**; MCP e CLI são cascas | Uma verdade, dois plugues | Duplicar lógica em skill por cliente |
| D5 | **LiteLLM** como gateway | Self-host, 1 API, cache/roteamento | OpenRouter (SaaS, menos controle) |
| D6 | Memória em **3 caminhos** (estrutural/semântico/wiki) | Rotear certo corta token | Mandar tudo pro RAG |
| D7 | **Graphify** para estrutural | Determinístico, sem embeddings, ~token baixo | RAG para código |
| D8 | Skills/subagentes = **camada opcional removível** | Não atravessam clientes | Depender delas no núcleo |

## Questões em aberto (decidir antes/na execução)

- **E1 — Linguagem do núcleo:** Python (adoção MCP dominante, mais libs de dado) vs
  TypeScript (Mastra/Vercel, se o time for mais web). *Recomendação: Python.*
- **E2 — Vector DB:** pgvector (se já há Postgres) vs Qdrant (dedicado, filtros) vs
  LanceDB (agent memory, on-disk). *Decidir por infra existente.*
- **E3 — Reranker:** BGE self-host (custo zero, precisa GPU) vs Cohere/Voyage (API, custo
  por chamada). *Depende de ter GPU e do volume.*
- **E4 — Memory managed vs próprio:** Mem0 (arranca rápido) vs fachada própria de
  Memory MCP (controle, sem lock-in). *Recomendação: fachada própria fina.*
- **E5 — Registry MCP:** quando ligar Composio/Smithery? *Gatilho: > ~10 servidores MCP
  ou > 3 equipes usando.*
- **E6 — Hospedagem:** servidores MCP locais (stdio, por repo) vs remotos (HTTP,
  corporativos compartilhados). Provável mistura.
- **E7 — Prompt caching:** é específico de fornecedor (fere interop) — usar só via gateway
  onde possível, nunca como dependência.
- **E8 — Governança de segredos:** onde ficam as credenciais dos MCPs corporativos.

## Sinais para reavaliar a arquitetura
- Se o time precisar de execução durável (retry/retomada em produção): considerar
  Temporal/Prefect envolvendo as partes determinísticas.
- Se surgir necessidade de um produto autônomo (não dentro de um cliente): aí sim
  LangGraph/Mastra viram opção — como cliente extra pendurado no mesmo contrato portátil.
