# Status — integração local 0.2

Data: 2026-08-08.

## Entregue

- Motor IaC com provider de processo e Docker Compose, healthcheck HTTP/TCP, stop sem
  remoção de volumes e status consultado ao vivo.
- `harness doctor` para Docker, Compose, segredos, manifests, portas e disco.
- LiteLLM/OpenAI, pgvector, BGE reranker em CPU e Langfuse v4 completo no stack local.
- Indexação incremental Markdown/TXT por hash, embeddings de 1536 dimensões, busca
  vetorial top-50 e rerank top-k.
- Memory MCP compatível com `recall` e nova tool `index_memory`; CLI `memory-index`.
- Fallbacks estrutural AST, semântico lexical e wiki Markdown preservados.
- Scaffold `harness init` atualizado com stack e runtime de memória.
- Segredos excluídos de state, manifests, logs e versionamento.

## Validação

- 39 testes rápidos passando; 2 testes de integração permanecem opt-in.
- `doctor` aprovado com Docker Engine 27.3.1, Compose, segredos, formato, portas e disco.
- Stack local validado: LiteLLM, pgvector, BGE/TEI, Langfuse Web/Worker, ClickHouse,
  PostgreSQL, Redis e MinIO saudáveis. `pgvector` confirmou a extensão `vector` e o
  endpoint BGE `/rerank` respondeu `200`.
- Gateway local respondeu `200` para uma chamada de chat ao Microsoft Foundry usando
  o alias `fast`/deployment `gpt-5.6-terra`.
- Segundo `plan` retornou `+0 criar ~0 atualizar -0 remover =19 inalterado`; `drift`
  está vazio.
- Compose principal e do scaffold válidos pelo parser do Docker Compose. A configuração
  local do Langfuse v4 foi ajustada para ClickHouse de instância única, worker ativo e
  healthcheck interno funcional.

## Pendências externas conhecidas

- O alias `embed` retorna `404` no Microsoft Foundry. É necessário confirmar que
  `FOUNDRY_EMBED_MODEL` contenha o **nome do deployment** de `text-embedding-3-small`
  (e que o deployment esteja disponível para a chave/projeto), não somente o nome do
  modelo do catálogo. Até isso, a indexação semântica usa o fallback determinístico.
- O callback `langfuse` do LiteLLM v1.94.0 recebeu `400 Bad Request` no Langfuse v4.
  A interface e a API v2 do Langfuse estão saudáveis, mas ainda falta atualizar ou
  substituir a integração de callback por uma compatível com a ingestão v4 antes de
  aceitar traces automáticas como critério concluído.

## Próxima ação externa

Confirmar o nome do deployment de embeddings no Foundry e concluir a compatibilidade
LiteLLM ↔ Langfuse v4; depois rodar a suíte marcada como `integration` para cobrir
indexação semântica, recall e trace ponta a ponta.
