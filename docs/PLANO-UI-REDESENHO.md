# Plano de implementação — Redesenho do painel (capacidade-primeiro)

**Data:** 2026-08-09 · **Objetivo:** implementar no painel real (`engine/ui` + `engine/harness/ui`) o desenho capacidade-primeiro que hoje existe só como protótipo (`docs/ux-discovery/prototype.html`). Base de desenho: docs 08 (jornada/IA), 09 (contratos CLI↔painel), 10 (telas A–F) e o catálogo `05-capability-catalog.yaml`.

## Status de execução (2026-08-09)

- **U0 — núcleo ENTREGUE e verificado offline:** `harness/capability.py` (CapabilityCatalog + IntentPlanner + ReadinessService + OnboardingCheckpoint), catálogo empacotado `harness/capabilities.yaml`, testes `tests/test_capability.py`, `pyproject` (package-data). Pure Python, sem tocar no `service.py`.
- **U0 — restante (wiring de endpoints):** ligar em `app.py`/`ControlPlane` — precisa de teste ao vivo (`harness ui`); é o próximo passo colaborativo.
- **U1/U2/U3 — pendentes:** exigem o loop escrever→validar-ao-vivo (build do Vite + backend rodando) e, no gate da U3, sessões com usuários reais. Não dá para "finalizar às cegas" daqui sem quebrar a regra de validar antes de commitar.

---

## Ponto de partida (o que já existe)

**Backend (`harness/ui/app.py` + `service.py`) já expõe**, sob `/api/v1/...`: `projects` (CRUD/activate/snapshot), `doctor`, `validate`, `plan`, `apply` (como **jobs** com **SSE** em `/jobs/{id}/events`), `components/{id}/{action}` + `enabled` + `logs`, `documents`, `settings`, `secrets/generate`, `memory/index`, `memory/recall`, `observability/*`, `topologies/*`, `routers/*`, `benchmark/*`, `templates/*`. Ou seja, a maquinaria de execução (preview, apply com progresso, memória, segredos, preflight) **já está pronta**.

**O que falta no backend:** uma camada **orientada a capacidade** — hoje a API é orientada a componente/serviço/topologia.

**Frontend (`engine/ui/src/main.tsx`, ~64KB monolítico + `style.css`):** é operações-primeiro. No redesenho ele **vira o "modo avançado"** (operações, topologias, YAML, observabilidade, benchmarks) — não é reescrito, é reposicionado. O "modo simples" (capacidade-primeiro) é novo.

**Tensão a resolver (D-008):** o próprio plano de descoberta proíbe implementação visual antes de validar os 4 fluxos críticos com sessões de usuário — que ainda não aconteceram. **Resolução adotada:** implementar o modo simples **atrás de flag**, mantendo o painel atual como default; validar em paralelo com o protótipo já pronto; só promover o simples a default após validação (ou decisão explícita de assumir o risco). Assim implementamos sem "shippar" um redesenho não-validado.

---

## Fases

### Fase U0 — Camada de capacidade/intenção (backend; sem UI visível; **offline-testável**)
Encaixa com a tarefa que já tínhamos de "congelar contratos".
- **CapabilityCatalog:** ler `05-capability-catalog.yaml` (capacidades + `provider_profiles`) e servir via `GET /api/v1/capabilities`.
- **IntentPlanner:** receber uma `CapabilityIntent` (doc 09) → resolver dependências transitivas dos componentes (reusa `graph.closure`/`topo_order`) → gerar `Plan` (reusa `engine.plan`). Expor em `POST /api/v1/projects/{id}/capabilities/plan` (preview, sem mutação).
- **Aplicar capacidade:** `POST .../capabilities/apply` → reusa o pipeline de **jobs + SSE** já existente (nada novo de execução).
- **ReadinessService:** teste **funcional** por capacidade (campo `readiness_test` do catálogo), não só healthcheck — `POST .../capabilities/{id}/test`. Inclui o "modo avião" do perfil local.
- **OnboardingCheckpoint:** persistir progresso (`stage`, `completedSteps`, `pendingAction`) para retomar — `GET/POST .../onboarding`.
- **Contratos versionados** (`CapabilityIntent`/`ReadinessResult`/`OnboardingCheckpoint`) com schema explícito e compat N-1.
- **Pronto quando:** unit tests (offline) do catálogo, do planner (intent→plano correto) e do readiness passam; a API responde as capacidades e um preview coerente.

### Fase U1 — Onboarding capacidade-primeiro (frontend; **atrás de flag**)
Telas A–F do protótipo viradas em React, consumindo a API da U0. Default continua o painel atual; entra por `?simple=1` (ou toggle) até a validação.
- **A · Objetivo:** cards de capacidade (benefício + recurso/tempo + recomendação) — `GET /capabilities`.
- **B · Essenciais:** projeto detectado, provedor + credencial (**`secrets/generate` / validação sem expor**), pasta, cliente — e o **seletor "Como rodar" (managed/hybrid/local)** que já desenhamos, mapeando para os `provider_profiles`.
- **C · Preview:** plano agrupado por impacto (adicionar/alterar/iniciar/baixar/preservar/custo) — do `capabilities/plan`.
- **D · Preparação:** progresso por etapa via **SSE** (`/jobs/{id}/events`), com bloqueio (causa→impacto→ação) e **retomar** (checkpoint).
- **E · Pronto:** três marcos (saúde funcional + primeira consulta + cliente) via ReadinessService; exemplo vivo.
- **F · Adicionar depois:** mesmo fluxo, mostrando só o consumo incremental.
- Reusa integralmente: `memory/index`, `memory/recall`, `doctor`, `jobs`.

### Fase U2 — Modo avançado = painel atual, reposicionado
- A navegação nova (Início · Adicionar capacidade · Usar · Projeto · Atividade + **Avançado**) envolve o `main.tsx` atual como o ramo "Avançado" (operações, topologias, YAML, observabilidade, benchmarks). Sem reescrever a lógica existente — só reposicionar.
- Garantir que simples e avançado operam o **mesmo estado declarativo** (mesma intent/plan por baixo; nada exclusivo da UI).

### Fase U3 — Paridade, acessibilidade e corte do gate
- **Contract tests CLI↔painel** (doc 09): mesma intenção gera plano semanticamente idêntico nos dois.
- **Acessibilidade** WCAG 2.2 AA nas jornadas críticas, 100% por teclado, anúncios de estado/erro para leitor de tela (NFR-011/012/013).
- **Promover o modo simples a default** somente após (a) as sessões de usuário validarem os 4 fluxos (kit de pesquisa já pronto em `docs/ux-discovery/research/`), ou (b) sua decisão explícita de assumir o risco.

---

## O que dá para fazer aqui (na nuvem) vs. na sua máquina

- **Aqui, offline:** toda a Fase U0 (backend Python + unit tests), e escrever o código React da U1/U2 (o build com `npm`/Vite roda no container ou na sua máquina). Valido o backend com a suíte offline.
- **Na sua máquina:** subir o painel (`harness ui`) e exercitar os fluxos ao vivo contra o stack; rodar as sessões de usuário para o corte do gate (U3).

---

## Sequência sugerida e onde começar

```
U0 (backend capacidade) ─► U1 (telas A–F atrás de flag) ─► U2 (avançado = atual) ─► U3 (paridade+a11y+gate)
   offline-testável            precisa build front           reposicionamento         validação/decisão
```

**Começar pela Fase U0**: é independente de participante, testável offline, e destrava tanto o painel novo quanto o assistente da CLI (`harness init` interativo, FR-039) — os dois consomem a mesma camada de intenção. É o mesmo trabalho de "congelar contratos" que já estava no backlog.

---

## Riscos e mitigações
- **Não regredir o painel atual:** o modo simples entra atrás de flag; o avançado é o painel de hoje. Default inalterado até o gate.
- **`main.tsx` monolítico:** a U2 apenas o envolve; refatoração fica opcional e incremental.
- **Gate de validação (D-008):** respeitado por construção (flag + protótipo para validar em paralelo).

## Métricas de sucesso (herdadas dos NFR)
≤5 decisões antes de preparar · mediana ≤10 min até o primeiro valor · ≥80% de conclusão dos 4 fluxos sem ajuda · paridade CLI↔painel · WCAG 2.2 AA nas jornadas críticas · nenhum estado exclusivo da UI (tudo representável no `components.yaml`/config).
