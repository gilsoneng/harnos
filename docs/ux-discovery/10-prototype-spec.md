# Especificação dos protótipos

## Escopo

Protótipos de baixa e média fidelidade para validar fluxo, linguagem, hierarquia e confiança. Não executam Docker, não escrevem arquivos e não validam credenciais reais.

## Protótipo A — primeiro acesso

```text
┌─────────────────────────────────────────────────────────────┐
│ HarnOS                              Ajuda  Modo avançado│
├─────────────────────────────────────────────────────────────┤
│ O que você quer adicionar ao seu projeto?                   │
│ Escolha um resultado. Você poderá mudar os detalhes depois. │
│                                                             │
│ [Recomendado] Segundo cérebro                               │
│ Seu agente encontra decisões, documentos e código.          │
│ 8–12 GB RAM · Docker · 5–15 min                  [Escolher] │
│                                                             │
│ Gerenciador de contexto        Busca por significado        │
│ [Escolher]                     [Escolher]                    │
└─────────────────────────────────────────────────────────────┘
```

Hipóteses: começar por resultado reduz tempo até a primeira ação; uma recomendação diminui comparação improdutiva; recurso e tempo antecipados aumentam confiança.

## Protótipo B — configuração essencial

Barra de progresso: `Objetivo → Projeto → Essenciais → Revisar → Preparar → Usar`.

Campos visíveis:

1. projeto detectado;
2. provedor com OpenAI e Microsoft Foundry;
3. credencial com ação `Validar` e retorno sem conteúdo;
4. pasta de conhecimento;
5. cliente de IA detectado.

Expansão “Como vamos montar isso” mostra deployments, aliases, pgvector, BGE e portas. Nenhum desses itens é pergunta obrigatória no default.

## Protótipo C — preview

Agrupar por impacto:

- `Será adicionado`: capacidade e módulos;
- `Será alterado`: arquivos e configurações com backup;
- `Será iniciado`: serviços;
- `Será baixado`: imagens/modelos com tamanho aproximado;
- `Será preservado`: volumes, corpus e configurações existentes;
- `Pode gerar custo`: teste opcional do provedor.

A ação primária é `Confirmar e preparar`; `Salvar para depois` mantém checkpoint.

## Protótipo D — preparação e bloqueio

```text
Preparando seu Segundo cérebro                         3 de 6
✓ Projeto verificado
✓ Credencial validada
✓ Configuração criada
● Iniciando memória inteligente
○ Indexando conhecimento
○ Conectando Codex

Docker Desktop não está respondendo
O restante da configuração foi salvo; nenhum dado foi perdido.
[Abrir Docker Desktop] [Ver instruções] [Tentar novamente]
```

O protótipo deve testar se o usuário compreende causa, impacto, ação e retomada.

## Protótipo E — pronto para usar

```text
Seu Segundo cérebro está pronto

✓ 7 módulos necessários saudáveis
✓ Primeira consulta encontrou docs/architecture.md
✓ Codex conectado e testado

Experimente no Codex:
“Quais decisões de arquitetura este projeto já tomou?”

[Abrir memória] [Copiar exemplo] [Ver como funciona]
```

Detalhes técnicos ficam em “Ver como funciona”, com cadeia capacidade → módulos → dados persistidos.

## Protótipo F — adicionar depois

Na página inicial, `Adicionar capacidade` abre o mesmo catálogo. Cards distinguem:

- já incluído;
- disponível sem novos requisitos;
- exige preparação adicional;
- incompatível, com motivo.

Selecionar Observabilidade mostra apenas os novos serviços e o consumo incremental.

## Roteiro de validação

Para cada protótipo, observar:

1. onde o participante clica primeiro;
2. como descreve a capacidade selecionada;
3. quantas decisões acredita estar tomando;
4. se entende o que será alterado;
5. se confia em confirmar;
6. se identifica bloqueio e recuperação;
7. se reconhece os três marcos de conclusão;
8. se encontra detalhes técnicos quando solicitado.

## Decisões que o protótipo não pode esconder

- Provedor externo e possibilidade de custo.
- Pasta cujos conteúdos serão indexados.
- Cliente cuja configuração será alterada.
- Download e consumo aproximado.
- Dados persistidos e comportamento ao parar.
- Qualquer alteração com privilégio ou exposição de rede.

## Critério de promoção

Promover para implementação somente se a versão média fidelidade atingir os critérios definidos em `02-user-research-kit.md`. Uma taxa global alta não compensa falha em conectar cliente ou realizar a primeira consulta.

