# Como usar o HarnOS no Windows

Execute os comandos de operação na raiz do projeto:

```text
C:\Users\<usuario>\Downloads\harness\harness-arquitetura
```

Use a pasta `engine` somente para instalar o pacote ou executar testes.

## 1. Pré-requisitos

- Windows com PowerShell;
- Python 3.10 ou superior;
- Docker Desktop com o engine Linux iniciado;
- Git opcional;
- uma `OPENAI_API_KEY` válida **ou** credenciais do Microsoft Foundry;
- recursos suficientes para Langfuse e para o BGE em CPU. Recomenda-se reservar pelo
  menos 8 GB de RAM para o Docker Desktop e manter alguns gigabytes livres em disco.

Confirme os executáveis:

```powershell
python --version
docker version
docker compose version
```

O comando `docker version` deve mostrar as seções **Client** e **Server**.

## 2. Instalar a CLI

Partindo da raiz do projeto:

```powershell
cd engine
python -m pip install -e ".[dev,mcp,memory]"
cd ..
```

Depois disso, confirme:

```powershell
harness --help
```

Se o comando não estiver no `PATH`, use o equivalente:

```powershell
python -m harness.cli --project . doctor
```

Esse fallback deve ser executado dentro de `engine`, usando `--project ..`:

```powershell
cd engine
python -m harness.cli --project .. doctor
cd ..
```

## 3. Criar o arquivo de ambiente

Na raiz do projeto:

```powershell
Copy-Item engine\stack\.env.example engine\stack\.env
notepad engine\stack\.env
```

Defina `HARNESS_MODEL_PROVIDER=openai` ou `HARNESS_MODEL_PROVIDER=foundry` e substitua
todos os valores `change-me`. Para OpenAI, preencha `OPENAI_API_KEY`. Para Microsoft
Foundry, preencha `FOUNDRY_API_KEY`, `FOUNDRY_PROJECT_ENDPOINT` e os deployments
`FOUNDRY_FAST_MODEL`, `FOUNDRY_SMART_MODEL` e `FOUNDRY_EMBED_MODEL`. Regras importantes:

- `LANGFUSE_ENCRYPTION_KEY` precisa ter exatamente 64 caracteres hexadecimais;
- use senhas diferentes para os bancos, Redis, MinIO e usuário inicial do Langfuse;
- não versione `engine\stack\.env`;
- mantenha as URLs `HARNESS_*` apontando para `127.0.0.1` no uso local.

O endpoint do Foundry deve ser o endpoint do **projeto** (por exemplo,
`https://<recurso>.services.ai.azure.com/api/projects/<projeto>`), sem o sufixo
`/openai/v1`: o gateway o acrescenta internamente para os modelos de conversa. Para
embeddings, o Harness deriva do mesmo host a rota oficial
`/models/embeddings?api-version=2024-05-01-preview`, pois o endpoint de projeto não
encaminha essa operação. O deployment de embeddings precisa gerar vetores de 1536
dimensões; sem ele, a memória semântica permanece bloqueada e o Harness usa o fallback
local.

Nunca guarde a chave em `foundry-secrets.txt` ou outro arquivo de texto no projeto.
Use exclusivamente `engine\stack\.env`, que já é ignorado pelo Git. Se uma chave foi
exposta, revogue-a no portal e crie outra antes de continuar.

As variáveis públicas principais são:

| Variável | Valor local padrão | Função |
|---|---|---|
| `HARNESS_DATABASE_URL` | `postgresql://harness:...@127.0.0.1:5432/harness_memory` | conexão da memória |
| `HARNESS_LITELLM_URL` | `http://127.0.0.1:4000` | gateway de modelos; embeddings Foundry usam a rota oficial do recurso |
| `HARNESS_RERANK_URL` | `http://127.0.0.1:8080` | reranker BGE/TEI |
| `HARNESS_CODE_ROOT` | `.` | raiz para análise estrutural |
| `HARNESS_CORPUS` | `.` | corpus Markdown/TXT do fallback |
| `HARNESS_VAULT` | `.` | pasta de vault Markdown/Obsidian |

## 4. Diagnosticar e subir o ambiente

Ainda na raiz:

```powershell
harness --project . doctor
harness --project . validate
harness --project . plan
harness --project . apply --auto-approve
harness --project . status
```

O primeiro `apply` pode demorar alguns minutos: Langfuse executa migrações e o TEI
baixa o modelo BGE. O `apply` só termina depois dos healthchecks dos serviços gerenciados.

Endpoints locais:

| Serviço | Endereço | Verificação |
|---|---|---|
| LiteLLM | `http://127.0.0.1:4000` | `/health/liveliness` |
| pgvector | `127.0.0.1:5432` | conexão PostgreSQL |
| TEI/BGE | `http://127.0.0.1:8080` | `/health` e `/rerank` |
| Langfuse | `http://127.0.0.1:3000` | `/api/public/health` |
| MinIO API | `http://127.0.0.1:9090` | suporte interno do Langfuse |

Abra `http://127.0.0.1:3000` e entre com o e-mail e a senha definidos em
`LANGFUSE_INIT_USER_EMAIL` e `LANGFUSE_INIT_USER_PASSWORD`.

## Painel visual local

O painel oferece o mesmo motor da CLI em uma interface visual e não expõe a porta na
rede. Instale o extra e execute, na raiz do projeto:

```powershell
cd engine
python -m pip install -e ".[ui,dev,mcp,memory]"
cd ..
harness --project . ui
```

O navegador abre em `http://127.0.0.1:8765`. A sessão usa token efêmero; chaves e
senhas aparecem apenas como configuradas/ausentes. Salvar uma configuração não aplica
mudanças: gere o plano e confirme o `apply` no painel.

A visão geral agrupa a operação em blocos e diferencia módulos **ativos**,
**habilitados**, **inoperáveis** e **inativos**. Use o botão `i` em cada bloco ou
componente para entender sua finalidade, requisitos, impacto e próxima ação. O botão
`Demonstração desta página` usa dados simulados e nunca altera o projeto ou o Docker.
Os templates Essencial, Memória inteligente e Stack completa podem ser visualizados e
criados em uma pasta vazia escolhida pelo usuário; a criação não executa `apply`.

## 5. Indexar memória

O indexador está no projeto de demonstração e no template gerado pela CLI. Para testar
o repositório atual, carregue as variáveis da memória na sessão e execute:

```powershell
$env:HARNESS_DATABASE_URL='postgresql://harness:SUA_SENHA@127.0.0.1:5432/harness_memory'
$env:HARNESS_LITELLM_URL='http://127.0.0.1:4000'
$env:HARNESS_RERANK_URL='http://127.0.0.1:8080'
$env:LITELLM_MASTER_KEY='SUA_CHAVE_LOCAL_DO_LITELLM'

cd engine\examples\demo-project
python -m core_lib.cli memory-index 'C:\caminho\do\corpus'
cd ..\..\..
```

Use `--force` somente para reindexar todos os arquivos:

```powershell
cd engine\examples\demo-project
python -m core_lib.cli memory-index 'C:\caminho\do\corpus' --force
cd ..\..\..
```

Sem `--force`, arquivos com o mesmo caminho e hash são ignorados. Arquivos removidos do
corpus têm seus chunks órfãos excluídos do pgvector.

## 6. Consultar a memória

O contrato MCP expõe:

```text
recall(query, kind="auto", k=5)
index_memory(root=".", force=false)
```

Valores aceitos para `kind`:

- `auto`: o router escolhe o backend;
- `structural`: relações de código via AST local/Graphify opcional;
- `semantic`: pgvector + BGE, com fallback determinístico;
- `wiki`: leitura do vault Markdown.

Uma resposta semântica saudável informa `via: "pgvector+bge"`. Se algum serviço falhar,
a operação continua e pode retornar `degraded: true` e `errors`.

Para apontar a memória para seu projeto antes de iniciar o Memory MCP:

```powershell
$env:HARNESS_CODE_ROOT='C:\caminho\do\codigo'
$env:HARNESS_CORPUS='C:\caminho\dos\documentos'
$env:HARNESS_VAULT='C:\caminho\do\vault'
```

## 7. Operação diária

```powershell
# Saúde atual dos componentes
harness --project . status

# Ver alterações antes de aplicá-las
harness --project . plan

# Reconciliar a configuração
harness --project . apply --auto-approve

# Detectar divergência entre spec e state
harness --project . drift

# Parar um componente sem apagar seus dados
harness --project . destroy reranker
```

Um segundo `apply`, sem mudanças no `components.yaml`, deve resultar em `noop` e não
recriar serviços nem volumes.

## 8. Testes

Os testes rápidos não exigem Docker nem chave externa:

```powershell
cd engine
python -m pytest -q -m "not integration"
cd ..
```

A suíte integrada usa Docker e OpenAI, portanto é opt-in e pode gerar custo:

```powershell
cd engine
$env:HARNESS_RUN_INTEGRATION='1'
python -m pytest -q -m integration
cd ..
```

## 9. Parar e preservar os dados

Para parar componentes pelo harness:

```powershell
harness --project . destroy model-gateway
harness --project . destroy mem-semantic
harness --project . destroy reranker
harness --project . destroy observability
```

O provider usa `docker compose stop`, portanto os volumes permanecem. A remoção de
volumes é uma operação destrutiva separada e não faz parte do fluxo normal.

## 10. Troubleshooting

### `docker-engine FAIL`

Abra o Docker Desktop, aguarde o engine iniciar e rode `docker version` novamente.

### `segredos FAIL`

Compare `engine\stack\.env` com `engine\stack\.env.example`. Verifique campos vazios,
valores `change-me` e o tamanho da chave de criptografia do Langfuse.

### Porta ocupada

Confira o processo que usa a porta:

```powershell
Get-NetTCPConnection -State Listen | Where-Object LocalPort -In 3000,4000,5432,8080,9090
```

### TEI demora para ficar saudável

No primeiro start, aguarde o download do modelo. O cache fica no volume `tei_cache`,
então os próximos starts são mais rápidos.

### Inspecionar containers e logs

```powershell
docker compose --env-file engine\stack\.env -f engine\stack\docker-compose.yml ps
docker compose --env-file engine\stack\.env -f engine\stack\docker-compose.yml logs --tail 100 reranker
docker compose --env-file engine\stack\.env -f engine\stack\docker-compose.yml logs --tail 100 langfuse-web
```

### A busca semântica caiu para fallback

Confira, nessa ordem:

1. LiteLLM em `http://127.0.0.1:4000/health/liveliness`;
2. `HARNESS_DATABASE_URL` e a porta 5432;
3. TEI em `http://127.0.0.1:8080/health`;
4. `LITELLM_MASTER_KEY` disponível na sessão do processo de memória.

O fallback é esperado durante indisponibilidade; `degraded` e `errors` explicam a causa.
