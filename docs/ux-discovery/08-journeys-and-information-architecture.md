# Jornadas e arquitetura de informação

## Mudança de modelo mental

```mermaid
flowchart LR
    A["Hoje: serviços e estados"] --> B["Variáveis e arquivos"]
    B --> C["Plan / Apply"]
    C --> D["Usuário descobre se obteve valor"]

    E["Proposta: resultado desejado"] --> F["Capacidade recomendada"]
    F --> G["Cinco decisões ou menos"]
    G --> H["Preview e preparação"]
    H --> I["Teste funcional"]
    I --> J["Pronto para usar"]
```

## Jornada proposta de primeiro acesso

| Etapa | Pergunta do usuário | Resposta do produto | Saída persistida |
|---|---|---|---|
| 1. Objetivo | “O que consigo adicionar?” | Cards por benefício e recomendação | Intenção rascunho |
| 2. Projeto | “Onde isso será usado?” | Detecta projeto novo/existente e conflitos | Caminho registrado |
| 3. Essenciais | “O que você precisa de mim?” | Provedor, credencial, pasta e cliente; defaults visíveis | Segredos no `.env`; intenção sanitizada |
| 4. Preview | “O que vai acontecer?” | Módulos, arquivos, downloads, recursos, persistência e custo | Plano com revisão |
| 5. Preparação | “Está funcionando?” | Etapas com progresso, bloqueios e retomada | Job/checkpoint/state |
| 6. Primeiro uso | “Como provo o valor?” | Indexar fixture/pasta e realizar consulta sugerida | Resultado sanitizado |
| 7. Cliente | “Como uso no meu agente?” | Detectar, gerar preview, aplicar e testar | Config + backup |
| 8. Conclusão | “E agora?” | Três marcos, exemplos, consumo e próximos passos | Onboarding concluído |

## Fluxo de decisão

```mermaid
flowchart TD
    Start["O que você quer adicionar?"] --> Choose{"Capacidade"}
    Choose --> Brain["Segundo cérebro"]
    Choose --> Context["Gerenciador de contexto"]
    Choose --> Search["Busca semântica"]
    Brain --> Detect["Detectar ambiente e projeto"]
    Context --> Detect
    Search --> Detect
    Detect --> Blocked{"Existe bloqueio?"}
    Blocked -- "Sim" --> Fix["Causa + impacto + corrigir"]
    Fix --> Detect
    Blocked -- "Não" --> Configure["Completar decisões obrigatórias"]
    Configure --> Preview["Revisar plano"]
    Preview --> Confirm{"Confirmar?"}
    Confirm -- "Não" --> Configure
    Confirm -- "Sim" --> Prepare["Preparar com checkpoint"]
    Prepare --> Verify["Teste funcional da capacidade"]
    Verify --> Query["Primeira consulta"]
    Query --> Client["Conectar e testar cliente"]
    Client --> Ready["Pronto para usar"]
```

## Arquitetura de informação proposta

### Navegação simples

1. **Início** — projeto, capacidades instaladas, estado de prontidão e próxima ação.
2. **Adicionar capacidade** — catálogo por problema resolvido, presets e comparação.
3. **Usar** — memória, consulta, fontes e exemplos para clientes.
4. **Projeto** — caminhos, provedor, clientes e preferências compreensíveis.
5. **Atividade** — preparações, indexações, falhas e histórico.

### Navegação avançada

- Operações e serviços.
- Topologias.
- Configuração técnica/YAML.
- Observabilidade.
- Benchmarks.
- Diagnóstico e logs.

O modo avançado não é outro produto. Ele é uma expansão dos mesmos objetos: capacidade → módulos → serviços → arquivos.

## Hierarquia de uma capacidade

```text
Segundo cérebro
├── Resultado: respostas com conhecimento do projeto
├── Pronto: 3 de 3 verificações
├── Fontes: código, docs e vault
├── Cliente: Codex conectado
└── Ver tecnologia
    ├── LiteLLM
    ├── pgvector
    ├── embeddings
    ├── BGE reranker
    └── MCP de memória
```

## Jornada posterior: adicionar capacidade

1. Na página Início, escolher `Adicionar capacidade`.
2. Filtrar por problema: “Quero acompanhar custo”.
3. Selecionar Observabilidade.
4. Ver o que já está pronto e o que será acrescentado.
5. Revisar recursos, persistência e impacto.
6. Confirmar preparação.
7. Executar teste funcional.
8. Voltar ao Início com a nova capacidade marcada como pronta ou degradada.

## Regras de conteúdo

- Título começa com ação ou benefício: “Encontre conhecimento do projeto”.
- Nome técnico aparece como subtítulo: “Busca semântica · pgvector + embeddings”.
- Estado responde capacidade primeiro: “Busca semântica pronta”; serviço vem no detalhe.
- Erro usa ordem fixa: **o que aconteceu → o que ainda funciona → como corrigir**.
- `Apply`, `spec`, `drift`, `embedding` e `reranker` não aparecem no caminho simples sem explicação adjacente.
- A ação primária é única por tela; ações técnicas ficam secundárias.

## Glossário orientado ao usuário

| Termo de interface | Explicação curta | Tecnologia no detalhe |
|---|---|---|
| Preparar | Instalar, configurar e iniciar o que a capacidade precisa | plan/apply + Compose |
| Alterações pendentes | Escolhas salvas que ainda não foram aplicadas | diff de spec/config |
| Segundo cérebro | Memória pesquisável para seus agentes | memória estrutural, semântica e wiki |
| Contexto | Trechos e instruções relevantes enviados à tarefa | router de memória/MCP |
| Busca por significado | Encontra ideias, não apenas palavras iguais | embeddings + cosine + rerank |
| Reordenação inteligente | Melhora a ordem dos resultados encontrados | BGE reranker |
| Rota de modelo | Decide qual deployment atende um alias | LiteLLM router |
| Modo reduzido | Continua funcionando com uma alternativa local | fallback determinístico |
| Pronto | Teste funcional da capacidade passou | readiness contract |
| Revisão externa | Arquivo mudou fora do painel e precisa ser reconciliado | fingerprint/revision conflict |

