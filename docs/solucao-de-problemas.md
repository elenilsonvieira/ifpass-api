# Solução de problemas

Comandos em PowerShell, na raiz do projeto.

## Ambiente local

| Sintoma | Causa provável | O que fazer / como verificar |
|---|---|---|
| `ModuleNotFoundError: No module named 'flask'` | venv errado ou não ativado | `(Get-Command python).Source` deve apontar para `.venv` deste projeto. Rode `.venv\Scripts\activate` |
| `role "ifpass" does not exist`, senha recusada ou `UnicodeDecodeError` ao conectar | A porta aponta para outro PostgreSQL (por exemplo, o instalado no Windows na 5432). O `UnicodeDecodeError` costuma ser a mensagem de erro acentuada desse servidor | Use a porta 5433 na `DATABASE_URL`. Veja quem escuta: `Get-NetTCPConnection -State Listen -LocalPort 5432,5433` |
| Conexão recusada | Contêiner parado ou porta diferente | `docker ps` (o Docker Desktop precisa estar aberto); `docker compose up -d`. Se mudou `POSTGRES_PORT`, mude a porta da `DATABASE_URL` junto |
| `docker compose up -d` reclama que o nome `ifpass-postgres` já está em uso | Contêiner criado a partir de outra cópia do projeto | `docker start ifpass-postgres` |
| Mudou o `.env` e nada mudou | Variável do sistema tem prioridade sobre o `.env`, ou a API não foi reiniciada | `Get-ChildItem Env:DATABASE_URL` (ou o nome da variável); reinicie a API |
| Erro de coluna ou tipo depois de mudança de tabela | `init_db()` não migra esquemas | [Recriar o banco local](modelo-de-dados.md#recriar-o-banco-local) |

## Testes

| Sintoma | Causa provável | O que fazer / como verificar |
|---|---|---|
| Centenas de `ERROR` com `psycopg2.OperationalError` | Banco fora do ar ou URL errada | `docker ps`; confira a porta em `DATABASE_URL` |
| Testes usam o banco errado | `TEST_DATABASE_URL` definida | `Get-ChildItem Env:TEST_DATABASE_URL`. Sem ela, a URL vem de `DATABASE_URL`, e o nome do banco recebe `_test` |
| Erro de permissão ao criar `ifpass_test` | O usuário não pode criar bancos | Use o usuário do `docker-compose.yml` |

Os testes **apagam e recriam** as tabelas do banco `*_test`. Não guarde dados nele.

## Respostas da API

| Sintoma | Causa provável | O que fazer / como verificar |
|---|---|---|
| `401 chave_acesso_catraca_ausente` | Servidor tem a chave e o cabeçalho não foi enviado, ou está em branco | Envie `X-Chave-Acesso-Catraca`; confira `CHAVE_ACESSO_CATRACA` no `.env` ou no painel |
| `403 chave_acesso_catraca_invalida` | Chave diferente da configurada | Compare o valor no controlador com o do servidor |
| `403 catraca_nao_cadastrada` | `catraca_id` não existe no banco (inclusive texto não numérico), ou o banco foi recriado | Confira o id: `docker exec ifpass-postgres psql -U ifpass -d ifpass -c "SELECT * FROM catracas"` |
| `400 catraca_ausente` | `catraca_id` não enviado ou enviado como **número** | Envie texto: `"catraca_id":"1"`, não `1` |
| `429 limite_tentativas` | Limite local por IP ou matrícula | Aguarde o tempo do cabeçalho `Retry-After`. Só no banco local, dá para zerar: `docker exec ifpass-postgres psql -U ifpass -d ifpass -c "DELETE FROM limites_login"`. Ajuste: variáveis `LOGIN_*` e `CATRACA_*` |
| Muitas pessoas recebem 429 juntas no Render | Todas contam no mesmo IP (proxy) | Ver "Limites e IP" no [README](../README.md#para-a-próxima-turma); aumente `LOGIN_LIMITE_IP` |
| `429 limite_requisicoes` | O SUAP limitou as consultas | Espere antes de repetir (não há `Retry-After`) |
| `503 token_servico_expirado` | Tokens de serviço vencidos ou ausentes | [Renovação manual](token-servico-suap.md#renovação-manual-quando-o-refresh-vence) |
| `502` / `503` com origem no SUAP | SUAP fora do ar, lento ou com resposta inesperada | Veja o campo `erro`; tente de novo mais tarde. Teste se o SUAP responde pelo navegador |
| `401` em `/validar` com `"origem":"SUAP"` | O SUAP recusou o token de serviço | Troque os tokens e reinicie |
| Login recusado ou indisponível só em algumas redes | Bloqueio do SUAP conforme a rede (por exemplo, a do IFPB) | Teste a mesma requisição em outra rede; leve o caso ao DGTI |

## Render

| Sintoma | Causa provável | O que fazer / como verificar |
|---|---|---|
| Primeira requisição muito lenta | Serviço gratuito dormindo | Aguarde; chame `GET /v1/status` alguns minutos antes de uma demonstração |
| O serviço não tem o último commit | O deploy automático por commit não disparou | Confira o commit em **Events**; use **Manual Deploy > Deploy latest commit** |
| Variável alterada sem efeito | O deploy não foi refeito | Confira **Events**; se não houver deploy novo, faça um manual |
| Falha na inicialização com erro de banco | `DATABASE_URL` errada ou banco expirado | **Logs** do serviço web e data de expiração na página do PostgreSQL |
