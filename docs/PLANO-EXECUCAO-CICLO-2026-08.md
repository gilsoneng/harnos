# Harness — Plano de execução do ciclo de desenvolvimento

**Data:** 2026-08-28 · **Base:** auditoria ao vivo do repositório (`Downloads/harness/harness-arquitetura`) + docs do projeto Claude (09–10/08) · **Escopo:** ciclo completo — engenharia, UI, rename HarnOS, escala e preparação open-source.

---

## 1. Estado atual verificado (auditoria de 28/08)

**Nada mudou no código desde 10/08** (mtimes mais recentes: `engine/ui/src/simple.tsx` 10/08 02:23, `service.py` 10/08 01:42). Os docs do projeto refletem fielmente o estado real. Confirmado no disco:

| Item | Estado |
|---|---|
| `service.py` reconstruído (topologias/routers/benchmark) | ✅ presente, 71 KB, com `topology.py` intacto ao lado |
| U0 — camada de capacidade (`capability.py`, `capabilities.yaml`, `smoke_u0.py`) | ✅ presente, smoke 4/4 documentado |
| U1 — modo simples (`simple.tsx`, 21 KB) + enxerto no `main.tsx` | ✅ presente; **falta validação ao vivo na máquina** |
| Frentes B/C (`test_scaling_and_profiles.py`, `client_binding.py`, perfis no stack, `PERFIS-PROVEDOR.md`) | ✅ presentes |
| Suíte de testes (15 arquivos em `engine/tests/`) | ✅ presente; **última execução na máquina não confirmada** |
| Stack (`docker-compose.yml`, `litellm.yaml`, `start-litellm.sh`, `.env`/`.env.example`) | ✅ presente |

**Divergências e pendências encontradas (as "atualizações mais recentes" são estas):**

1. **🔴 O repositório NÃO está sob git** — não existe `.git`. É a mesma causa-raiz do incidente do `service.py` (perda de ~26 KB sem recuperação possível). Risco crítico ativo: qualquer sobrescrita volta a ser irreversível.
2. **🟠 `ci.yml` está desatualizado** em relação ao que o plano dá como "pronto": instala só `[dev,mcp]` (sem `memory,ui`), não roda `ruff`, não tem job `integration` opt-in e não marca `-m "not integration"`. E sem git/GitHub, CI nenhum roda de fato.
3. **✅ Rename HarnOS aplicado (2026-08-28)** — `pyproject.toml` agora usa `name = "harnos"` com dual entry point (`harness` + `harnos`); `npm view harnos` confirmado 404 (nome livre). Detalhes em `RENAME-HARNOS.md`. (Histórico: o nome anterior era `harnos`.)
4. **🟡 `foundry-secrets.txt` em texto plano na raiz** (está no `.gitignore`, mas é um arquivo solto fora do padrão `.env`).
5. **🟡 Pendências de validação ao vivo:** U1 (`&simple=1`), benchmark no painel, Ollama/TEI (hybrid/local), medição H-010 (embedding local vs. pago), suíte offline + integração na máquina.
6. **⚪ P0 de UX (8–12 sessões com usuários)** segue não realizado — o gate D-008 continua condicionando a promoção do modo simples a default.

---

## 2. Ciclo de desenvolvimento — fases, gates e critérios de saída

Ordem pensada para: primeiro eliminar o risco de perda de trabalho, depois validar o que já foi construído, só então construir coisa nova.

### Fase 0 — Fundação e higiene (fazer AGORA, ~meio dia)
1. `git init` + primeiro commit de baseline + repositório remoto (GitHub) + tag `baseline-2026-08-28`. Conferir antes que `.gitignore` cobre `.env`, `foundry-secrets.txt`, `.harness/` (cobre — verificado).
2. Migrar o conteúdo de `foundry-secrets.txt` para `engine/stack/.env` e apagar o arquivo solto (o git nasce limpo, sem segredo no histórico — pré-requisito barato para o open-source).
3. Atualizar e commitar `.github/workflows/ci.yml` na versão do plano: extras `[dev,mcp,memory,ui]`, `ruff check`, `pytest -m "not integration"`, job `integration` opt-in — e acrescentar **job Windows** (`windows-latest`) para pegar a classe de bug CRLF que já mordeu uma vez.
4. Rodar na máquina `python -m pytest -q -m "not integration"` e registrar o resultado (esperado: ≥53 verdes).

**Gate de saída:** repositório versionado com remoto, suíte offline verde na máquina, nenhum segredo fora do `.env`.

### Fase 1 — Validar o que já está construído (na máquina, ~1–2 dias)
1. **U1 ao vivo:** `npm run build` em `engine/ui` → `harness ui` (127.0.0.1:8765, nunca pelo `vite dev`) → percorrer A→F com `&simple=1`.
2. **Benchmark ao vivo no painel** (a reconstrução só teve validação offline).
3. **Frente B ao vivo:** Ollama ativo (hybrid/local), TEI servindo embeddings, teste "modo avião" do perfil local-offline.
4. **Medir H-010:** embedding local (TEI/BGE) vs. `text-embedding-3-small` em recall de fixture → decisão registrada (local vira recomendado ou não).

**Gate de saída:** telas A–F funcionam ponta a ponta; 3 perfis sobem e roteiam; decisão H-010 registrada no projeto.

### Fase 2 — Regressão de integração (Frente A, precisa Foundry + Docker)
1. Subir o stack completo e rodar `pytest -m integration` (lembrar: reranker TEI precisa aquecer — rodar só com ele `healthy`).
2. Confirmar traces no Langfuse v4 (`/api/public/v2/*`) e o fallback `degraded`.
3. Ativar o job `integration` do CI como gate opt-in reproduzível.

**Gate de saída:** integração verde reproduzível por um comando; regressão proposital é pega pelo CI.

### Fase 3 — Rename HarnOS (curto, mas antes de qualquer publicação)
1. `npm view harnos` (checagem exata pendente) e registrar domínio; se colidir, cair para o plano B `Harnsmith`.
2. Renomear: `pyproject.toml` → `harnos`, pacote, docs, script de console.
3. **Decidir o comando da CLI** (manter `harness` por familiaridade ou migrar para `harnos`) — sugestão: instalar os dois entry points por uma release de transição.

**Gate de saída:** pacote instala como `harnos`, suíte verde após o rename, nome registrado.

### Fase 4 — UI: U2 + U3 e o corte do gate D-008
1. **U2:** envolver o `main.tsx` atual como ramo "Avançado" (reposicionar, não reescrever); simples e avançado operando o mesmo estado declarativo.
2. **U3:** contract tests CLI↔painel; a11y WCAG 2.2 AA nas jornadas críticas.
3. **Corte do gate:** ou rodar as 8–12 sessões P0 (kit pronto em `docs/ux-discovery/02-user-research-kit.md`), ou registrar decisão explícita de assumir o risco e promover o modo simples a default. Não deixar o gate implícito.

**Gate de saída:** paridade CLI↔painel testada; decisão formal sobre o default do painel.

### Fase 5 — Escala e distribuição (Frente C restante)
1. Bundle plugin/marketplace instalável (`plugin.harness.yaml` já anotado; falta o tooling).
2. Conferir os caminhos globais por cliente (`~/.claude`, `~/.cursor`) e fechar a decisão de `config-propagation`.

### Fase 6 — Preparação open-source (release 0.1)
1. LICENSE + CONTRIBUTING + README público; revisar docs internas (remover referências internas/segredos/nomes internos).
2. Varredura final de segredos (o histórico git já nasce limpo pela Fase 0).
3. Publicar `harnos` no PyPI (e reservar no npm se fizer sentido); release 0.1 com changelog.

### Sequência e dependências

```
F0 (git+CI+segredos)  ─► F1 (validações na máquina) ─► F2 (integração/Foundry)
                                     │                        │
                                     ▼                        ▼
                              F3 (rename HarnOS) ─────► F4 (U2/U3 + gate) ─► F5 (escala) ─► F6 (OSS 0.1)
```

F0 não depende de nada e destrava tudo; F2 depende da chave do Foundry + Docker; F3 pode rodar em paralelo a F2; F6 é a última.

---

## 3. Melhores práticas de arquitetura (padrão do projeto — seguir sem rediscutir)

**Controle de versão e integridade**
- Tudo sob git com remoto; commits pequenos e frequentes; tag por fase concluída. Nenhum trabalho de sessão termina sem commit.
- A **máquina é a fonte da verdade**. Cópias staged na nuvem expiram: re-stagear do disco imediatamente antes de editar/commitar, sempre com guarda de mtime. Nunca editar cópia antiga (lição do incidente `service.py`).
- Lógica sensível a fim de linha deriva revisões/digests dos **bytes em disco**, nunca do conteúdo em memória; CI com matriz Linux + Windows.

**Estado e execução**
- Escrita atômica (`tmp`+rename), gravação incremental em `try/finally`, recuperação de state corrompido, locking cross-platform no `apply` — contrato já implementado; qualquer mudança nesses módulos exige teste correspondente.
- `plan` é sempre preview puro (zero mutação); mutação só via `apply` com token de plano. Conflito de revisão → 409 (`RevisionConflict`), nunca sobrescrita silenciosa.
- Idempotência como invariante: 2º `apply` = noop; `desired()` deduplica.

**Contratos e compatibilidade**
- Mudanças são backward-compatible por default; comportamento novo entra por opt-in (flag, env, perfil). Ex.: `?simple=1`, `HARNESS_CLIENT_SCOPE`, profile `local` do compose.
- Contratos estáveis: CLI `--json`, API `/api/v1`, paridade CLI↔painel garantida por contract tests. Nenhum estado exclusivo da UI — tudo representável em `components.yaml`/config.
- Perfis de provedor (managed/hybrid/local-offline) são camada **ortogonal** às capacidades e **sobrescrevem** defaults, não coexistem (P-2). Assinatura de cliente ≠ credencial de backend (P-5).

**Segredos e segurança**
- Segredos só em `.env` (validados pelo doctor, formato incluso); nunca em arquivos soltos, docs ou histórico git. `.env.example` sempre espelhando as chaves sem valores.

**Qualidade e observabilidade**
- Pirâmide de testes: offline por default (`-m "not integration"`), integração opt-in, smoke por endpoint novo (padrão `smoke_u0.py`). `ruff` limpo como pré-condição de commit.
- Traces via LiteLLM→Langfuse; limitação conhecida: embeddings do Foundry não passam pelo LiteLLM (só chat gera trace) — considerar isso ao ler métricas.
- Serviços de ML (TEI) têm aquecimento: health check `healthy` antes de qualquer suíte ou benchmark.

**Documentação e decisão**
- Decisões numeradas (P-x, D-xxx) com registro no projeto; hipóteses (H-xxx) fechadas com medição antes de virarem default.
- Docs de plano atualizados na mesma sessão em que o estado muda (este documento substitui a leitura cruzada dos anteriores como visão de ciclo).

---

## 4. Plano de correção — riscos prováveis, detecção e resposta

| # | Risco | Probabilidade × Impacto | Prevenção | Correção se ocorrer |
|---|---|---|---|---|
| R1 | Perda/sobrescrita de arquivo (sem versionamento) | Alta × Crítico — **já ocorreu** | Fase 0: git + remoto + commits frequentes | `git checkout`/`git revert`; se anteceder o git, reconstruir a partir dos módulos intactos (padrão usado no `service.py`) |
| R2 | Bug de fim de linha (CRLF vs LF) passa no Linux e quebra no Windows | Média × Alto — já ocorreu | Digests de bytes em disco; job CI `windows-latest`; `.gitattributes` com `* text=auto eol=lf` para código | Reproduzir no Windows, corrigir derivação para bytes em disco, adicionar teste de regressão |
| R3 | Cópia staged desatualizada editada na nuvem | Média × Crítico — já ocorreu | Re-stage imediato antes de editar; commit com guarda de mtime | Descartar a cópia da nuvem, re-stagear do disco, refazer o diff |
| R4 | `npm view harnos` revela colisão | Baixa × Médio | Checagem exata na Fase 3 antes de qualquer publicação | Adotar o plano B `Harnsmith` (varredura 100% limpa) |
| R5 | Suíte de integração falha por reranker frio / chave Foundry / Langfuse v4 | Média × Baixo | Aguardar TEI `healthy`; validar `.env` pelo doctor; usar `/api/public/v2/*` | Diagnóstico na ordem: doctor → health dos containers → smoke por alias (`fast`/`smart`/`embed`) → trace no Langfuse |
| R6 | `apply` concorrente ou lock stale travando execução | Baixa × Médio | Locking já implementado; stale-lock auto-removido | `HARNESS_NO_LOCK=1` como escape documentado; investigar o processo que segurou o lock |
| R7 | Promover o modo simples sem validação (violação do D-008) | Média × Alto | Flag `?simple=1` mantém default intacto; gate formal na Fase 4 | Reverter o default (1 linha no `Bootstrap`), reabrir o gate |
| R8 | `main.tsx` monolítico (64 KB) dificultando a U2 | Média × Médio | U2 apenas envolve; refatoração incremental opcional | Se travar, extrair só o roteador simples/avançado, sem tocar no resto |
| R9 | Vazamento de segredo ao abrir o código | Baixa × Crítico | Fase 0 elimina `foundry-secrets.txt` antes do 1º commit; varredura na Fase 6 | Rotacionar TODAS as chaves expostas imediatamente; reescrever histórico só se inevitável |
| R10 | Painel quebra em mutação via origin errado (5173) | Média × Baixo | Regra documentada: validar sempre por `harness ui` (8765) | Sintoma = 403 nas escritas → conferir origin, não é bug |
| R11 | Drift entre docs do projeto e código real | Média × Médio | Atualizar o doc de plano na mesma sessão; este doc como visão única | Nova auditoria de mtimes/estrutura (roteiro desta sessão) e reconciliar |

**Runbook de incidente (qualquer perda ou regressão):** 1) parar edições; 2) preservar o estado atual (copiar antes de mexer); 3) identificar a última versão boa (git, senão módulo intacto adjacente); 4) reconstruir sobre o intacto com teste cobrindo; 5) registrar causa-raiz e lição neste documento; 6) só então retomar a fase.

---

## 5. Primeiro passo concreto

Executar a **Fase 0 inteira ainda hoje** — é meio dia de trabalho, não depende de chave nem de decisão de ninguém, e elimina o único risco classificado como crítico-ativo (trabalhar 3 semanas de código sem git). Na sequência, Fase 1 valida tudo o que já foi construído antes de qualquer linha nova.
