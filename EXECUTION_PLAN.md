# Plano de execução (refinado — em torno do harness-IaC)

A entrega agora gira em torno da ferramenta `harness` (plan/apply). Cada fase entrega:
(a) um pedaço do **motor** e (b) os **módulos** (tipos de recurso) que ele passa a saber
aplicar. Depois de cada fase, o harness inteiro é reproduzível por `harness apply`.

Referências: `iac/ADR-001-harness-iac.md`, `iac/SPEC-harness-iac.md`, `components.yaml`.

Regra de sequência: **motor fino primeiro (v0), módulos depois, promoção a provider só se a
escala pedir.** Não construir engine de diff/state próprio além do necessário.

---

## Fase 0 — Fundação portátil + motor v0
**Objetivo:** o mesmo "hello world" abre e roda nos 4 clientes, aplicado pelo `harness`.
- [ ] Repo com `components.yaml` + `core-lib` (Python) com 1 função real.
- [ ] Módulos mínimos: `instruction_file` (AGENTS.md + adaptadores), `mcp_server`
      (FastMCP), `client_binding` (os 4 clientes), `tools-cli`.
- [ ] Motor **v0**: `harness validate | plan | apply` lendo `components.yaml`, resolvendo o
      DAG `provides/consumes`, escrevendo arquivos e config MCP por cliente. Ainda **sem
      state** (apply idempotente por reescrita).
- **Componentes:** instructions, tools-mcp, tools-cli, core-lib, config-propagation.
- **Pronto quando:** `harness apply` num repo limpo faz a mesma tarefa rodar em Claude Code,
  Codex, Cursor e OpenCode.

## Fase 1 — State, drift e o cinturão de confiabilidade
**Objetivo:** apply idempotente de verdade + enxergar custo/qualidade.
- [ ] Motor **v1**: `state.json`, `config_hash`, `harness status | drift`, `destroy`.
- [ ] Contrato de provider formalizado (render/read/diff/apply/healthcheck/destroy).
- [ ] Módulo `service`: subir **LiteLLM** (gateway) e **Langfuse** (observabilidade) com
      healthcheck; toda chamada de LLM passa a ir pelo gateway.
- **Adiciona:** model-gateway, observability.
- **Pronto quando:** `harness plan` mostra drift real (ex.: `.cursor/mcp.json` editado na
  mão) e trocar modelo/observar custo é config, não código.

## Fase 2 — Módulos de memória barata (estrutural + wiki)
**Objetivo:** memória de maior retorno/token antes do RAG, aplicada como módulos.
- [ ] Módulo `mcp_server` para a fachada **memory-mcp** com interpolação `${id.output}`
      resolvendo as ligações.
- [ ] **Graphify** (estrutural) e **Obsidian + Hermes** (wiki) como componentes geridos.
- **Adiciona:** memory-mcp, mem-structural, mem-wiki.
- **Pronto quando:** perguntas estruturais e de decisão são respondidas sem RAG, e ligar/
  desligar cada caminho é `enabled:` + `apply`.

## Fase 3 — Módulo de memória semântica (RAG com rerank)
**Objetivo:** busca fuzzy quando o estrutural não basta.
- [ ] Módulos `service` (Vector DB) + `embeddings` (via gateway) + `reranker`.
- [ ] Roteamento no memory-mcp: estrutural→Graphify, semântico→VectorDB, humano→Obsidian.
- **Adiciona:** mem-semantic, embeddings, reranker.
- **Pronto quando:** o roteador escolhe o caminho certo e o token/consulta cai vs RAG puro.

## Fase 4 — Escala, segurança e distribuição
**Objetivo:** governança quando crescer, e o harness como produto interno.
- [ ] Módulos (ligar sob demanda): `mcp-registry` (Composio/Smithery), `sandbox` (E2B),
      `guardrails`.
- [ ] Empacotar o tronco + módulos como **plugin/marketplace** interno (git = fonte da verdade).
- [ ] Onboarding de projeto novo = `harness apply` a partir de um template.
- **Adiciona:** mcp-registry, sandbox, guardrails.
- **Pronto quando:** equipe nova instala o marketplace e roda `harness apply` para receber
  o harness padronizado.

## Fase 5 — Promoção a IaC madura (condicional)
**Gatilho:** muitos projetos/ambientes/equipes usando o mesmo harness.
- [ ] Avaliar migrar o motor v1 para **provider OpenTofu/Terraform** (herda plan/apply/state/
      drift) ou pacote **Pulumi** (recursos na linguagem do núcleo).
- [ ] Manter `components.yaml` como interface; o provider vira o backend.
- **Pronto quando:** o mesmo spec aplica em múltiplos ambientes com locking e histórico de state.

---

## Como adicionar/desativar um componente (fluxo operacional)
1. Edite `components.yaml` (`enabled`, ou novo bloco com `type` + `module`).
2. `harness validate` — confere grafo e schema.
3. `harness plan` — veja o diff e o `disable_impact`.
4. `harness apply` — aplica; healthchecks confirmam.
5. Se `observability.enabled`, valide no Langfuse que nada regrediu.

## Métricas de sucesso
- **Interop:** clientes onde o projeto roda sem alteração (meta 4/4).
- **Reprodutibilidade:** `harness apply` em repo limpo → harness idêntico (drift zero).
- **Token:** tokens/consulta antes/depois de Graphify + gateway (queda forte no estrutural).
- **Reuso:** nº de projetos aplicando o mesmo spec/plugin.
- **Confiabilidade:** cobertura de eval + regressões pegas pelo Langfuse + drift detectado.

## Decisões que ainda travam fases (ver EXPLORATION_AND_DECISIONS.md)
- E1 linguagem do núcleo, E2 vector DB, E3 reranker, E4 memory managed×próprio,
  E6 hospedagem MCP local×remoto — fechar antes da Fase 1/3 correspondente.
