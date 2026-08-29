# O que falta para validar os serviços reais

O código e a validação offline estão completos. Para executar a suíte integrada:

1. Inicie o Docker Desktop.
2. Copie `engine/stack/.env.example` para `engine/stack/.env`.
3. Preencha `OPENAI_API_KEY` e substitua todos os valores `change-me`.
4. Rode `harness --project . doctor` na raiz da arquitetura.
5. Rode `harness --project . apply --auto-approve`.
6. Opcionalmente execute a suíte `integration`; ela chama a API OpenAI e pode gerar custo.

Nenhuma chave deve ser enviada por chat ou versionada. O `.gitignore` exclui arquivos
`.env`, state, caches e temporários.
