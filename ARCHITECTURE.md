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
