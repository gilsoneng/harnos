# Diagnóstico da experiência atual

## Síntese

O Harness já possui grande parte do motor técnico necessário, mas sua entrada é orientada à arquitetura. O usuário encontra estados, serviços, variáveis de ambiente e arquivos declarativos antes de declarar o resultado que deseja. A principal fricção é a ausência de uma jornada única que una intenção, configuração, preparação, verificação e uso.

## Evidências auditadas

| Evidência | Observação | Consequência |
|---|---|---|
| `harness init` | Oferece apenas o template técnico `starter` e encerra indicando `apply` | Não escolhe capacidade, provedor, pasta de conhecimento ou cliente |
| README e guia Windows | Exigem instalação Python, cópia e edição de `.env`, Docker e sequência `doctor → validate → plan → apply → status` | O usuário precisa montar mentalmente o fluxo antes de obter valor |
| Visão geral do painel | Abre com saúde, módulos, preflight, blocos e plano | Responde “como está a infraestrutura” antes de “o que você quer fazer” |
| Configuração | Exibe cerca de 30 campos técnicos, além do YAML e dos templates | Sobrecarga decisória e alto risco de configuração equivocada |
| Templates | Ficam no fim da página Configuração e exigem uma pasta vazia | A opção mais simples está distante do primeiro acesso |
| Memória | Oferece pasta, `force`, rota técnica e teste de recall | Não conduz indexação e consulta como uma única conquista |
| Adicionar projeto | Solicita caminho absoluto em diálogo simples | Não verifica contexto nem explica o que será importado |
| Estados operacionais | São detalhados e tecnicamente úteis | Não existe um indicador único de “pronto para usar” orientado à capacidade |

Fontes locais: `README.md`, `docs/02-COMO-USAR.md`, `engine/harness/cli.py`, `engine/harness/ui/service.py`, `engine/ui/src/main.tsx`, `components.yaml` e inspeção do painel local.

## Jornada atual estimada

Os tempos abaixo são estimativas de inspeção, não medições com participantes. A pesquisa moderada deve substituí-los por dados observados.

| Tarefa | Passos principais | Decisões estimadas | Tempo-base | Fricção dominante | Severidade |
|---|---:|---:|---:|---|---|
| Instalar em projeto existente | 8–12 | 6–9 | 15–30 min | Python, extra correto, diretório e `.env` | Crítica |
| Criar projeto novo | 5–8 | 3–5 | 8–15 min | Template técnico sem orientação de resultado | Alta |
| Habilitar Segundo cérebro | 10–16 | 10+ | 20–40 min | Traduzir capacidade em componentes e variáveis | Crítica |
| Configurar OpenAI/Foundry | 8–14 | 8–12 | 15–30 min | Deployment, endpoint, versão, alias e segredo | Crítica |
| Subir serviços | 5–9 | 3–5 | 10–25 min* | Docker, downloads, preflight e interpretação de saúde | Alta |
| Indexar pasta | 4–7 | 3–4 | 5–15 min* | Corpus, rota e diferença entre indexação e recall | Média |
| Primeira consulta | 3–5 | 2–3 | 2–8 min | Falta de exemplo contextual e marco de sucesso | Média |
| Conectar cliente | 6–12 | 5–8 | 10–25 min | Formatos e destinos diferentes por cliente | Alta |
| Corrigir Docker parado | 4–10 | 2–4 | 5–30 min | Diagnóstico depende do ambiente Windows/WSL | Crítica |
| Adicionar módulo depois | 7–14 | 6–10 | 15–35 min | Spec, dependências, plano e impacto | Alta |

\* Exclui tempo de download de imagens e modelos.

## Causas-raiz

1. **Arquitetura antes da intenção.** O modelo mental interno (`LiteLLM`, `pgvector`, `TEI`, `Langfuse`) aparece antes do objetivo do usuário.
2. **Configuração centrada em variáveis.** Os campos são agrupados por serviço, não pela decisão que a pessoa está tentando tomar.
3. **Responsabilidade excessiva do usuário.** A pessoa precisa conhecer dependências, ordem de operações e critérios de prontidão.
4. **Sucesso fragmentado.** Saúde, indexação, consulta e conexão do cliente aparecem em lugares distintos e não formam uma conclusão clara.
5. **Modo simples incompleto.** Existem templates e blocos, mas eles não compõem um onboarding de ponta a ponta.
6. **Paridade superficial.** CLI e painel manipulam as mesmas peças, mas não conduzem ao mesmo resultado com a mesma linguagem.
7. **Recuperação técnica.** Mensagens explicam serviços, mas nem sempre transformam a falha em uma ação segura e contextual.

## Mapa de fricções prioritárias

| ID | Fricção | Frequência esperada | Impacto | Causa | Direção de investigação |
|---|---|---|---|---|---|
| P-01 | Não saber por onde começar | Alta | Crítico | Entrada por estados e serviços | Página inicial orientada a objetivos |
| P-02 | Não saber quais módulos escolher | Alta | Crítico | Capacidade não encapsula dependências | Presets de capacidade com preview |
| P-03 | Configuração extensa | Alta | Crítico | Exposição direta do `.env` | Cinco decisões máximas, defaults e avançado recolhido |
| P-04 | Falta de certeza de prontidão | Alta | Alto | Saúde técnica sem teste de resultado | Checklist com três marcos verificáveis |
| P-05 | Docker/credencial bloqueiam sem recuperação simples | Média/alta | Crítico | Correção fora do fluxo | Diagnóstico e ação contextual com retomada |
| P-06 | Primeira consulta não é guiada | Alta | Alto | Memória tratada como ferramenta isolada | Indexar e consultar no onboarding |
| P-07 | Integração de cliente exige conhecimento específico | Alta | Alto | Configuração por arquivo/cliente | Assistente, preview, aplicação e teste |
| P-08 | Termos técnicos aparecem cedo | Alta | Médio | Linguagem do sistema | Benefício primeiro, tecnologia por expansão |
| P-09 | Interrupção faz perder contexto | Média | Alto | Onboarding sem checkpoint | Estado persistente e `retomar` |
| P-10 | CLI não oferece assistente equivalente | Média/alta | Alto | `init` não interativo | Mesmo contrato de intenção em CLI e API |

## Critério para substituir estimativas por evidência

Uma jornada só será considerada diagnosticada quantitativamente após pelo menos cinco participantes primários executarem a tarefa, com gravação de tempo, decisões, erros, pedidos de ajuda e resultado. A saturação qualitativa será avaliada após oito sessões; até quatro sessões adicionais serão realizadas se continuarem surgindo dores novas de alta severidade.

