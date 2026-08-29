# Kit de pesquisa com usuários

## Objetivo

Validar as dores atuais, o vocabulário, os critérios de “pronto” e a hipótese de onboarding orientado a capacidades. O estudo não avalia memória ou conhecimento técnico do participante; avalia se o produto comunica o caminho correto.

## Amostra

Realizar 8–12 sessões moderadas de 60 minutos:

- 4–5 desenvolvedores individuais que usam Codex, Claude Code, Cursor ou OpenCode e nunca usaram o Harness;
- 2–3 desenvolvedores familiarizados com Docker e plataformas de ML/AI como ZenML;
- 2 desenvolvedores com pouca familiaridade com Docker;
- 2 mantenedores ou profissionais de plataforma como público secundário.

Evitar que mais da metade da amostra tenha participado do desenvolvimento do produto.

## Triagem

1. Qual sistema operacional usa para desenvolvimento?
2. Quais clientes de IA usa semanalmente?
3. Com que frequência usa Docker?
4. Já configurou banco vetorial, embeddings ou MCP?
5. Já usou ZenML, Dify, Open WebUI, AnythingLLM ou produto semelhante?
6. Tem permissão para instalar software e iniciar Docker Desktop na máquina de teste?

## Protocolo da sessão

1. **Abertura — 5 min:** consentimento, objetivo e pedido para pensar em voz alta.
2. **Entrevista inicial — 8 min:** contexto, ferramentas e expectativa de “memória para IA”.
3. **Tarefas no produto atual — 20 min:** sem documentação antecipada.
4. **Tarefas no protótipo — 17 min:** mesma intenção e mesmos dados de exemplo.
5. **Entrevista final — 8 min:** confiança, linguagem, automação e detalhes desejados.
6. **Encerramento — 2 min:** percepção geral e autorização de uso anônimo das notas.

O moderador só intervém após 90 segundos sem progresso ou quando houver risco de alterar dados fora do projeto de teste. Toda ajuda deve ser registrada.

## Tarefas

| ID | Tarefa entregue ao participante | Sucesso observável |
|---|---|---|
| T-01 | “Adicione memória inteligente a este projeto.” | Escolhe a capacidade adequada sem selecionar serviços individualmente |
| T-02 | “Use sua credencial de provedor para preparar o recurso.” | Entende o campo, valida sem expor segredo e avança |
| T-03 | “Faça a plataforma ler a pasta `docs`.” | Seleciona pasta, inicia indexação e compreende progresso |
| T-04 | “Pergunte qual é o objetivo do projeto.” | Recebe resposta com fonte e entende o backend usado |
| T-05 | “Conecte o cliente que você usa no dia a dia.” | Gera/aplica configuração e confirma o teste |
| T-06 | “O Docker está parado. Descubra o que fazer.” | Identifica causa, impacto e próxima ação sem documentação externa |
| T-07 | “Adicione busca semântica a um projeto já configurado.” | Entende dependências, preview e preservação de dados |
| T-08 | “Mostre quais partes técnicas foram instaladas.” | Encontra detalhes avançados sem eles dominarem o fluxo principal |

## Perguntas de entrevista

- O que você esperava encontrar no primeiro acesso?
- Como chamaria o recurso que acabou de configurar?
- Quais decisões pareciam realmente necessárias?
- O que deveria ter sido escolhido automaticamente?
- Em que momento você considerou a plataforma pronta?
- Que detalhe técnico gostaria de ver, mas apenas se pedisse?
- Qual mensagem de erro foi acionável? Qual não foi?
- Você confiaria em “Corrigir automaticamente”? Em quais condições?
- O que esperaria que acontecesse ao fechar o navegador?
- Como esperaria repetir a mesma configuração pela linha de comando?

## Métricas

- conclusão sem ajuda;
- tempo por tarefa;
- decisões obrigatórias percebidas;
- cliques/comandos/telas;
- erros e recuperações;
- consultas à documentação;
- pontos de abandono;
- compreensão do estado e do próximo passo;
- confiança percebida em escala de 1–5;
- SUS ao final da sessão;
- SEQ de 1–7 após cada tarefa.

## Regras de privacidade e segurança

- Usar projeto e credenciais de teste revogáveis; nunca pedir chave pessoal não revogável.
- Não gravar `.env`, terminal com segredo ou área de transferência.
- Sanitizar nomes, caminhos e endpoints nos registros.
- Separar consentimento de gravação do consentimento para uso de citações anônimas.
- Guardar a relação participante-identidade fora do repositório.

## Critério de validação

A solução pode avançar para implementação visual quando:

- pelo menos 90% concluírem o onboarding sem editar YAML;
- a mediana, sem downloads, for de até 10 minutos;
- houver no máximo cinco decisões obrigatórias antes da preparação;
- os quatro fluxos críticos atingirem pelo menos 80% de conclusão sem ajuda;
- nenhum participante confundir “configurado” com “executando” após a tela final;
- todo bloqueio crítico testado for compreendido quanto a causa, impacto e ação.

Se o resultado falhar, revisar o fluxo e testar novamente com pelo menos cinco novos participantes.

