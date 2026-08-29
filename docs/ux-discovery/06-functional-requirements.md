# Requisitos funcionais

## Convenções

- Prioridade: **Must**, **Should**, **Could**.
- Persona: **P1** desenvolvedor local, **P2** desenvolvedor avançado, **P3** mantenedor.
- Evidência inicial: `observado`, `benchmark` ou `hipótese`; a coluna deverá receber IDs de sessões após a pesquisa.

## Onboarding e intenção

| ID | Requisito e cenário | Persona | Prioridade | Critério de aceite | Dependências | Evidência |
|---|---|---|---|---|---|---|
| FR-001 | No primeiro acesso, perguntar “O que você quer adicionar ao projeto?” | P1 | Must | Antes de mostrar serviços, exibir capacidades com resultado, requisitos e recomendação | Catálogo | observado |
| FR-002 | Permitir criar ou importar projeto existente | P1 | Must | Detectar `components.yaml`; explicar o que será criado ou importado; não sobrescrever sem preview | Registro de projetos | observado |
| FR-003 | Oferecer onboarding guiado no painel e na CLI | P1 | Must | Ambos percorrem as mesmas decisões e produzem o mesmo plano | Motor de intenção | observado |
| FR-004 | Permitir retomar onboarding interrompido | P1 | Must | Reabrir no último checkpoint válido sem repetir mutações concluídas | Persistência de sessão | hipótese |
| FR-005 | Limitar decisões obrigatórias antes da preparação | P1 | Must | Projeto, capacidade, provedor/credencial, fonte e cliente; defaults cobrem o restante | Defaults | benchmark |
| FR-006 | Oferecer presets recomendados | P1 | Must | Segundo cérebro, Contexto e Busca semântica exibem componentes, consumo e resultado esperado | Catálogo | observado |
| FR-007 | Permitir combinar capacidades compatíveis | P2 | Should | Resolver união de dependências e alertar redundâncias/conflitos | Resolvedor | hipótese |
| FR-008 | Manter modo avançado sob expansão | P2 | Must | Tecnologia, portas, aliases, YAML e topologia ficam acessíveis sem bloquear o modo simples | IA | benchmark |

## Preparação e configuração

| ID | Requisito e cenário | Persona | Prioridade | Critério de aceite | Dependências | Evidência |
|---|---|---|---|---|---|---|
| FR-009 | Detectar Python, Docker Engine, Compose, portas, disco e recursos | P1 | Must | Exibir `pronto`, `atenção` ou `bloqueado`, com última verificação | Doctor estruturado | observado |
| FR-010 | Recomendar caminho sem Docker quando a capacidade permitir | P1 | Should | Contexto/estrutura local continuam disponíveis e a limitação é explícita | Perfis de capacidade | benchmark |
| FR-011 | Escolher OpenAI ou Microsoft Foundry em linguagem de produto | P1 | Must | Solicitar apenas dados que não podem ser inferidos e explicar onde encontrá-los | Schema de provider | observado |
| FR-012 | Validar credencial sem persistir ou ecoar seu valor | P1 | Must | Retornar somente `configurada`, `válida` e diagnóstico sanitizado | Secret service | observado |
| FR-013 | Gerar segredos de infraestrutura exclusivamente locais | P1 | Must | Preview lista nomes, nunca valores; escrita atômica no `.env` | Secret generator | hipótese |
| FR-014 | Agrupar configuração por capacidade | P1 | Must | Campos técnicos de serviços não aparecem no fluxo comum | Schema declarativo | observado |
| FR-015 | Mostrar preview antes de alterar arquivos ou serviços | P1 | Must | Preview inclui arquivos, serviços, downloads, portas, persistência e custos esperados | Plan engine | observado |
| FR-016 | Separar salvar intenção de aplicar | P1 | Must | Estado “alterações pendentes” e confirmação explícita antes da mutação | Plan/apply | observado |
| FR-017 | Instalar/preparar com progresso e etapas nomeadas por resultado | P1 | Must | Job continua sem navegador e publica progresso retomável | Jobs/SSE | hipótese |
| FR-018 | Reutilizar downloads e serviços existentes | P1 | Must | Segunda execução sem mudança não recria recursos e informa `sem alterações` | Reconciliador | observado |
| FR-019 | Estimar CPU, memória, disco, download e chamadas pagas | P1 | Should | Estimativa aparece antes da confirmação, com selo quando aproximada | Catálogo/runtime | hipótese |

## Verificação e primeiro valor

| ID | Requisito e cenário | Persona | Prioridade | Critério de aceite | Dependências | Evidência |
|---|---|---|---|---|---|---|
| FR-020 | Testar automaticamente cada capacidade ativada | P1 | Must | Resultado funcional, não só healthcheck, determina prontidão | Readiness contract | observado |
| FR-021 | Guiar a primeira indexação | P1 | Must | Selecionar pasta, explicar exclusões, indexar e apresentar arquivos/chunks/órfãos | Indexador | observado |
| FR-022 | Guiar a primeira consulta | P1 | Must | Sugerir pergunta baseada no corpus, mostrar fonte, backend e degradação | Recall | observado |
| FR-023 | Conectar um cliente de IA | P1 | Must | Detectar cliente, mostrar preview, fazer backup, aplicar e testar handshake | Config propagation | observado |
| FR-024 | Exibir tela “Pronto para usar” | P1 | Must | Confirmar saúde, primeira consulta e cliente; oferecer exemplos e próximos passos | Checklist | hipótese |
| FR-025 | Permitir pular cliente e concluir parcialmente | P1 | Should | Mostrar 2/3 marcos e ação persistente para completar depois | Checklist | hipótese |

## Operação, módulos e evolução

| ID | Requisito e cenário | Persona | Prioridade | Critério de aceite | Dependências | Evidência |
|---|---|---|---|---|---|---|
| FR-026 | Mostrar catálogo pesquisável por problema resolvido | P1 | Must | Busca por “lembrar decisões” encontra Segundo cérebro/contexto | Catálogo | hipótese |
| FR-027 | Mostrar estado por capacidade e detalhes por módulo | P1 | Must | Resumo diz `Pronto`, `Ação necessária`, `Parado` ou `Degradado`; detalhes mostram módulos | Snapshot agregado | observado |
| FR-028 | Ativar capacidade calculando dependências | P1 | Must | Plano inclui pré-requisitos transitivos sem exigir seleção manual | Resolvedor | observado |
| FR-029 | Adicionar capacidade após onboarding | P1 | Must | Mesmo fluxo intenção → preview → preparar → testar, preservando existentes | Intent API | hipótese |
| FR-030 | Parar ou desabilitar preservando dados | P1 | Must | Impacto e dados preservados aparecem antes; nenhum volume é removido | Providers | observado |
| FR-031 | Importar configuração Harness existente | P2 | Must | Mapear componentes para capacidades, destacar customizações e não normalizar silenciosamente | Importador | hipótese |
| FR-032 | Expor módulos, topologia e YAML no modo avançado | P2 | Should | Detalhes refletem exatamente a configuração simples e mantêm revisão/conflito | Editor avançado | observado |

## Erros, ajuda e recuperação

| ID | Requisito e cenário | Persona | Prioridade | Critério de aceite | Dependências | Evidência |
|---|---|---|---|---|---|---|
| FR-033 | Todo erro crítico explicar causa, impacto e ação | P1 | Must | Mensagem contém os três campos e link técnico opcional | Taxonomia de erros | observado |
| FR-034 | Oferecer correção automática quando segura | P1 | Must | Exibir alteração e pedir confirmação; nunca ampliar permissão ou apagar dados | Remediation API | hipótese |
| FR-035 | Retomar automaticamente após correção | P1 | Must | O fluxo volta à etapa bloqueada e repete apenas a verificação necessária | Checkpoints | hipótese |
| FR-036 | Tratar operação degradada como utilizável | P1 | Must | Mostrar o que funciona, fallback usado e como restaurar qualidade | Readiness/fallback | observado |
| FR-037 | Disponibilizar ajuda contextual em linguagem simples | P1 | Should | Explicação curta, impacto e “ver tecnologia” em todos os conceitos não triviais | Help catalog | observado |
| FR-038 | Exportar diagnóstico sanitizado | P1 | Should | Pacote não contém segredos, URLs credenciadas ou conteúdo privado por padrão | Redactor | hipótese |

## CLI e automação

| ID | Requisito e cenário | Persona | Prioridade | Critério de aceite | Dependências | Evidência |
|---|---|---|---|---|---|---|
| FR-039 | `harness init` interativo por padrão | P1 | Must | Pergunta intenção, aplica defaults e termina nos mesmos três marcos | CLI wizard | observado |
| FR-040 | Suportar modo não interativo completo | P2 | Must | Flags/arquivo de intenção produzem o mesmo plano; falta de valor obrigatório falha antes da mutação | Intent schema | benchmark |
| FR-041 | Oferecer preview e confirmação na CLI | P1 | Must | Saída é equivalente ao painel e `--yes` é explícito | Plan engine | observado |
| FR-042 | Saída estruturada para automação | P2 | Should | `--json` não contém ANSI nem segredo e usa schemas versionados | Public schemas | benchmark |
| FR-043 | Oferecer `harness onboard --resume` | P1 | Should | Retoma checkpoint por projeto e informa pendências | Checkpoint store | hipótese |

## Rastreabilidade mínima

Cada requisito deve ganhar, antes de desenvolvimento:

- responsável de produto e técnico;
- caso de teste de aceite;
- ID de dor (`P-xx`);
- evidência de pelo menos uma sessão quando o requisito alterar fluxo ou linguagem;
- versão do contrato afetado;
- decisão de telemetria necessária para verificar o resultado após lançamento.

