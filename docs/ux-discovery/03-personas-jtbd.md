# Personas provisórias e Jobs-to-be-Done

Estas personas são hipóteses de desenho derivadas do produto atual e do público definido. Elas não substituem pesquisa com participantes.

## Persona primária: desenvolvedor local pragmático

- Trabalha individualmente em Windows.
- Usa um cliente de IA diariamente, mas não quer operar uma plataforma de dados.
- Tolera Docker se o produto diagnosticar e recuperar problemas.
- Quer saber o que será alterado antes de confirmar.
- Considera sucesso quando a IA usa o conhecimento do projeto e a configuração continua funcionando no dia seguinte.

**JTBD:** Quando começo ou retomo um projeto, quero conectar uma memória confiável ao meu cliente de IA sem montar uma stack manualmente, para que o agente trabalhe com contexto relevante e eu possa continuar programando.

## Persona complementar: desenvolvedor avançado

- Conhece Docker, APIs de modelo, embeddings e arquivos declarativos.
- Quer início rápido, mas exige inspeção, override e reprodutibilidade.
- Compara modelos, custos e perfis de componentes.
- Prefere CLI para automação e painel para diagnóstico.

**JTBD:** Quando preciso adaptar a arquitetura padrão, quero partir de um preset funcional e expandir detalhes técnicos de forma controlada, para manter velocidade sem perder governança.

## Persona secundária: mantenedor de plataforma

- Mantém presets, módulos e compatibilidade entre versões.
- Precisa explicar consumo, dependências, persistência e degradação.
- Valoriza estado declarativo, idempotência, logs sanitizados e suporte reproduzível.

**JTBD:** Quando publico uma capacidade, quero um contrato verificável e a mesma execução na CLI e no painel, para reduzir configurações únicas e incidentes difíceis de reproduzir.

## Jobs transversais

| Situação | Motivação | Resultado esperado |
|---|---|---|
| Primeiro uso | Entender o valor antes da infraestrutura | Escolher uma capacidade e obter um primeiro resultado |
| Credencial nova | Conectar um provedor com segurança | Validação clara sem exposição do segredo |
| Projeto com documentos | Tornar o conhecimento consultável | Indexar, perguntar e ver a origem da resposta |
| Cliente de IA | Usar o Harness na ferramenta habitual | Configuração gerada, aplicada e testada |
| Serviço falhou | Voltar ao trabalho rapidamente | Causa, impacto, correção e retomada automática |
| Evolução posterior | Adicionar capacidade sem recomeçar | Preview, dependências, confirmação e preservação de dados |
| Inspeção avançada | Entender o que o preset fez | Ver módulos, rotas, arquivos e consumo sob demanda |

## Necessidades a validar

1. O termo “Segundo cérebro” é compreendido ou soa amplo demais?
2. “Gerenciador de contexto” e “Memória inteligente” são percebidos como capacidades diferentes?
3. O usuário prefere escolher cliente durante o onboarding ou após a primeira consulta?
4. Foundry deve aparecer como “Microsoft Foundry” ou “Azure/OpenAI compatível”?
5. A ação “Preparar” comunica melhor que “Aplicar” no modo simples?
6. Quais detalhes aumentam confiança antes de uma correção automática?
7. O marco “módulos saudáveis” é relevante para o usuário ou apenas o teste funcional importa?

