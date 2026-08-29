# Requisitos não funcionais

As metas são iniciais e devem ser recalibradas com a linha de base das sessões. Tempos de download de imagens e modelos são medidos separadamente.

| ID | Dimensão | Meta verificável | Método |
|---|---|---|---|
| NFR-001 | Primeiro valor | Projeto funcional em até 10 min de mediana, excluindo downloads | Teste moderado e telemetria local consentida |
| NFR-002 | Conclusão | ≥90% concluem onboarding sem editar YAML | 8–12 sessões; intervalo reportado |
| NFR-003 | Carga decisória | No máximo 5 decisões obrigatórias antes da preparação | Contagem do fluxo e sessões |
| NFR-004 | Aprendizagem | ≥80% concluem os quatro fluxos críticos sem ajuda | Scorecard de tarefas |
| NFR-005 | Feedback | Interação visual ≤200 ms; operação aceita/negada ≤1 s; progresso a cada ≤5 s | Testes de desempenho UI/API |
| NFR-006 | Continuidade | Fechar navegador não interrompe jobs; reabrir recupera estado em ≤5 s | E2E |
| NFR-007 | Idempotência | Segundo `apply` sem mudanças retorna `noop` e não recria serviço/volume | Integração Docker |
| NFR-008 | Retomada | Falha reinicia da última etapa idempotente, sem repetir ação concluída | Teste de falha injetada |
| NFR-009 | Segredos | Zero valor de segredo em API, logs, state, histórico, relatório ou telemetria | Testes de canário e busca automatizada |
| NFR-010 | Rede | UI e serviços locais restritos a `127.0.0.1` por padrão | Inspeção de bindings |
| NFR-011 | Acessibilidade | WCAG 2.2 AA nas jornadas críticas | axe + auditoria manual |
| NFR-012 | Teclado | 100% das ações críticas executáveis por teclado, com foco restaurado | E2E e teste manual |
| NFR-013 | Leitor de tela | Estado, progresso, erro e conclusão anunciados semanticamente | NVDA no Windows |
| NFR-014 | Compatibilidade | Windows 11 + versões suportadas do Docker Desktop e Compose | Matriz de integração documentada |
| NFR-015 | Degradação | Falha de serviço opcional não bloqueia capacidade que possui fallback | Teste por componente |
| NFR-016 | Clareza de erro | 100% dos erros críticos exibem causa, impacto e ação | Teste de conteúdo e API |
| NFR-017 | Consistência | CLI e painel com a mesma intenção geram plano semanticamente idêntico | Contract tests |
| NFR-018 | Arquivos declarativos | Toda ação simples é representável em `components.yaml`/config; revisão externa causa conflito | Testes de revisão |
| NFR-019 | Recursos | Cada preset informa faixa de CPU, RAM, disco e download antes de aplicar | Catálogo + medição em máquina de referência |
| NFR-020 | Privacidade | Conteúdo de projeto não sai da máquina, exceto chamadas do provedor explicitamente configurado | Teste de rede e documentação |
| NFR-021 | Observabilidade interna | Cada job registra etapas, duração, resultado e erro sanitizado | Teste de eventos/histórico |
| NFR-022 | Evolução | Schemas de capacidade, intenção e resultado são versionados e migram com compatibilidade N-1 | Testes de migração |
| NFR-023 | Robustez | Reinício abrupto não corrompe `.env`, YAML, state ou checkpoint | Teste de interrupção e escrita atômica |
| NFR-024 | Segurança de correção | Correção automática nunca remove volumes, amplia rede ou permissões sem confirmação reforçada | Testes negativos |
| NFR-025 | Qualidade percebida | Confiança média ≥4/5 e SEQ mediana ≥6/7 nos quatro fluxos críticos | Pesquisa moderada |

## Orçamentos de recursos provisórios

| Preset | CPU recomendada | RAM disponível | Disco inicial | Docker |
|---|---:|---:|---:|---|
| Essencial/contexto local | 2 cores | 2 GB | <1 GB | Não obrigatório |
| Busca semântica | 4 cores | 8 GB | 4–8 GB | Obrigatório no default pgvector/TEI |
| Segundo cérebro | 4 cores | 8–12 GB | 6–12 GB | Obrigatório para experiência completa |
| Stack com observabilidade | 6–8 cores | 12–16 GB | 12–20 GB | Obrigatório |

Essas faixas são hipóteses e não promessas. Devem ser medidas numa máquina Windows de referência, incluindo pico de inicialização, repouso, indexação e primeira carga do reranker.

## Portões de qualidade

1. Nenhuma implementação visual entra em release sem testes de teclado, segredos e retomada.
2. Uma capacidade não recebe o selo “Pronta” apenas por healthchecks; o teste funcional deve passar.
3. Métricas ausentes são mostradas como indisponíveis, nunca como zero.
4. Qualquer mudança de schema precisa de migração e contract test CLI/painel.
5. A jornada simples não pode exigir conhecimento de nome de container, porta interna ou variável de ambiente.

