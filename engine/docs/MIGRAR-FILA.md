# Migrar a fila (FILA.md) para o quadro de tarefas

Hoje o trabalho anda por um arquivo `FILA.md` lido a cada 5 minutos por um `/loop` do Claude Code.
O quadro (`ledger/`) faz o mesmo com regras por script: teto de custo por cartão, aprovação antes de
executar, bloqueio de dado privado e um log por execução. Os dois podem rodar juntos durante a
transição; **quem desliga o `/loop` é você, depois de ver o quadro funcionando.**

## Como uma linha vira cartão

| FILA.md | Cartão (`ledger/cards/T0001.md`) |
|---|---|
| `- [ ] HarnOS 03: quadro de tarefas...` | `status: novo`, `requer_aprovacao: true` |
| texto antes do primeiro `:` | `titulo` |
| linha inteira | `objetivo` |
| caminho do FILA.md | `insumos` (o executor ganha leitura da pasta com `--add-dir`) |
| `[x]`, `[~]`, `[!]` | ignoradas (já feitas, em andamento ou paradas) |

Os critérios de pronto, a pasta e o teto não estão na linha: o cartão importado nasce com
`pasta: .`, `teto_usd: 0.5` (ou `--teto`) e precisa de aprovação. Antes de aprovar, abra o cartão e
preencha `pronto_quando`, `pasta` e `insumos` (o arquivo de instruções da tarefa, por exemplo).

## Comandos

```bash
cd ~/Downloads/harness/harness-arquitetura
H=engine/.venv/bin/harness
$H --project . tasks import-fila ~/Documents/claude-vscode/FILA.md --teto 0.5
$H --project . tasks list                 # cartões novos
$H --project . tasks show T0001           # conferir e editar ledger/cards/T0001.md se precisar
$H --project . tasks approve T0001        # libera para o despachante
$H --project . dispatch once              # executa um passo e para
$H --project . dispatch run               # laço a cada 60 s (Ctrl+C para parar)
```

A importação **não altera** o FILA.md e é idempotente: rodar de novo só cria cartões para linhas
`- [ ]` novas.

## Depois de ver funcionando

1. Rode o despachante de forma contínua (opcional): `engine/stack/systemd/harnos-dispatcher.service`
   tem as instruções (`systemctl --user enable --now harnos-dispatcher.service`).
2. Pare o `/loop` no Claude Code (`CronDelete` do job ou feche a sessão).
3. Novas tarefas entram com `harness tasks new` (ou pelo painel) em vez do FILA.md.
