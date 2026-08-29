# Validação

Data: 2026-08-01. Ambiente: Windows, Python 3.12.

## Confirmado offline

- 31 testes rápidos passando; 2 testes Docker opt-in separados.
- Catálogo canônico: 15 componentes habilitados, grafo consistente.
- `docker compose config` aceitou o stack e o `.env.example`.
- Provider Compose testa `up -d`, `stop`, espera de saúde e ausência de segredos no manifesto.
- Indexador testa chunking, upsert incremental, skip por hash e remoção de órfãos.
- Recuperação testa fallback lexical e degradação pgvector sem reranker.
- Cliente MCP real lista e chama `recall` e reconhece `index_memory`.

```powershell
cd engine
python -m pytest -q -m "not integration"
python -m harness.cli --project .. validate
$env:OPENAI_API_KEY='test-only'
docker compose --env-file stack/.env.example -f stack/docker-compose.yml config --quiet
```

## Validação integrada opt-in

Não executada nesta rodada porque o Docker Desktop estava instalado, mas o engine Linux
estava desligado e não havia `stack/.env` com chave OpenAI.

```powershell
$env:HARNESS_RUN_INTEGRATION='1'
python -m pytest -q -m integration
```

Ela verifica apply saudável e idempotente, indexa corpus real, consulta pgvector+BGE,
confirma trace no Langfuse e testa fallback com o reranker parado.
