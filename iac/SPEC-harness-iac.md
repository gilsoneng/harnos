# SPEC — harness-iac

Especificação da ferramenta `harness` (plan/apply). Implementa o "loop" do
`../components.yaml`. Ver decisão em `ADR-001-harness-iac.md`.

## 1. Modelo conceitual

- **Componente** = um recurso gerenciado (já vive em `components.yaml`).
- **Tipo de recurso** = como o componente é aplicado. O motor sabe planejar/aplicar por tipo.
- **Módulo** = a implementação de um tipo (código do provider + template de config).
- **Provider de cliente** = módulo que sabe escrever a config MCP de um cliente específico.
- **State** = o que está de fato aplicado, para diff e teardown.

Regra invariante: **`provides` casa com `consumes`** define o grafo. Aplicar respeita a
ordem topológica; destruir respeita a ordem inversa.

## 2. Tipos de recurso

| type | exemplos | o que o apply faz |
|---|---|---|
| `instruction_file` | AGENTS.md, CLAUDE.md | renderiza e escreve o arquivo |
| `mcp_server` | tools-mcp, memory-mcp, mem-* | sobe o processo/serviço MCP e expõe endpoint |
| `client_binding` | claude-code, cursor, codex, opencode | escreve a config MCP no formato do cliente |
| `service` | LiteLLM, Langfuse, Vector DB, E2B | garante o serviço de pé + healthcheck |
| `external` | Composio, Cohere, OpenRouter | valida credencial/endpoint (não provisiona) |

Cada componente do `components.yaml` ganha um campo `type` (ver §6). O `disable_impact`,
`tool`, `alternatives`, `provides`, `consumes` já existentes continuam válidos.

## 3. CLI

```
harness validate        # schema + grafo (provides/consumes resolvível, sem ciclos)
harness plan            # diff entre desejado (enabled) e state+realidade; dry-run
harness apply           # aplica o plan em ordem topológica; atualiza state
harness apply <id>      # aplica só um componente e seus dependentes
harness destroy <id>    # remove um componente (equivale a enabled:false + apply)
harness status          # estado atual + healthchecks
harness drift           # só detecta desvios entre state e realidade
```

Flags: `--project`, `--var-file`, `--auto-approve`, `--target <id>`, `--json`.

Padrão seguro: `apply` mostra o plan e **pede confirmação** salvo `--auto-approve`.

## 4. State file

`.harness/state.json` (por projeto; não versionar segredos):

```json
{
  "version": 1,
  "project": "meu-projeto",
  "resources": {
    "tools-mcp": {
      "type": "mcp_server",
      "config_hash": "sha256:…",
      "outputs": { "endpoint": "stdio://tools", "pid": 4821, "port": null },
      "health": "ok",
      "last_applied": "2026-08-01T12:00:00Z"
    },
    "client_binding:cursor": {
      "type": "client_binding",
      "config_hash": "sha256:…",
      "outputs": { "path": ".cursor/mcp.json" },
      "health": "ok",
      "last_applied": "2026-08-01T12:00:01Z"
    }
  }
}
```

`config_hash` = hash da config renderizada; base da detecção de drift e de no-op.

## 5. Contrato de provider (interface do módulo)

Cada tipo/provider implementa 5 funções puras + 1 efeito:

```python
def render(desired: dict, inputs: dict) -> RenderedConfig: ...   # desejado → config concreta
def read(resource_id: str) -> RenderedConfig | None: ...          # lê realidade atual
def diff(current, rendered) -> Change: ...                        # create|update|delete|noop
def apply(change) -> Outputs: ...                                 # efeito colateral idempotente
def healthcheck(outputs) -> Health: ...                           # ok|degraded|down
def destroy(resource_id, state) -> None: ...                      # teardown limpo
```

O **provider de cliente** é só um `render`/`read`/`apply` especializado no formato de config:

| cliente | caminho | chave raiz | forma |
|---|---|---|---|
| claude-code | `.mcp.json` / `~/.claude/settings.json` | `mcpServers` | command+args |
| cursor | `.cursor/mcp.json` | `mcpServers` | command+args |
| codex | config (TOML) | seção mcp | command+args |
| opencode | `opencode.json` | `mcp` | type local/remote, command array |

Um `mcp_server` habilitado gera automaticamente um `client_binding` por cliente ativo.

## 6. Schema estendido do componente

Acréscimo mínimo ao `components.yaml` (retrocompatível). Exemplo:

```yaml
- id: memory-mcp
  layer: memoria
  role: Fachada de memória exposta como MCP
  enabled: true
  type: mcp_server          # NOVO — tipo de recurso
  tool: memory MCP próprio
  provides: [memory-mcp]
  consumes: [mem-structural, mem-semantic, mem-wiki]
  module:                   # NOVO — implementação/apply
    start: "python -m harness.memory_mcp"
    transport: stdio
    healthcheck: "mcp ping memory-mcp"
    inputs:                 # ligações resolvidas do grafo
      structural: "${mem-structural.endpoint}"
      semantic:   "${mem-semantic.endpoint}"
  disable_impact: "Agente perde memória entre sessões."
```

Interpolação `${id.output}` resolve saídas de outro componente — é assim que o motor
**faz as integrações** entre peças automaticamente.

## 7. Algoritmo de reconciliação (`apply`)

1. `load(components.yaml)` → filtra `enabled: true` = **desejado**.
2. `validate`: resolve `provides`/`consumes`; erro se dependência ausente ou ciclo.
3. `load(state.json)` = **atual**; para cada recurso, `read()` a realidade (drift).
4. Para cada recurso: `render()` → `config_hash`; compara com state → `create|update|delete|noop`.
5. Ordena por dependência (topo-sort do DAG).
6. Aplica na ordem: `apply(change)` idempotente → `healthcheck()`. Falha aborta e reporta;
   nada de aplicação parcial silenciosa.
7. Escreve `state.json` com outputs + health.
8. Recursos em state mas ausentes do desejado (ex.: `enabled:false`) → `destroy()` em ordem inversa.

`plan` = passos 1–5 sem executar 6–8 (dry-run com relatório).

## 8. Healthchecks (por tipo)
- `instruction_file`: arquivo existe e bate com o hash.
- `client_binding`: config do cliente contém a entrada correta (pega edição manual).
- `mcp_server`: `mcp ping` responde.
- `service`: endpoint responde (LiteLLM `/health`, Langfuse `/api/health`, etc.).
- `external`: credencial válida (chamada leve autenticada).

## 9. Segredos
- Nunca em `state.json` nem no `components.yaml`. Referência por `${env:NAME}` ou secret
  manager. State guarda só hash/outputs não-sensíveis.

## 10. Não-objetivos (fronteira)
- Não executa o loop do agente, não roteia memória em request-time, não faz inferência.
- Não substitui observabilidade (Langfuse) nem registry (Composio) — os provisiona.
