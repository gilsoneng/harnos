# O que é o HarnOS

O HarnOS é uma camada local de orquestração para agentes de programação. Ele
não substitui Codex, Claude Code, Cursor ou OpenCode; oferece a todos eles o mesmo
conjunto de instruções, ferramentas, memória, modelos e observabilidade.

Em termos práticos, o harness transforma um conjunto de serviços e arquivos em uma
plataforma local reproduzível:

- `components.yaml` declara o que deve existir;
- a CLI `harness` valida, planeja, aplica e acompanha essa declaração;
- Docker Compose executa os serviços locais;
- MCP e CLI expõem as capacidades aos clientes agênticos;
- pgvector, LiteLLM e BGE formam a memória semântica;
- Langfuse registra as chamadas ao modelo;
- fallbacks determinísticos mantêm a memória útil mesmo com serviços indisponíveis.

![Arquitetura completa](../diagrams/arquitetura-completa.svg)

## Por que ele existe

Sem uma camada compartilhada, cada cliente agêntico recebe configurações, ferramentas
e memória diferentes. Isso cria dependência do cliente, duplica lógica e torna difícil
entender custo, latência e qualidade.

O harness concentra o valor em contratos portáteis:

- **arquivos no repositório**, especialmente `AGENTS.md`;
- **MCP**, para ferramentas estruturadas;
- **CLI e shell**, como acesso universal e fallback;
- **API OpenAI-compatible**, fornecida pelo LiteLLM;
- **Markdown**, para documentação e vault humano.

Assim, trocar o cliente não exige reconstruir a infraestrutura ou a memória.

## As camadas

### 1. Clientes

Codex, Claude Code, Cursor e OpenCode são consumidores. Cada um pode ter um pequeno
adaptador de configuração, mas a lógica central não vive nele.

### 2. Contrato portátil

- `AGENTS.md`: regras e contexto permanente do projeto.
- Memory MCP/FastMCP: operações estruturadas como `recall` e `index_memory`.
- CLI: execução pelo shell quando MCP não estiver configurado ou disponível.

### 3. Controle declarativo

O arquivo `components.yaml` é o catálogo canônico. Cada componente declara o que
fornece, o que consome, se está habilitado e como é gerenciado. A CLI implementa um
ciclo semelhante a IaC:

`doctor → validate → plan → apply → status`

Para serviços com `module.driver: compose`, o `apply` executa `docker compose up -d`
para o serviço declarado e aguarda o healthcheck. O `destroy` executa `stop`; volumes
persistentes não são apagados.

### 4. Gateway de modelos

O LiteLLM oferece uma única API local em `127.0.0.1:4000`. A configuração atual expõe:

- `fast`: geração com OpenAI `gpt-5-mini`;
- `smart`: geração com OpenAI `gpt-5.6-sol`;
- `embed`: embeddings `text-embedding-3-small`, com 1536 dimensões.

O gateway também envia callbacks ao Langfuse com rota, modelo, latência e uso de
tokens. A chave OpenAI permanece no `.env` local e não é gravada no state do harness.

### 5. Memória

A fachada de memória escolhe três caminhos complementares:

| Tipo | Backend principal | Uso |
|---|---|---|
| Estrutural | AST local; Graphify opcional | imports, classes, funções e relações exatas |
| Semântico | LiteLLM + pgvector + BGE | localizar conteúdo por significado |
| Wiki | vault Markdown/Obsidian | decisões, notas e contexto humano |

![Subsistema de memória](../diagrams/subsistema-memoria.svg)

Na indexação semântica, arquivos Markdown e TXT são divididos em chunks
determinísticos. O hash SHA-256 de cada arquivo evita reprocessamento desnecessário.
Arquivos alterados recebem upsert; registros de arquivos removidos são eliminados.

Na leitura, a consulta recebe um embedding, o pgvector recupera os 50 candidatos mais
próximos por cosseno e o TEI executando `BAAI/bge-reranker-v2-m3` seleciona o `top-k`.

Se LiteLLM, PostgreSQL ou TEI falhar ou exceder o timeout, `recall` retorna o resultado
determinístico local. Quando isso ocorre, a resposta pode incluir:

- `degraded: true`;
- `errors`: causas do fallback;
- `via`: backend efetivamente usado.

Esse comportamento mantém compatibilidade com `recall(query, kind="auto", k=5)`.

### 6. Observabilidade

Langfuse v4 recebe os traces do LiteLLM. Sua implantação local inclui:

- web e worker do Langfuse;
- PostgreSQL de configuração;
- ClickHouse para eventos analíticos;
- Redis para filas e coordenação;
- MinIO para objetos.

Os serviços de suporte ficam na rede Docker. As portas publicadas são vinculadas
exclusivamente a `127.0.0.1`.

## Fluxos principais

![Fluxos de execução](../diagrams/fluxos-de-execucao.svg)

Uma chamada típica percorre este caminho:

1. O cliente lê as instruções do projeto e chama uma ferramenta MCP ou CLI.
2. A biblioteca central roteia a consulta para memória estrutural, semântica ou wiki.
3. Quando precisa de modelo ou embedding, chama o LiteLLM.
4. O LiteLLM chama a OpenAI e registra o evento no Langfuse.
5. O resultado é devolvido com a origem usada e, se necessário, informação de degradação.

## Limites desta etapa

Esta arquitetura é voltada para desenvolvimento local no Windows com Docker Desktop.
TLS, exposição remota, alta disponibilidade e backup automatizado não fazem parte da
versão 0.2. O usuário fornece `OPENAI_API_KEY`; o harness não cria nem armazena essa
credencial fora do `.env` local.

O TEI roda em CPU. No primeiro start, ele baixa o modelo BGE para um volume persistente,
portanto a inicialização inicial é mais lenta que as seguintes.
