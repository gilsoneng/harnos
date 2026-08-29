# Runsheet do moderador — sessão de 60 min

Guia operacional para conduzir cada sessão de forma idêntica. Baseado em `02-user-research-kit.md`. O protótipo é o `prototype.html`.

## Antes de começar (checklist)

- [ ] Projeto de teste pronto e credencial de provedor **revogável** ativa.
- [ ] Docker Desktop instalado; para a T-06, deixe-o **parado** de propósito.
- [ ] `prototype.html` aberto no navegador, na tela A.
- [ ] Gravação pronta — **sem** capturar `.env`, terminal com segredo ou área de transferência.
- [ ] Termo de consentimento assinado (participação; gravação e citação conforme marcado).
- [ ] Scorecard aberto na aba do participante (`session-scorecard.xlsx`).

## Regra de intervenção

Só intervenha **após 90 segundos sem progresso** ou quando houver risco de alterar dados fora do projeto de teste. **Toda ajuda é registrada** (conta como tarefa não concluída sem ajuda).

## Roteiro minuto-a-minuto (60 min)

| Bloco | Tempo | O que fazer |
|---|---:|---|
| 1. Abertura | 5 min | Consentimento, objetivo, pedir para **pensar em voz alta**. "Não estamos testando você; estamos testando a ferramenta." |
| 2. Entrevista inicial | 8 min | Contexto, ferramentas do dia a dia, o que espera de "memória para IA". |
| 3. Tarefas no **produto atual** | 20 min | T-01 a T-05 no produto atual, sem documentação antecipada. Cronometrar cada uma. |
| 4. Tarefas no **protótipo** | 17 min | Mesmas intenções no `prototype.html` + T-06, T-07, T-08. Mesmos dados de exemplo. |
| 5. Entrevista final | 8 min | Confiança, linguagem, automação, o que gostaria de ver só se pedisse. |
| 6. Encerramento | 2 min | Percepção geral e confirmação do uso anônimo das notas. |

## Cartões de tarefa

Entregue a **intenção** ao participante (coluna "Diga isto"), nunca o passo-a-passo. Registre por tarefa: tempo, decisões percebidas, erros, pedidos de ajuda, conclusão sem ajuda (0/1) e SEQ (1–7).

| ID | Diga isto ao participante | Sucesso observável | Ambiente | Sonda (dor / hipótese / fluxo crítico) |
|---|---|---|---|---|
| T-01 | "Adicione memória inteligente a este projeto." | Escolhe a capacidade certa **sem** selecionar serviços individuais | Atual + Protótipo (tela A) | P-01/P-02 · H-001 (vocabulário) · **fluxo: habilitar Segundo cérebro** |
| T-02 | "Use sua credencial de provedor para preparar o recurso." | Entende o campo, valida **sem expor o segredo** e avança | Atual + Protótipo (tela B) | P-03 · FR-011/012 |
| T-03 | "Faça a plataforma ler a pasta `docs`." | Seleciona a pasta, inicia indexação e compreende o progresso | Atual + Protótipo (tela B/D) | P-06 · **fluxo: indexar** |
| T-04 | "Pergunte qual é o objetivo do projeto." | Recebe resposta **com fonte** e entende o backend usado | Atual + Protótipo (tela E) | P-06 · **fluxo: primeira consulta** |
| T-05 | "Conecte o cliente que você usa no dia a dia." | Gera/aplica a configuração e confirma o teste | Atual + Protótipo (tela B/E) | P-07 · H-002 · **fluxo: conectar cliente** |
| T-06 | "O Docker está parado. Descubra o que fazer." | Identifica causa, impacto e próxima ação **sem doc externa** | Atual + Protótipo (tela D) | P-05 · H-006 (confia em corrigir?) |
| T-07 | "Adicione busca semântica a um projeto já configurado." | Entende dependências, preview e preservação de dados | Protótipo (tela F) | FR-029 · H-007 |
| T-08 | "Mostre quais partes técnicas foram instaladas." | Encontra os detalhes avançados **sem** eles dominarem o fluxo | Protótipo (tela B avançado / E "ver como funciona") | H-008 (avançado fora do caminho principal) |

**Sonda extra de perfil (S2/S4, no protótipo, tela B):** "Você quer rodar os modelos localmente para não pagar por uso — como faria isso?" → observa se o seletor **Como rodar → Local/Híbrido** é descoberto (H-009).

## Perguntas da entrevista final

- O que você esperava encontrar no primeiro acesso?
- Como chamaria o recurso que acabou de configurar? *(vocabulário — H-001)*
- Quais decisões pareciam realmente necessárias? O que deveria ser automático?
- Em que momento considerou a plataforma **pronta**? *(marco vs. "configurado")*
- Que detalhe técnico gostaria de ver, mas só se pedisse?
- Qual mensagem de erro foi acionável? Qual não foi?
- Você confiaria em "Corrigir automaticamente"? Em quais condições? *(H-006)*
- O que esperaria ao fechar o navegador? *(continuidade)*
- Como repetiria a mesma configuração pela linha de comando? *(paridade CLI)*

## Ao final de cada sessão

1. Preencher a linha **sanitizada** no scorecard e o SUS.
2. Associar achados a `P-xx`, `FR-xxx` ou `H-xxx`.
3. Marcar hipóteses como confirmada / refutada / inconclusiva.
4. Registrar qualquer mudança de requisito e a justificativa.
5. Não promover preferência isolada a requisito sem padrão recorrente ou risco crítico.
