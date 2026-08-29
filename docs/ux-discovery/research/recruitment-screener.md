# Screener de recrutamento — sessões de descoberta do Harness

Instrumento para triar e agendar 8–12 participantes das sessões moderadas (ver `02-user-research-kit.md`). Uso interno do recrutador.

## Objetivo da amostra

O estudo avalia se **o produto comunica o caminho certo**, não o conhecimento técnico do participante. Buscamos diversidade de familiaridade com Docker e clientes de IA.

### Quotas (8–12 participantes)

| Segmento | Alvo | Critério |
|---|---:|---|
| S1 · Dev individual, novo no Harness | 4–5 | Usa Codex/Claude Code/Cursor/OpenCode semanalmente; nunca usou o Harness |
| S2 · Dev familiar com Docker/ML | 2–3 | Já usou ZenML/Dify/Open WebUI/AnythingLLM ou banco vetorial/embeddings |
| S3 · Dev com pouca familiaridade com Docker | 2 | Usa cliente de IA, mas mexe pouco com Docker |
| S4 · Mantenedor / plataforma | 2 | Público secundário: mantém presets, módulos, compatibilidade |

**Regra de viés:** no máximo metade da amostra pode ter participado do desenvolvimento do produto.

## Perguntas de triagem

1. Qual sistema operacional você usa para desenvolvimento? *(alvo: Windows 11; registrar outros)*
2. Quais clientes de IA você usa semanalmente? *(Codex, Claude Code, Cursor, OpenCode, outro)*
3. Com que frequência você usa Docker? *(diário / às vezes / raramente / nunca)*
4. Você já configurou banco vetorial, embeddings ou MCP? *(sim/não; descreva)*
5. Você já usou ZenML, Dify, Open WebUI, AnythingLLM ou produto semelhante? *(quais)*
6. Você tem permissão para instalar software e iniciar o Docker Desktop na máquina de teste? *(sim/não)*

### Chave de segmentação

- Q3 = raramente/nunca → candidato a **S3**.
- Q4 = sim ou Q5 com ferramentas de ML → candidato a **S2**.
- Papel de manutenção/plataforma → **S4**.
- Demais devs individuais com cliente semanal e sem Harness → **S1**.

## Logística

- Sessão de **60 min**, remota ou presencial, com gravação (mediante consentimento — ver termo).
- **Projeto e credenciais de teste revogáveis** — nunca pedir chave pessoal não revogável.
- Ambiente de referência: máquina **Windows 11** com Docker Desktop instalável.
- Incentivo: *(preencher conforme política da organização)*.

## Tracker de recrutamento

| ID | Segmento | SO | Clientes | Docker | Já usou Harness? | Participou do dev? | Agendado | Status |
|---|---|---|---|---|---|---|---|---|
| P01 | | | | | | | | |
| P02 | | | | | | | | |
| P03 | | | | | | | | |
| P04 | | | | | | | | |
| P05 | | | | | | | | |
| P06 | | | | | | | | |
| P07 | | | | | | | | |
| P08 | | | | | | | | |
| P09 | | | | | | | | |
| P10 | | | | | | | | |
| P11 | | | | | | | | |
| P12 | | | | | | | | |

Status: `convidado` → `agendado` → `realizado` → `sintetizado`. Guardar a relação ID↔identidade **fora do repositório**.
