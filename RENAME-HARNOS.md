# Rename: harnos → HarnOS (`harnos`)

**Data:** 2026-08-28

## Verificações de disponibilidade

- **npm:** `npm view harnos` → 404 (nome livre).
- **PyPI:** já confirmado livre anteriormente (ver `claude/decisao-nome-harnos.md` no projeto Claude).

## Decisões aplicadas

- `engine/pyproject.toml`: `name = "harnos"`.
- **CLI — dual entry point por uma release de transição:** `harness` e `harnos` apontam
  ambos para `harness.cli:main`. O comando `harness` será removido em release futura.
- O módulo Python continua se chamando `harness` (imports e caminhos de código não mudam).
- Identificadores funcionais preservados: `project_name: harnos` do Docker Compose,
  diretório de configuração `~/.harnos` / `%LOCALAPPDATA%\HarnOS` e o `.env`
  existente não foram alterados para não órfãozar containers/volumes/estado já criados.

## Passo restante (manual)

- Registrar os domínios **harnos.io / harnos.dev / harnos.ai** no registrador.
