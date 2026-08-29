# Handoff

## Retomada operacional no Windows

1. Copie `engine/stack/.env.example` para `engine/stack/.env` e substitua os segredos.
2. Inicie o Docker Desktop e espere `docker version` apresentar Client e Server.
3. Rode `harness --project . doctor`; não prossiga com itens `FAIL`.
4. Rode `harness --project . apply --auto-approve` e depois `status`.
5. Indexe o corpus com `python -m core_lib.cli memory-index CAMINHO`.

O teardown usa `docker compose stop` e preserva volumes. Remover volumes continua sendo
uma operação separada e explicitamente autorizada.

## Para quem recebe
Este pacote descreve um harness portátil que roda **dentro** de Claude Code, Codex, Cursor
e OpenCode. Você não vai construir um agente do zero — vai construir **ferramentas (MCP + CLI),
instruções (AGENTS.md) e um subsistema de memória (Memory MCP)** que esses clientes consomem.

## Leia nesta ordem
1. `ARCHITECTURE.md` — o quadro geral e o fluxo de uma chamada.
2. `components.yaml` — o que está ligado/desligado e o contrato de cada peça.
3. `EXECUTION_PLAN.md` — por onde começar.
4. `EXPLORATION_AND_DECISIONS.md` — o que ainda precisa ser decidido (E1–E8).

## Contrato entre componentes (a regra de ouro)
Cada componente em `components.yaml` declara `provides` e `consumes`. **Ligar/desligar/trocar
uma peça é seguro se, e somente se, o `provides` continuar casando com o `consumes` de quem
depende dela.** Antes de mexer, confira a cadeia:

```
sources → (mem-structural | embeddings→mem-semantic←reranker | mem-wiki) → memory-mcp → core-lib
core-lib → model-gateway
core-lib → tools-mcp / tools-cli → clientes (via AGENTS.md)
transversal (observability, registry, sandbox, guardrails) envolve tudo
```

## Invariantes que não podem ser quebradas
- Nada essencial na camada `opcional-por-cliente`. Se quebrar ao desligar Skills/subagentes,
  a lógica está no lugar errado.
- Toda chamada de LLM feita por ferramentas passa pelo `model-gateway` — nunca provedor fixo.
- Colunas/entradas do MCP localizadas por **nome/contrato**, não por posição.
- Tudo que é determinístico vive na `core-lib` (código), não no prompt.

## Definição de pronto (por componente)
- Tem entrada em `components.yaml` com `provides`/`consumes` e `disable_impact`.
- Funciona nos 4 clientes OU está declarado como `opcional-por-cliente`.
- É observável no Langfuse (quando `observability.enabled: true`).
- Pode ser desligado sem quebrar os vizinhos (teste o `disable_impact`).

## Riscos herdados (ver detalhe em EXPLORATION_AND_DECISIONS.md)
- Config MCP difere por cliente (imposto de portabilidade) — mitigado por `add-mcp`.
- Prompt caching é por fornecedor — não criar dependência.
- Maturidade de MCP varia entre clientes (Claude Code é o mais rodado).
