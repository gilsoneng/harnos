# Contrato de paridade entre CLI e painel

## Princípio

CLI e painel são adaptadores do mesmo serviço de intenção. Eles devem gerar o mesmo `Intent`, o mesmo `Plan`, os mesmos checkpoints e o mesmo resultado. A paridade é semântica, não uma cópia visual.

## Objetos públicos propostos

```text
CapabilityIntent
  projectPath
  capabilities[]
  provider { type, credentialRef, deployments }
  sources[]
  clients[]
  preferences { simpleMode, resourceProfile }

ReadinessResult
  capabilityId
  status
  checks[]
  degraded
  blockers[]
  recommendedAction

OnboardingCheckpoint
  projectId
  intentRevision
  stage
  completedSteps[]
  pendingAction
```

Valores de segredo nunca pertencem a esses objetos; apenas referências de variável de ambiente.

## Matriz de equivalência

| Intenção | Painel | CLI proposta | Motor comum | Resultado esperado |
|---|---|---|---|---|
| Criar guiado | Assistente inicial | `harness init` | `OnboardingService` | Intenção + preview |
| Criar automatizado | Importar intenção | `harness init --preset second-brain --provider foundry --client codex --non-interactive` | `IntentService` | Mesmo plano |
| Retomar | Banner “Continuar configuração” | `harness onboard --resume` | `CheckpointService` | Mesma etapa pendente |
| Listar capacidades | Catálogo | `harness capability list` | `CapabilityCatalog` | Mesmo catálogo/estado |
| Ativar | Card “Adicionar” | `harness capability enable semantic-search` | `IntentPlanner` | Preview, não mutação |
| Preparar | Confirmar plano | `harness apply <plan-id>` | `ApplicationService` | Job idempotente |
| Testar | Checklist de prontidão | `harness capability test second-brain` | `ReadinessService` | Mesmos checks |
| Indexar | Fluxo guiado | `harness memory index <path>` | `MemoryService` | Mesmas métricas |
| Consultar | Console com exemplo | `harness memory recall "pergunta"` | `MemoryService` | Mesmos backends/erros |
| Conectar cliente | Assistente e preview | `harness client connect codex` | `ClientIntegrationService` | Backup + teste |
| Diagnosticar | Ação contextual | `harness doctor --fix-preview` | `DoctorService` | Mesmos bloqueios/remediações |

## Comportamento interativo da CLI

```text
> harness init

O que você quer adicionar?
  ● Segundo cérebro — memória completa para seu agente (recomendado)
  ○ Gerenciador de contexto — instruções e código relevante
  ○ Busca semântica — encontre documentos por significado

Projeto: C:\projetos\meu-app        ✓ detectado
Provedor: Microsoft Foundry          ✓ credencial válida
Conhecimento: .\docs                 ✓ 42 arquivos
Cliente: Codex                       ✓ detectado

Serão preparados 7 módulos. Download estimado: 4–7 GB.
Nenhum volume será removido. Ver detalhes? [s/N]
Preparar agora? [S/n]
```

## Regras de contrato

1. Todo comando mutável aceita `--dry-run` e produz um plano revisionado.
2. `--non-interactive` falha antes de mutar se faltar valor obrigatório.
3. `--json` usa schema versionado, não contém ANSI e passa pelo redactor.
4. O painel não chama subprocessos da CLI; ambos chamam o mesmo pacote Python.
5. Um checkpoint criado na CLI aparece no painel e vice-versa.
6. Texto pode variar, mas IDs de capacidade, estado, blocker e ação permanecem iguais.
7. Conflito de revisão retorna a mesma categoria e as mesmas opções de recuperação.
8. Testes de contrato executam pares de entradas equivalentes e comparam planos normalizados.

## Migração dos comandos atuais

- `doctor`, `validate`, `plan`, `apply`, `status` permanecem compatíveis.
- `init --template starter` continua funcionando, mas deixa de ser o caminho recomendado.
- Novos comandos de capacidade são aditivos.
- O modo avançado pode continuar expondo nomes de componentes; o modo simples usa IDs de capacidade.

