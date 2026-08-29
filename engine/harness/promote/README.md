# Fase 5 — promoção a IaC madura (condicional)

**Gatilho:** muitos projetos/ambientes/equipes usando o mesmo harness (locking, histórico
de state e múltiplos ambientes passam a valer o custo). Antes disso, o motor v1 basta.

## Princípio
O `components.yaml` continua sendo a **interface**. O que muda é o **backend**: em vez do
motor v1 (state.json próprio), um provider Pulumi/OpenTofu passa a executar, herdando
plan/apply/state/drift/locking maduros.

## Opção A — Pulumi (recomendada se o time gosta de código)
`pulumi_program.py` já traz:
- `plan_resources(project)` — mapeia o `components.yaml` para a lista de recursos
  (testado offline, sem Pulumi).
- Um `dynamic provider` esqueleto cujo create/update/delete **reusa os mesmos providers**
  do motor (`harness.providers`). Ou seja, não se reescreve a lógica — só se troca o
  executor.

Rodar (quando promover):
```bash
pip install pulumi
pulumi stack init dev
pulumi up          # usa program(project=".")
```

## Opção B — OpenTofu/Terraform provider
Escrever um provider em Go que exponha os mesmos tipos de recurso
(`instruction_file`, `mcp_server`, `client_binding`, `service`, ...). Mais trabalho,
mas integra com o ecossistema Terraform (state remoto, locking, planos revisáveis em PR).

## Migração sem big-bang
1. Manter o `components.yaml` intacto.
2. Rodar Pulumi/OpenTofu em paralelo lendo o mesmo arquivo.
3. Migrar o state (importar recursos existentes).
4. Aposentar o `state.json` do motor v1 quando a paridade estiver provada.
