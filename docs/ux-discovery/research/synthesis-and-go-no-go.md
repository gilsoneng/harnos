# Síntese e go / no-go — descoberta do Harness

Preencher após as sessões. Consolida `session-scorecard.xlsx` e decide se a solução pode avançar para implementação. Convenção de evidência (README): observado / documental / hipótese / **validado**.

## 1. Resumo executivo

*(2–4 linhas: n de sessões, saturação atingida?, veredito preliminar.)*

## 2. Métricas agregadas (do scorecard)

| Métrica | Meta | Protótipo | Produto atual | Fonte |
|---|---|---:|---:|---|
| Mediana até primeiro valor (excl. downloads) | ≤ 10 min | | | NFR-001 |
| Conclusão de onboarding sem editar YAML | ≥ 90% | | | NFR-002 |
| Decisões obrigatórias antes de preparar | ≤ 5 | | | NFR-003 |
| Conclusão dos 4 fluxos críticos sem ajuda | ≥ 80% | | | NFR-004 |
| Confiança média (1–5) | ≥ 4 | | | NFR-025 |
| SEQ mediana (1–7) | ≥ 6 | | | NFR-025 |
| SUS média | referência | | | — |

Os 4 fluxos críticos: **criar projeto · habilitar Segundo cérebro · primeira consulta · conectar cliente.**

## 3. Ledger de hipóteses

| ID | Hipótese | Veredito | Evidência (sessões) | Ação |
|---|---|---|---|---|
| H-001 | "Segundo cérebro" é o melhor nome de entrada | | | |
| H-002 | Cliente escolhido antes da preparação | | | |
| H-003 | Cinco decisões bastam p/ Foundry e OpenAI | | | |
| H-004 | Recursos antes do preview não assustam | | | |
| H-005 | "Preparar" comunica melhor que "Aplicar" | | | |
| H-006 | Confiam em correção automática com preview | | | |
| H-007 | Três marcos aumentam certeza de prontidão | | | |
| H-008 | Modo avançado pode sair da navegação principal | | | |
| H-009 | Perfil local (Ollama) no avançado não atrapalha o iniciante | | | |
| H-010 | Embedding local (TEI) tem qualidade suficiente vs. pago | | | |

Veredito: **confirmada / refutada / inconclusiva**.

## 4. Validação das dores

| ID | Dor | Frequência observada | Severidade confirmada | Nota |
|---|---|---|---|---|
| P-01 | Não saber por onde começar | | | |
| P-02 | Não saber quais módulos escolher | | | |
| P-03 | Configuração extensa | | | |
| P-04 | Falta de certeza de prontidão | | | |
| P-05 | Docker/credencial sem recuperação simples | | | |
| P-06 | Primeira consulta não guiada | | | |
| P-07 | Integração de cliente exige conhecimento | | | |
| P-08 | Termos técnicos cedo demais | | | |
| P-09 | Interrupção faz perder contexto | | | |
| P-10 | CLI sem assistente equivalente | | | |

## 5. Vocabulário

*(Resultados de card sorting / nomeação: "Segundo cérebro", "Gerenciador de contexto", "Busca semântica", "Preparar" vs "Aplicar", "Microsoft Foundry" vs "Azure/OpenAI compatível". O que os usuários chamaram cada coisa.)*

## 6. Go / No-Go (portão de validação — doc 02)

| Critério | Atingido? | Evidência |
|---|---|---|
| ≥ 90% concluíram sem editar YAML | ☐ | |
| Mediana ≤ 10 min (sem downloads) | ☐ | |
| ≤ 5 decisões obrigatórias antes de preparar | ☐ | |
| 4 fluxos críticos ≥ 80% sem ajuda | ☐ | |
| Ninguém confundiu "configurado" com "executando" | ☐ | |
| Todo bloqueio crítico compreendido (causa/impacto/ação) | ☐ | |

**Decisão:** ☐ Avançar para implementação  ☐ Revisar fluxo e retestar (≥5 novos participantes)

## 7. Decisões a promover (provisória → fechada)

*(Ex.: D-002 entrada por capacidade, D-003 benefício antes da tecnologia, D-005 cinco decisões, D-010 paridade, D-012/013/014 perfis — promover só as sustentadas por padrão recorrente.)*

## 8. Mudanças de requisito e próximos passos

*(Requisitos alterados + justificativa; itens do backlog destravados para a fase de engenharia.)*
