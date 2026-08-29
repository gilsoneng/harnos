# Backlog priorizado

Este backlog registra candidatos decorrentes do levantamento. Ele não autoriza implementação antes da validação dos quatro fluxos críticos.

Escalas: impacto `1–5`; esforço `P/M/G`; confiança `baixa/média/alta`.

## P0 — concluir descoberta

| ID | Item | Impacto | Esforço | Confiança | Dependência | Saída |
|---|---|---:|---|---|---|---|
| UX-001 | Executar 8–12 sessões moderadas | 5 | G | alta | Kit de pesquisa | Evidências e scorecards |
| UX-002 | Medir linha de base das jornadas atuais | 5 | M | alta | Participantes | Tempos, erros e abandono reais |
| UX-003 | Validar vocabulário das capacidades | 5 | P | média | Sessões | Nomes e descrições escolhidos |
| UX-004 | Testar protótipo de primeiro acesso | 5 | M | alta | Protótipo | Fluxo revisado |
| UX-005 | Testar primeira consulta e conexão de cliente | 5 | M | alta | Protótipo | Critérios críticos aprovados |
| UX-006 | Medir recursos por preset no Windows | 4 | M | alta | Máquina de referência | Faixas publicáveis |
| UX-007 | Fechar schema de capacidade/intenção/readiness | 5 | M | média | UX-003/005 | Contrato técnico versionado |
| UX-008 | Atualizar matriz de evidências e requisitos | 4 | P | alta | UX-001–007 | Baseline aprovada |

## P1 — candidatos de fundação após validação

| ID | Item | Impacto | Esforço | Confiança | Dependência |
|---|---|---:|---|---|---|
| ENG-001 | Motor de intenção orientado a capacidades | 5 | G | média | UX-007 |
| ENG-002 | Agregador de readiness com testes funcionais | 5 | G | alta | Contratos dos módulos |
| ENG-003 | Checkpoints e retomada idempotente | 5 | G | média | Job engine |
| ENG-004 | Assistente CLI interativo e modo não interativo | 5 | G | média | ENG-001 |
| ENG-005 | Onboarding visual com progressão simples/avançado | 5 | G | média | UX validada + ENG-001 |
| ENG-006 | Configuração por capacidade com defaults | 5 | G | alta | Catálogo/schema |
| ENG-007 | Jornada indexar → consultar → confirmar fonte | 5 | M | alta | Memory service |
| ENG-008 | Integração assistida e teste de clientes | 5 | G | média | Client adapters |
| ENG-009 | Taxonomia de erros e remediações seguras | 5 | G | alta | Doctor/provider |
| ENG-010 | Importador projeto existente → capacidades | 4 | G | baixa | ENG-001 |

## P2 — clareza e evolução

| ID | Item | Impacto | Esforço | Confiança | Dependência |
|---|---|---:|---|---|---|
| UX-009 | Catálogo pesquisável por problema | 4 | M | média | Vocabulário validado |
| UX-010 | Tela consolidada “Pronto para usar” | 4 | M | alta | Readiness |
| ENG-011 | Estimador local de recursos/download | 3 | M | média | Medições |
| ENG-012 | Diagnóstico sanitizado exportável | 3 | M | alta | Redactor |
| ENG-013 | Contract tests de paridade CLI/painel | 4 | M | alta | Intent API |
| ENG-014 | Telemetria local de funil com opt-in | 3 | M | baixa | Modelo de privacidade |
| UX-011 | Ajuda contextual e glossário revisados | 3 | P | alta | Vocabulário validado |

## P3 — otimizações posteriores

| ID | Item | Impacto | Esforço | Confiança |
|---|---|---:|---|---|
| ENG-015 | Recomendações adaptativas por hardware | 3 | G | baixa |
| ENG-016 | Catálogo comunitário de capacidades | 3 | G | baixa |
| ENG-017 | Migração assistida entre presets | 3 | G | média |
| UX-012 | Personalização da página inicial por uso recente | 2 | M | baixa |

## Sequência de decisão

```mermaid
flowchart LR
    R["Pesquisa com usuários"] --> V["Validar linguagem e fluxo"]
    V --> C["Congelar contratos"]
    C --> E["Construir motor de intenção"]
    E --> U["Implementar CLI e painel"]
    U --> T["Teste longitudinal e rollout"]
```

## Critério de corte

Um item não entra em desenvolvimento se:

- resolver apenas nomenclatura técnica sem melhorar um Job-to-be-Done;
- adicionar decisão obrigatória sem evidência;
- criar estado exclusivo da interface e não representável pelo motor;
- esconder custo, persistência ou impacto relevante;
- depender de fluxo crítico que ainda não atingiu o critério de usabilidade.

