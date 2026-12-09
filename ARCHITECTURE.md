# Arquitetura do HarnOS

A documentação arquitetural foi reorganizada para separar conceito e operação:

- [O que é o HarnOS](docs/01-O-QUE-E-O-HARNESS.md)
- [Como usar no Windows](docs/02-COMO-USAR.md)
- [Índice de diagramas](diagrams/README.md)

## Visão rápida

O `components.yaml` descreve o ambiente. A CLI `harness` executa o ciclo
`doctor → validate → plan → apply → status`, gerenciando serviços Docker Compose e
preservando seus volumes no `destroy`.

O runtime local reúne LiteLLM, pgvector, TEI/BGE e Langfuse v4. A memória oferece três
caminhos: AST estrutural, busca semântica com rerank e vault Markdown. Se um serviço
semântico falhar, o contrato `recall` continua respondendo por fallback determinístico.

![Arquitetura completa](diagrams/arquitetura-completa.svg)

## Agentes e orquestração (fases 2 a 6)

O gateway passou a ter apelidos por função (`fast`, `triage`, `smart`, `judge`, `long`, `batch`,
`embed`), uma chave virtual por cliente com teto de gasto (`harness keys`) e a tag `privado`, que só
alcança modelo local. O trabalho vira cartão no quadro (`task-ledger`, pasta `ledger/`), e um
despachante sem modelo (`dispatcher`) acorda Claude Code, Codex ou um script permitido só quando há
cartão, aplica o teto e segura o que precisa de aprovação. As peças seguintes já estão no
`components.yaml`, **desligadas**: o tipo de recurso `agent` renderiza agentes em contêiner no perfil
`agentes` (sem soquete do Docker, sem montar o home, saída pelo `egress-proxy`), mais
`agent-frontdoor`, `agent-worker`, `agent-coders`, `actuators`, `skills-registry`, `memory-curator`,
`local-models` e `egress-proxy`; o `sandbox` passou a ter Docker local como padrão. Faltam: **fase 4**,
porta de entrada por mensagem (depende do número de WhatsApp dedicado); **fase 5**, publicação pelos
`actuators` sempre com aprovação no quadro; **fase 6**, Hermes como agente residente, curadoria da
memória e roteamento automático entre modelos.
