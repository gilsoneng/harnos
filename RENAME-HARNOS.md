# Rename: nome antigo → HarnOS (`harnos`)

**Data:** 2026-08-28

## Verificações de disponibilidade

- **npm:** `npm view harnos` → 404 (nome livre).
- **PyPI:** já confirmado livre anteriormente (ver `claude/decisao-nome-harnos.md` no projeto Claude).

## Decisões aplicadas

- `engine/pyproject.toml`: `name = "harnos"`.
- **CLI — dual entry point por uma release de transição:** `harness` e `harnos` apontam
  ambos para `harness.cli:main`. O comando `harness` será removido em release futura.
- O módulo Python continua se chamando `harness` (imports e caminhos de código não mudam).
- Identificadores funcionais (2026-12-08): o projeto do Docker Compose passou a `harnos`
  (`project_name: harnos`) e o diretório de configuração a `~/.harnos` /
  `%LOCALAPPDATA%\HarnOS`. Volumes e estado criados com o nome antigo não são reaproveitados
  automaticamente: suba a stack de novo com `harness apply` e recrie as chaves.

## Passo restante (manual)

- Registrar os domínios **harnos.io / harnos.dev / harnos.ai** no registrador.
