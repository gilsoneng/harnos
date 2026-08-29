# Plano de correção e melhoria — HarnOS

**Autor da análise:** revisão técnica assistida (Claude, modelo `claude-opus-4-8`)
**Data:** 2026-08-08
**Escopo analisado:** `harness-arquitetura/` — motor IaC (`engine/harness`), providers, CLI, UI (Python + React/Vite), stack Docker (LiteLLM/pgvector/TEI-BGE/Langfuse), promoção Pulumi, docs e testes.
**Base da análise:** leitura do código + execução real da suíte no ambiente Linux (Python 3.11), `validate`, e um ciclo `apply → plan → drift → destroy` ponta a ponta em recursos de arquivo.

---

## 1. Resumo executivo

O Harness está em **estado melhor do que os documentos de status sugerem**. O núcleo do motor IaC (grafo `provides/consumes`, plan/apply, state, drift, teardown) é sólido e foi verificado funcionando. O que falta para chegar a uma **"arquitetura de Harness confiável"** — o objetivo declarado do projeto — se divide em três frentes:

1. **Corrigir a malha de confiança** (CI que não roda de verdade, `apply` que perde state em falha parcial, leitura de state sem proteção). São bugs que só aparecem quando algo dá errado — exatamente quando a confiabilidade importa.
2. **Fechar o vão entre especificação e implementação** (a SPEC promete comandos e flags que a CLI não tem).
3. **Validar as integrações reais** (o stack completo LiteLLM/pgvector/BGE/Langfuse e a config MCP dos 4 clientes nunca foram exercidos de ponta a ponta — só offline).

A recomendação é executar em ordem: **primeiro estabilizar (Fase 0)**, depois **fechar contratos (Fase 1)**, depois **provar as integrações (Fase 2)** e por fim **endurecer para escala (Fase 3)**. Nada de reescrita — o desenho está certo; o trabalho é de acabamento e prova.

### O que foi verificado funcionando

| Verificação | Resultado |
|---|---|
| Suíte offline (`pytest -m "not integration"`) | **38 passaram**, 0 falhas |
| `validate` do catálogo raiz | OK — 15 componentes, grafo consistente |
| `validate` do template `starter` | OK — 10 componentes, grafo consistente |
| `apply` idempotente | 2º `plan` = tudo `noop` (sem recriação) |
| Detecção de drift | edição manual de `.cursor/mcp.json` detectada como `update / drift (editado fora)` |
| Teardown em cascata | desligar `tools-mcp` reescreveu os 4 configs de cliente e removeu o recurso |

---

## 2. Achados (por severidade)

### 🔴 Alto — comprometem a confiabilidade

**A1. CI nunca roda verde como está configurado.**
`.github/workflows/ci.yml` instala `pip install -e ".[dev,mcp]"` e roda `python -m pytest -q` (a suíte inteira, sem filtro de marcador). Mas `tests/test_ui.py` importa `fastapi` (extra `ui`) e o indexador importa `psycopg` (extra `memory`) — nenhum dos dois é instalado. Resultado: erro de coleta e CI vermelho, ou pior, um verde enganoso se a coleta for silenciada. **A rede de segurança que deveria pegar regressões não está armada.**
→ *Correção:* instalar `".[dev,mcp,memory,ui]"`, rodar `pytest -q -m "not integration"`, e adicionar um job opt-in separado para `integration`.

**A2. `apply` perde o rastro em falha parcial.**
Em `engine.py::reconcile`, `save_state()` só é chamado **uma vez, ao final do laço** (linha 128). Se um provider levanta `RuntimeError` no meio — por exemplo um serviço que não fica saudável no prazo (`service.py` levanta "não ficou saudável") — a exceção sobe antes do `save_state`, e **todos os recursos já aplicados naquele run não são gravados no state**. O próximo `plan` os verá como `create` de novo, e um serviço meio-subido fica invisível ao motor. Isso é o oposto do que a própria ADR promete ("nada de aplicação parcial silenciosa").
→ *Correção:* gravar state incrementalmente (após cada recurso) ou em `try/finally` que persiste o que já foi aplicado; registrar o recurso que falhou com `health: failed`.

**A3. `load_state` quebra com state corrompido.**
`state.py::load_state` faz `json.loads(...)` sem tratamento. Um `.harness/state.json` truncado (queda de energia, disco cheio no meio de um write) faz **qualquer** comando (`plan`, `status`, `drift`) abortar com traceback, sem caminho de recuperação.
→ *Correção:* `try/except` com mensagem clara + backup do arquivo corrompido (`state.json.corrupt`) e opção de recomeçar; escrita atômica (write-tmp-then-rename) em `save_state`.

**A4. As integrações reais nunca foram exercidas.**
`STATUS_REPORT.md`, `VALIDATION.md` e `WHAT_I_NEED_FROM_YOU.md` confirmam: a suíte `integration` (apply saudável e idempotente do stack, indexação real, consulta pgvector+BGE, trace no Langfuse, fallback com reranker parado) **nunca rodou** — faltava Docker + `OPENAI_API_KEY`. Para um projeto cujo nome é "arquitetura confiável", o caminho crítico está não-provado.
→ *Correção:* rodar o stack de verdade uma vez com o provedor escolhido (OpenAI ou Microsoft Foundry), capturar o resultado, e transformar em gate de CI opt-in (ver Fase 2). No Foundry, validar separadamente os deployments de chat e de embeddings.

### 🟠 Médio — vão entre spec e implementação, e robustez

**M1. Comandos/flags prometidos na SPEC e ausentes na CLI.**
`iac/SPEC-harness-iac.md` §3 lista `harness apply <id>` (aplicar só um componente e dependentes), `--target <id>`, `--json` e `--var-file`. A CLI (`cli.py`) implementa apenas `destroy <id>` e `--auto-approve`. Quem seguir a SPEC vai bater em comando inexistente.
→ *Correção:* implementar `--target`, `--json` (saída de plan/status estruturada — essencial para automação e para a própria UI) e `--var-file`; ou marcar explicitamente como "não implementado (v1)" na SPEC. Alinhar spec e código.

**M2. Efeito colateral escondido em `desired()`.**
`mcp_server.py::desired` faz `ctx.mcp_servers.append(...)` — uma função "pura" (que a SPEC §5 chama de `render`) mutando o contexto. Funciona hoje só porque `_resources()` garante a ordem topológica e os `client_binding` vêm depois. É frágil: qualquer refatoração que chame `desired` fora de ordem, em paralelo, ou duas vezes, corrompe a config de cliente silenciosamente.
→ *Correção:* separar a coleta de servidores MCP em um passo explícito antes de renderizar os `client_binding`, em vez de depender do efeito colateral de `desired`.

**M3. `doctor` não valida o que a doc exige.**
A doc (`02-COMO-USAR.md`) diz que `LANGFUSE_ENCRYPTION_KEY` precisa ter exatamente 64 hex; `doctor` só checa se a variável está "preenchida e diferente de change-me". Segredos malformados passam no preflight e só quebram no `docker compose up` — tarde demais.
→ *Correção:* validar formato (comprimento/hex) das chaves críticas no `doctor`; checar também colisão de portas com serviço já de pé (hoje porta ocupada vira só `warn`).

**M4. Modelos do LiteLLM parecem incorretos.**
`stack/litellm.yaml` referencia `openai/gpt-5-mini` e `openai/gpt-5.6-sol`. O segundo, em especial, não corresponde a nenhum identificador de modelo OpenAI conhecido e provavelmente quebra o roteamento real (o `fast`/`smart`/`embed` são os apelidos que a memória e as ferramentas consomem).
→ *Correção:* verificar os identificadores de modelo vigentes e fixá-los; adicionar um teste de fumaça que faz uma chamada trivial a cada apelido (`fast`, `smart`, `embed`) no gate de integração.

**M5. Sem lint/type gate, apesar de o código pedir.**
Há `# noqa: S603/S310` espalhados (convenção de ruff/bandit), mas não há configuração de ruff nem passo de lint no CI. `pyflakes` já acusa imports mortos em `ui/service.py` (`difflib`, `..state.load_state`). O `pyproject` declara `asyncio_default_fixture_loop_scope` que o pytest atual reporta como opção desconhecida (config morta / dependência ausente).
→ *Correção:* adicionar `ruff` (+ opcional `mypy`) e um passo de lint no CI; limpar imports mortos e a config de pytest órfã.

### 🟡 Baixo — higiene e empacotamento

**H1. Ainda não é um repositório git, e `node_modules/` não está ignorado.**
Não há `.git/` na árvore, embora a estratégia declarada seja "git = fonte da verdade". E `engine/ui/node_modules/` (476 entradas) **não** está no `.gitignore` — quando o repo for inicializado, vai inchar. O `.gitignore` atual cobre `.env`, `.harness/`, `__pycache__`, `.pyc`, caches de pytest e egg-info (bom), mas falta `node_modules/` e `*.tsbuildinfo`.
→ *Correção:* `git init`, adicionar `**/node_modules/` e `*.tsbuildinfo` ao `.gitignore`, primeiro commit limpo.

**H2. `config-propagation` é um componente que não faz nada.**
Declarado como `external` (add-mcp), mas o `ExternalProvider` só valida credencial — a propagação real de config já é feita pelos `client_binding` sintéticos. O componente é decorativo e confunde (aparece no grafo como se fizesse trabalho).
→ *Correção:* remover, ou convertê-lo num provider real que de fato rode `add-mcp` para configs globais (`~/.claude`, `~/.cursor`), que é o único caso que os `client_binding` locais não cobrem.

**H3. Bindings de cliente só cobrem escopo de projeto.**
`client_binding.py` escreve `.mcp.json`, `.cursor/mcp.json`, `.codex/config.toml`, `opencode.json` — todos relativos ao projeto. Não há suporte a config global por usuário (`~/.claude/settings.json`, que a própria SPEC §5 menciona). E o formato de cada cliente precisa ser verificado contra a versão atual de cada um (é o cerne da proposta de portabilidade — se um schema mudou, a interop quebra silenciosa).

---

## 3. Plano de correção e melhoria (por fases)

Cada fase é auto-contida e deixa o Harness em estado utilizável. Ordem pensada para atacar risco antes de recurso.

### Fase 0 — Estabilizar a rede de confiança *(correção; ~1–2 dias)*

Objetivo: quando algo quebrar, o Harness te avisa em vez de mentir.

- Corrigir o CI (**A1**): extras corretos + `-m "not integration"` + job `integration` opt-in.
- Persistência de state resiliente (**A2, A3**): escrita atômica, gravação incremental por recurso, recuperação de state corrompido.
- Adicionar `ruff` + passo de lint; limpar imports mortos e config de pytest órfã (**M5**).
- `git init` + `.gitignore` completo + primeiro commit limpo (**H1**).
- **Pronto quando:** CI verde de verdade num push limpo; um `apply` interrompido no meio deixa state coerente; lint zera.

### Fase 1 — Fechar os contratos *(correção + melhoria; ~2–3 dias)*

Objetivo: o que a SPEC promete, a CLI entrega — e o motor fica robusto a refatoração.

- Implementar `--json` em `plan`/`status`/`drift` e `--target <id>` (**M1**). `--json` também destrava a UI e automações.
- Reescrever a coleta de servidores MCP como passo explícito, tirando o efeito colateral de `desired` (**M2**).
- Endurecer o `doctor`: validação de formato de segredos, checagem de porta ocupada vs. serviço próprio já de pé (**M3**).
- Sincronizar SPEC ↔ código: o que não for implementado agora entra como "planejado (v2)" explícito.
- **Pronto quando:** seguir a SPEC ao pé da letra não bate em comando inexistente; `harness plan --json` alimenta a UI.

### Fase 2 — Provar as integrações reais *(o coração da "confiabilidade"; ~2–4 dias, precisa de Docker + chave)*

Objetivo: sair do "passa offline" para "o stack real sobe, conversa e é observável".

- Subir o stack completo uma vez (LiteLLM, pgvector, TEI/BGE, Langfuse v4) e rodar a suíte `integration`; corrigir o que aparecer.
- Verificar e fixar os identificadores de modelo do LiteLLM + teste de fumaça por apelido `fast`/`smart`/`embed` (**M4**).
- Provar o caminho de memória fim-a-fim: indexar corpus real → `recall` semântico retorna `via: pgvector+bge` → derrubar o reranker e confirmar `degraded: true` com fallback.
- Confirmar que traces chegam ao Langfuse.
- **Verificar os 4 bindings de cliente contra o schema atual de cada cliente** (Claude Code, Codex, Cursor, OpenCode) — é a promessa central de portabilidade (**H3**).
- Transformar tudo isso num gate de CI opt-in (com serviços em container no runner).
- **Pronto quando:** existe um registro reproduzível de "apliquei do zero, o stack subiu saudável, a memória respondeu, o trace apareceu" — e um comando único reexecuta essa prova.

### Fase 3 — Endurecer para escala e distribuição *(melhoria; sob demanda)*

Objetivo: o Harness como produto interno reutilizável, seguro para vários projetos/equipes.

- Locking de state (a própria ADR marca como custo herdado) para evitar `apply` concorrente corrompendo o arquivo.
- Bindings de escopo global por usuário (`~/.claude`, `~/.cursor`) e decisão sobre `config-propagation` (**H2, H3**).
- Empacotar tronco + módulos como plugin/marketplace interno (Fase 4 do `EXECUTION_PLAN` original) e onboarding de projeto novo = `harness apply` a partir de template.
- Ligar sob demanda os módulos transversais hoje desligados: `sandbox` (E2B), `guardrails`, `mcp-registry`.
- Fechar as decisões em aberto E1–E8 do `EXPLORATION_AND_DECISIONS.md` que ainda travam fases.
- **Pronto quando:** uma equipe nova instala e roda `harness apply` para receber o harness padronizado, com governança e sem corrida de state.

---

## 4. Roadmap priorizado (resumo)

| Prioridade | Item | Fase | Esforço | Risco se ignorado |
|---|---|---|---|---|
| P0 | CI real (A1) | 0 | baixo | regressões passam despercebidas |
| P0 | State resiliente (A2, A3) | 0 | médio | apply parcial corrompe o motor |
| P1 | Lint + git init (M5, H1) | 0 | baixo | dívida técnica silenciosa |
| P1 | `--json`/`--target` (M1) | 1 | médio | spec fura, UI/automação travam |
| P1 | Tirar efeito colateral de `desired` (M2) | 1 | baixo | config de cliente corrompe em refactor |
| P1 | `doctor` valida segredos/portas (M3) | 1 | baixo | falha só no `up`, tarde demais |
| P2 | Stack real + suíte integração (A4) | 2 | alto* | caminho crítico não-provado |
| P2 | Modelos LiteLLM (M4) | 2 | baixo | roteamento real quebrado |
| P2 | Verificar 4 bindings de cliente (H3) | 2 | médio | promessa de portabilidade fura |
| P3 | Locking, escopo global, plugin, módulos (Fase 3) | 3 | alto | limita escala/reuso |

\* alto principalmente por depender de Docker + `OPENAI_API_KEY` e do tempo de subida do stack (Langfuse migra, TEI baixa modelo).

---

## 5. Métricas de sucesso (o que "confiável" passa a significar)

- **CI:** verde reproduzível num push limpo; regressão introduzida de propósito é pega.
- **Recuperação:** `apply` interrompido no meio → `plan` seguinte descreve corretamente o que falta, sem recriar o que já subiu.
- **Integração:** um comando único sobe o stack do zero, prova memória (`via: pgvector+bge`), prova fallback (`degraded`) e prova trace no Langfuse.
- **Interop:** os 4 clientes recebem config válida verificada contra o schema atual de cada um (meta 4/4).
- **Spec = código:** seguir a SPEC não bate em nada não-implementado.

---

## 6. Decisões que preciso de você para seguir

1. **Onde executar a Fase 2 (integrações reais)?** Ela precisa de Docker + `OPENAI_API_KEY`. Opções: (a) você roda localmente no Windows com Docker Desktop e me passa os logs; (b) eu monto e rodo o stack aqui no ambiente de nuvem (a chave nunca deve ir por chat — usaríamos um segredo/variável); (c) adiar a Fase 2 e entregar Fases 0–1 primeiro.
2. **Ordem de entrega:** começo já pela Fase 0 (estabilizar), ou você quer que eu priorize outra coisa?
3. **Escopo de cliente:** manter só config de projeto por enquanto, ou já incluir config global por usuário (`~/.claude`, `~/.cursor`) na Fase 1?
4. **Verificação de modelos/schemas:** posso pesquisar os identificadores de modelo OpenAI vigentes e os schemas atuais dos 4 clientes agênticos para embasar M4 e H3?

Assim que você confirmar, começo a implementação pela fase escolhida — sempre deixando os testes verdes a cada passo.
