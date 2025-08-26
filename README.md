## Como rodar localmente

1. Crie e ative um virtualenv (opcional):
   - macOS/Linux: `python3 -m venv venv && source venv/bin/activate`
2. Instale dependências:
   - `pip install -r requirements.txt`
3. Configure variáveis de ambiente:
   - Copie `.env.example` para `.env` e preencha `OPENAI_API_KEY`.
   - (opcional) Defina `INTIMACOES_API_URL` para um endpoint local se tiver.
   - Para usar o endpoint oficial PJe Comunica (GET com query string):
     - `INTIMACOES_API_MODE=PJE`
     - `PJE_COMUNICA_URL=https://comunicaapi.pje.jus.br/api/v1/comunicacao`
     - (opcional) `PJE_ITENS_POR_PAGINA=5` (máx. 5 conforme Swagger)
     - (opcional) `PJE_COMUNICA_EXTRA_PARAMS={"chave":"valor"}` para filtros adicionais (ex.: `siglaTribunal`, `numeroProcesso`, etc.)
     - (opcional) `PJE_COMUNICA_TOKEN=seu_token` caso o ambiente exija Authorization
     - (opcional) `INTIMACOES_VERIFY_SSL=true|false`
     - (opcional) `PJE_COMUNICA_EXTRA_JSON={"chave":"valor"}` para enviar campos adicionais conforme o Swagger.
4. Execute o CLI para buscar e resumir intimações:
   - `python -m intimacao.cli --numero 123456 --uf SP --inicio 2024-08-01 --fim 2024-08-31`
   - Datas aceitas: `YYYY-MM-DD` ou `DD/MM/YYYY`. Você pode usar variáveis `DATA_INICIO`/`DATA_FIM` no `.env`.

Você também pode executar diretamente o módulo `intimacao.api` em modo script:

```bash
python -m intimacao.api --numero 123456 --uf SP --inicio 01/08/2024 --fim 31/08/2024
```

Ambos os comandos solicitarão `OAB_NUMERO` e `OAB_UF` se não estiverem setados no `.env`.

