# ADR-001 — Harness como IaC (Terraform-para-harness)

- **Status:** aceito (proposta de implementação)
- **Data:** 2026-08-01
- **Contexto do projeto:** harness portátil (ver `../ARCHITECTURE.md`)

## Contexto

O harness já tem um estado desejado declarativo (`../components.yaml`) com um grafo de
dependências implícito (`provides`/`consumes`) e um interruptor por peça (`enabled`).
Falta o motor que transforma esse arquivo em realidade: escrever o `AGENTS.md`, gerar a
config MCP de **cada** cliente (que tem formato diferente), subir/registrar serviços
(LiteLLM, Langfuse, Vector DB, MCP servers) e detectar quando algo saiu do lugar.

Hoje isso seria feito à mão, cliente por cliente — frágil e não reprodutível entre projetos.

## Decisão

Adotar um modelo **Infraestrutura-como-Código** para o harness: os componentes e suas
integrações são declarados como recursos/módulos; uma ferramenta faz `validate → plan →
apply → destroy` sobre eles, mantém **state** e detecta **drift**.

O `components.yaml` é o "HCL" do harness. A ferramenta é um reconciliador fino sobre ele.

## Por que IaC encaixa aqui

- **O grafo já existe.** `provides`/`consumes` é o DAG que o planner precisa.
- **O problema de integração é padrão-provider.** Cada cliente configura MCP num arquivo
  próprio; um "provider por cliente" renderiza a config a partir de uma definição abstrata.
- **Drift + state** resolvem o pior do harness multi-cliente: config editada na mão,
  servidor caído, peça meio-instalada.
- **Reprodutibilidade** entre projetos = objetivo de reuso do harness.

## Fronteira crítica: provisionamento × runtime

A ferramenta **provisiona estado estático** e garante que os serviços estejam **de pé e
saudáveis**. Ela **não** executa o loop do agente nem roteia consultas de memória em
request-time.

| Dentro do IaC (provisionar) | Fora do IaC (runtime) |
|---|---|
| Escrever `AGENTS.md` e adaptadores | O agente raciocinando dentro do cliente |
| Gerar config MCP por cliente | O cliente chamando uma tool MCP |
| Subir LiteLLM/Langfuse/Vector DB e checar saúde | O roteamento estrutural×semântico×wiki |
| Registrar servidores no registry | A inferência em si |

Misturar as duas coisas faz a ferramenta brigar com o próprio propósito. A linha é dura.

## Escopo e posicionamento

É uma ferramenta de **AgentOps / harness-IaC**, **não** um MLOps genérico. MLOps clássico
(treino, feature store, model registry, serving) é outro mercado, lotado (ZenML/Kubeflow/
Flyte). O nicho aqui — fiar o mesmo harness across Claude Code/Codex/Cursor/OpenCode + MCP,
de forma portátil e declarativa — está desocupado (os Terraform de Bedrock/Azure AI/Vertex
são vendor-locked e centrados em nuvem). O foco estreito é a vantagem.

## Caminho de build (não reinventar o motor)

- **v0 — applier próprio, fino (Python):** `plan/apply` sobre `components.yaml`. Rápido,
  entrega ~80% do valor, cai na Fase 0/1 do plano de execução.
- **v1 — provider abstraído + state + drift:** formaliza o contrato de provider por cliente
  e por tipo de recurso; adiciona state file e detecção de drift.
- **v2 — promover a IaC madura (se a escala pedir):** um provider **OpenTofu/Terraform**
  (herda plan/apply/state/drift prontos) ou pacote **Pulumi** (recursos na linguagem do
  núcleo). Construir engine próprio só se nenhum servir.

## Consequências

**Positivas:** ligar/desligar/trocar peça vira `apply` idempotente; onboarding de projeto
novo é `apply`; drift visível; reuso entre projetos real.

**Negativas / custos herdados:** complexidade de state (locking, drift), tratamento de
segredos, e risco de over-engineering para times pequenos (por isso v0 antes de v2).

## Alternativas consideradas
- **Fazer tudo à mão / `add-mcp`:** ok para 1 projeto, não escala nem detecta drift.
- **Motor de diff próprio desde já:** reinventa a parte mais difícil e menos valiosa.
- **Posicionar como MLOps genérico:** desfoca e entra em mercado errado. Recusado.
