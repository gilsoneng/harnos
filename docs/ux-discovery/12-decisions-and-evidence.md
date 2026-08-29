# Registro de decisões e evidências

## Decisões vigentes

| ID | Decisão | Razão | Evidência | Estado |
|---|---|---|---|---|
| D-001 | Público primário é desenvolvedor individual local | Define defaults, rede e complexidade | Direção de produto | Fechada |
| D-002 | Interface começa por capacidade, não serviço | Principal causa-raiz do fluxo atual | Auditoria + benchmark | Provisória até teste |
| D-003 | Benefício aparece antes da tecnologia | Mantém controle sem impor jargão | Direção de produto + benchmark | Provisória até teste |
| D-004 | Primeiro valor possui três marcos | Evita considerar containers saudáveis como sucesso | Direção de produto | Fechada |
| D-005 | Máximo de cinco decisões antes de preparar | Reduz carga cognitiva | Meta de produto | Provisória até teste |
| D-006 | Modo simples e avançado usam o mesmo estado declarativo | Evita duas plataformas divergentes | Arquitetura atual | Fechada |
| D-007 | Docker não é requisito universal | Capacidades estruturais possuem fallback local | Implementação atual | Fechada |
| D-008 | Nenhuma implementação visual antes de validar quatro fluxos | Reduz retrabalho e risco de polir modelo errado | Plano de descoberta | Fechada |
| D-009 | Segredos permanecem no `.env` e não entram nos contratos | Segurança e compatibilidade | Arquitetura atual | Fechada |
| D-010 | Paridade é definida por intenção e resultado | CLI e painel têm ergonomias diferentes | Princípio arquitetural | Provisória |
| D-011 | Assinaturas de cliente (Codex/Claude/Cursor) não são credenciais de backend | O OAuth dessas assinaturas é licenciado só para o cliente próprio; usar como provedor do gateway viola ToS (Anthropic explícito) e é bloqueado no servidor. Além disso, assinatura não expõe embeddings, que o Harness precisa | ToS Anthropic + auth OpenAI Codex + enforcement (OpenCode 400/401) | Fechada |
| D-012 | Ollama é opção de modo avançado; o default permanece provedor pago (modelo) + TEI local (embeddings/rerank) | Preserva o caminho fácil e a meta de ≤5 decisões, e ao mesmo tempo dá a quem quer custo zero de token a opção de rodar o small model local com escolha livre de modelo | Conversa de design + arquitetura LiteLLM (roteamento por alias) | Provisória até teste |
| D-013 | Perfis de provedor formalizados no catálogo (`provider_profiles`: managed/hybrid/local-offline) como camada ortogonal às capacidades | Um perfil remapeia os aliases fast/smart/embed e a política de rede; a mesma capacidade roda em qualquer perfil, sem duplicar capacidade | `05-capability-catalog.yaml` (validado) | Provisória até teste |
| D-014 | O protótipo reflete os três perfis como seletor "Como rodar" na tela B; Híbrido e Local são avançados e não adicionam decisão ao caminho simples | Torna a estratégia de provedor testável nas sessões sem furar a meta de ≤5 decisões | Protótipo construído + verificação headless (3 perfis + fluxo A–F, zero erro de JS) | Provisória até teste |

## Evidências locais

| ID | Fonte | Achado relacionado |
|---|---|---|
| E-001 | `engine/harness/cli.py` | `init` usa apenas template `starter` e não conduz configuração |
| E-002 | `engine/harness/templates/starter` | Preset técnico existe, mas não é orientado a capacidade |
| E-003 | `engine/ui/src/main.tsx` | Navegação e visão geral priorizam operação e módulos |
| E-004 | Painel local, página Configuração | Grande número de variáveis e editor YAML no mesmo fluxo |
| E-005 | Painel local, página Memória | Indexação e recall existem, mas não formam onboarding |
| E-006 | `docs/02-COMO-USAR.md` | Setup exige sequência manual e conhecimento de infraestrutura |
| E-007 | `components.yaml` | Contratos `provides/consumes` permitem resolver dependências |
| E-008 | `engine/harness/ui/service.py` | Blocos e templates já fornecem sementes para capacidades |

## Evidências documentais externas

| ID | Fonte oficial | Padrão observado |
|---|---|---|
| B-001 | [ZenML Getting Started](https://docs.zenml.io/getting-started/hello-world) | Primeiro artefato executável e local-first |
| B-002 | [Mem0 Quickstart](https://docs.mem0.ai/platform/quickstart) | Adicionar e buscar memória no mesmo fluxo curto |
| B-003 | [Open WebUI Getting Started](https://docs.openwebui.com/getting-started/) | Conversa primeiro; escala e observabilidade depois |
| B-004 | [AnythingLLM Installation](https://docs.anythingllm.com/installation-desktop/overview) | Distribuição recomendada por perfil individual/servidor |
| B-005 | [Dify Quick Start](https://docs.dify.ai/en/quick-start) | Exemplo orientado a resultado com teste antes de publicar |
| B-006 | ToS Claude / auth Codex (verificado 2026-08) | Assinatura de cliente é licenciada só para o próprio cliente; não serve de credencial de backend (base do D-011) |

## Hipóteses abertas

| ID | Hipótese | Como testar | Decisão afetada |
|---|---|---|---|
| H-001 | “Segundo cérebro” é o melhor nome de entrada | Card sorting e entrevista | D-002/D-003 |
| H-002 | Cliente deve ser escolhido antes da preparação | Comparar ordem em protótipos | Jornada inicial |
| H-003 | Cinco decisões são suficientes para Foundry e OpenAI | Teste com ambos providers | D-005 |
| H-004 | Exibir recursos antes do preview não assusta iniciantes | Teste A/B qualitativo | Cards de capacidade |
| H-005 | “Preparar” comunica melhor que “Aplicar” | Teste de compreensão | Conteúdo da ação |
| H-006 | Usuários confiam em correção automática com preview | Cenários de Docker/porta | FR-034 |
| H-007 | Três marcos aumentam certeza de prontidão | Entrevista pós-tarefa | D-004 |
| H-008 | Modo avançado pode ficar fora da navegação principal | Tarefa T-08 | Arquitetura de informação |
| H-009 | Rodar o small model local (Ollama) no modo avançado atende quem quer custo zero sem complicar o iniciante | Tarefa com P2: ligar Ollama e escolher modelo; confirmar que P1 nunca esbarra nisso no fluxo simples | D-012 |
| H-010 | Embeddings locais (TEI) entregam qualidade suficiente de busca semântica para corpus de projeto | Comparar recall de fixture: embeddings local (TEI/BGE) vs. provedor pago | D-012 |

## Lacunas que impedem encerrar a fase

- Nenhuma sessão com participante externo foi realizada ainda.
- Tempos e contagens atuais são estimados, não observados.
- Consumo por preset não foi medido em máquina de referência.
- Vocabulário ainda não passou por card sorting.
- Não há evidência longitudinal de retomada após um dia.
- Não foi decidido se telemetria de funil local terá opt-in ou será apenas um instrumento de teste.
- Qualidade dos embeddings locais (TEI) vs. provedor pago ainda não foi medida (H-010).

## Registro de atualizações

Ao concluir cada sessão:

1. adicionar a linha sanitizada ao scorecard;
2. associar achados a `P-xx`, `FR-xxx` ou `H-xxx`;
3. marcar hipóteses como confirmadas, refutadas ou inconclusivas;
4. registrar qualquer mudança de requisito e sua justificativa;
5. não promover uma preferência isolada a requisito sem padrão recorrente ou risco crítico.
