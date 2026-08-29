# Benchmark de produtos

## Método

Análise documental de fluxos oficiais, focada em primeiro valor, presets, progressão simples/avançado, recuperação e equivalência entre interfaces. O objetivo é extrair princípios, não copiar linguagem ou aparência.

## Comparação

| Produto | Entrada principal | Primeiro valor prometido | Infraestrutura no início | Padrão reutilizável | Risco a evitar |
|---|---|---|---|---|---|
| ZenML | Instalação, login local e primeira pipeline | Executar e rastrear uma pipeline | Local primeiro; stacks remotas depois | Escolha de caminho, template starter e stack wizard | Exigir que o usuário entenda toda a stack antes do exemplo |
| Mem0 | Instalar, autenticar, adicionar e buscar memória | Gravar e recuperar a primeira memória em ~5 min | Infraestrutura hospedada é escondida | Objetivo funcional curto e equivalente em SDK/cURL/CLI | Tutorial que termina na configuração, não no resultado |
| Open WebUI | Escolher instalação, conectar provedor e conversar | Primeira conversa em menos de 5 min | Instalação separada de recursos avançados | Caminho principal curto; RAG e contexto aparecem como “essenciais” posteriores | Colocar observabilidade e escala no caminho de um usuário local |
| AnythingLLM | Desktop para indivíduo ou Docker para servidor | LLM, RAG e agentes locais com baixa configuração | Desktop encapsula defaults; Docker fica como alternativa | Escolha de distribuição por necessidade, não por componente | Oferecer opções técnicas equivalentes sem recomendação clara |
| Dify | Exemplo completo e testável | Construir e testar uma aplicação concreta | Cloud acelera tutorial; self-host tem trilha separada | Tutorial orientado a resultado, defaults e teste dentro do editor | Usar um exemplo longo como substituto de onboarding do produto |

## Evidências oficiais

- ZenML conduz o usuário por uma primeira pipeline, oferece execução local e disponibiliza templates e um assistente de stack: [Hello World](https://docs.zenml.io/getting-started/hello-world), [instalação](https://docs.zenml.io/getting-started/installation), [starter project](https://docs.zenml.io/user-guides/starter-guide/starter-project).
- Mem0 promete adicionar e buscar a primeira memória em aproximadamente cinco minutos, com caminhos equivalentes em Python, JavaScript, cURL e CLI: [Quickstart](https://docs.mem0.ai/platform/quickstart) e [CLI](https://docs.mem0.ai/platform/cli).
- Open WebUI separa o caminho “instalar → conectar provedor → conversar” de tópicos avançados como Redis e observabilidade: [Getting Started](https://docs.openwebui.com/getting-started/) e [Quick Start](https://docs.openwebui.com/getting-started/quick-start/).
- AnythingLLM recomenda Desktop para uso individual com instalação de um clique e mantém Docker para cenário servidor: [Installation Overview](https://docs.anythingllm.com/installation-desktop/overview) e [Docker Quickstart](https://docs.anythingllm.com/installation-docker/quickstart).
- Dify estrutura o aprendizado em torno de um resultado executável e inclui teste antes da publicação; o self-host separa startup, verificação e customização: [30-Minute Quick Start](https://docs.dify.ai/en/quick-start) e [Docker Compose](https://docs.dify.ai/en/self-host/deploy/quick-start/docker-compose).

## Princípios para o Harness

1. **Prometer e verificar um resultado pequeno.** O onboarding termina numa consulta respondida e num cliente conectado, não em containers “up”.
2. **Perguntar intenção antes de tecnologia.** “Quero memória para meu agente” vem antes de “pgvector ou AST”.
3. **Um caminho recomendado.** Windows local, CPU e localhost devem aparecer pré-selecionados, com alternativas sob expansão.
4. **Defaults progressivos.** Tudo que puder ser inferido é mostrado no preview, não convertido em pergunta.
5. **Detalhes sem perda de controle.** O modo simples gera os mesmos arquivos declarativos; o avançado os explica e permite override.
6. **Exemplo vivo.** Cada capacidade precisa de um teste de prontidão que demonstre o benefício.
7. **Paridade por intenção.** A CLI e o painel recebem a mesma intenção e chamam o mesmo motor, ainda que a apresentação seja diferente.
8. **Recuperação dentro do fluxo.** Falhas apresentam causa, impacto, ação e opção de retomar do checkpoint.
9. **Separar uso de operação.** Topologia, logs e observabilidade ficam disponíveis, mas não dominam o primeiro acesso.
10. **Custo e peso antecipados.** Downloads, memória, disco e chamadas pagas são informados antes da confirmação.

## O que não copiar

- Conta em nuvem obrigatória para um produto local.
- Assistente que esconde completamente arquivos, persistência ou impacto da ação.
- Catálogo amplo sem recomendação por perfil.
- Tutorial longo que obriga o usuário a construir manualmente o que poderia ser um preset.
- “Um comando” que falha sem explicar pré-requisitos do Windows e do Docker Desktop.

