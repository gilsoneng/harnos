# HarnOS — ambiente local portátil

## Comece aqui

- [O que é o Harness](docs/01-O-QUE-E-O-HARNESS.md)
- [Como usar no Windows](docs/02-COMO-USAR.md)
- [Diagramas da arquitetura](diagrams/README.md)
- [Levantamento de UX orientado a capacidades](docs/ux-discovery/README.md)

Execute os comandos de operação na raiz deste repositório. Entre em `engine` apenas
para instalar a CLI ou rodar testes.

## Painel visual

Depois de instalar o extra `ui`, abra o controle local com:

```powershell
harness --project . ui
```

Ele abre em `http://127.0.0.1:8765` e concentra saúde, plano/aplicação, topologia,
configuração, memória, logs e observabilidade. A visão geral organiza a operação em blocos,
mostra módulos ativos, habilitados, inoperáveis e inativos, explica cada item pelo botão `i`
e oferece tour e demonstração isolada. Veja os detalhes em `engine/README.md`.

## Benchmarks

Na página **Benchmarks**, crie suites YAML em `benchmarks/`, cadastre modelos e seus preços,
combine variantes com perfis de componentes e execute comparações com limites de custo, tokens,
chamadas e tempo. Resultados, métricas, relatórios e artefatos ficam localmente em
`.harness/benchmarks/`; nenhuma execução lógica altera o spec ou os containers do projeto.

## Integração local 0.2

O stack em `engine/stack/` entrega LiteLLM, pgvector, BGE/TEI e Langfuse v4. No
Windows, copie `.env.example` para `.env`, selecione `openai` ou `foundry` e preencha
os segredos, inicie o Docker Desktop e rode `harness --project . doctor` antes de `apply`. Os detalhes operacionais
estão em `engine/README.md`.

Arquitetura de uma camada de orquestração (harness) **reutilizável entre projetos**,
**escalável na empresa**, com foco em **redução de tokens** e **interoperabilidade entre
clientes agênticos** (Claude Code, Codex, Cursor, OpenCode).

## O que tem aqui

| Arquivo | Para quê |
|---|---|
| `docs/01-O-QUE-E-O-HARNESS.md` | Explicação da arquitetura, componentes e fluxos. |
| `docs/02-COMO-USAR.md` | Guia operacional completo para Windows. |
| `ARCHITECTURE.md` | Visão rápida e ponte para a documentação atual. |
| `components.yaml` | **O "loop" de componentes.** Registro onde cada peça é ligada/desligada (`enabled: true/false`). É aqui que você adiciona ou desativa um componente. |
| `EXPLORATION_AND_DECISIONS.md` | Pontos de exploração, decisões tomadas, alternativas e questões em aberto. |
| `HANDOFF.md` | Documento de passagem para quem vai construir. |
| `EXECUTION_PLAN.md` | Plano de execução por fases (em torno do harness-IaC). |
| `iac/ADR-001-harness-iac.md` | Decisão de tratar o harness como IaC (Terraform-para-harness). |
| `iac/SPEC-harness-iac.md` | Especificação do `harness plan/apply`: recursos, state, provider por cliente, reconciliação. |
| `diagrams/` | Diagramas SVG da arquitetura, memória e fluxos de execução. |

## Como ligar / desligar um componente

Toda a modularidade vive em `components.yaml`. Cada componente declara:

- `enabled`: `true` (ativo no loop) ou `false` (desligado).
- `layer` / `role`: onde ele entra e o que faz.
- `tool` + `alternatives`: a ferramenta escolhida e os substitutos drop-in.
- `provides` / `consumes`: o contrato (o que expõe e o que precisa) — é isto que
  garante que ligar/desligar não quebre o resto.
- `disable_impact`: o que degrada se você colocar `enabled: false`.

**Para adicionar um componente:** copie um bloco existente da mesma camada, troque
`id`/`tool`, preencha `provides`/`consumes` compatíveis com os vizinhos, marque
`enabled: true`. Se o `provides` casa com o `consumes` de quem já existe, ele entra no
loop sem tocar em mais nada.

**Para desligar:** `enabled: false`. Leia o `disable_impact` para saber o que você perde.

O `components.yaml` é aplicado pela ferramenta `harness` (plan/apply) — ver `iac/`. O fluxo
operacional é: editar `components.yaml` → `harness validate` → `harness plan` → `harness apply`.

## Princípio que sustenta tudo

Nada essencial pode morar na camada opcional de um cliente (Skills do Claude, subagentes,
regras do Cursor). Todo valor real vive no **contrato portátil**, no **núcleo** e na
**memória** — que são idênticos nos quatro clientes. Isso é o que torna o harness portátil.
