# Descoberta de UX orientada a capacidades

Este diretório contém a especificação de descoberta para simplificar a experiência do HarnOS. Ele não altera a interface de produção. Seu papel é registrar problemas observados, hipóteses, requisitos, decisões, instrumentos de pesquisa e protótipos antes do redesenho.

## Objetivo do produto

Permitir que um desenvolvedor local escolha um resultado — por exemplo, **Segundo cérebro**, **Gerenciador de contexto** ou **Busca semântica** — e chegue a três marcos sem precisar compreender previamente a arquitetura interna:

1. módulos necessários saudáveis;
2. primeira consulta à memória concluída;
3. cliente de IA conectado ao Harness.

## Estado dos artefatos

| Artefato | Uso | Estado |
|---|---|---|
| [01-current-state-audit.md](01-current-state-audit.md) | Diagnóstico das jornadas atuais | Auditado no produto; métricas de tempo ainda estimadas |
| [02-user-research-kit.md](02-user-research-kit.md) | Recrutamento, roteiro e medição de 8–12 sessões | Pronto para execução |
| [03-personas-jtbd.md](03-personas-jtbd.md) | Personas e Jobs-to-be-Done | Hipóteses provisórias |
| [04-product-benchmark.md](04-product-benchmark.md) | Padrões de produtos comparáveis | Pesquisa documental concluída |
| [05-capability-catalog.yaml](05-capability-catalog.yaml) | Catálogo funcional + `provider_profiles` (managed/hybrid/local-offline) | Provisório; YAML validado |
| [06-functional-requirements.md](06-functional-requirements.md) | Requisitos funcionais priorizados | Baseline para validação |
| [07-non-functional-requirements.md](07-non-functional-requirements.md) | Metas mensuráveis | Metas iniciais |
| [08-journeys-and-information-architecture.md](08-journeys-and-information-architecture.md) | Jornada proposta e arquitetura de informação | Hipótese de solução |
| [09-cli-ui-parity.md](09-cli-ui-parity.md) | Contrato equivalente entre CLI e painel | Proposta técnica |
| [10-prototype-spec.md](10-prototype-spec.md) | Protótipos e roteiro de validação | Pronto para teste |
| [prototype.html](prototype.html) | Protótipo clicável das telas A–F (com seletor de perfil) | Construído; verificado headless; pronto para sessões |
| [11-prioritized-backlog.md](11-prioritized-backlog.md) | Backlog por impacto e esforço | Priorização provisória |
| [12-decisions-and-evidence.md](12-decisions-and-evidence.md) | Decisões, evidências e lacunas | Registro vivo |
| [research/session-notes-template.md](research/session-notes-template.md) | Ficha de uma sessão moderada | Pronto para uso |
| [research/task-scorecard.csv](research/task-scorecard.csv) | Base de métricas por participante e tarefa | Pronto para preenchimento |

## Convenção de evidência

- **Observado:** confirmado diretamente no painel, CLI, código ou documentação atual.
- **Documental:** sustentado por documentação oficial de produto comparável.
- **Hipótese:** plausível, mas precisa ser testado com participantes.
- **Validado:** atingiu o critério definido em pesquisa com usuários.

Nenhuma persona, meta ou preferência marcada como hipótese deve ser tratada como descoberta concluída. A fase só termina após os quatro fluxos críticos atingirem os critérios de usabilidade: criar projeto, habilitar Segundo cérebro, realizar a primeira consulta e conectar um cliente.

