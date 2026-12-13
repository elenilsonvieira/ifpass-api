# ifpass-api

API Flask do projeto **Catraca IFPB**. O login de pessoas usa matrícula e senha do SUAP; a validação da catraca usa matrícula e identificador da catraca no corpo JSON e, quando `CHAVE_ACESSO_CATRACA` estiver configurada no servidor, a chave de acesso no cabeçalho `X-Chave-Acesso-Catraca`. A consulta ao SUAP é autenticada com um token de serviço mantido em memória. Catracas, administradores e histórico de acessos ficam no PostgreSQL.

## Documentação

| Arquivo | Responde |
|---|---|
| [docs/passagem-do-projeto.md](docs/passagem-do-projeto.md) | Por onde começar, quem chama o quê e como operar |
| [docs/modelo-de-dados.md](docs/modelo-de-dados.md) | Quais são as tabelas e quem as usa |
| [docs/token-servico-suap.md](docs/token-servico-suap.md) | Como obter, configurar e renovar o token de serviço |
| [docs/decisoes-de-projeto.md](docs/decisoes-de-projeto.md) | Por que é assim, limitações e melhorias |
| [docs/solucao-de-problemas.md](docs/solucao-de-problemas.md) | O que fazer quando algo falha |
| [docs/openapi.yaml](docs/openapi.yaml) | Especificação da API |
| [docs/ifpass-api.postman_collection.json](docs/ifpass-api.postman_collection.json) | Requisições prontas no Postman |

## Executar localmente

Requer Python 3.10+ e Docker (para o Postgres local). A suíte foi validada com Python 3.14.7; outras versões não foram testadas.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # no Windows: copy .env.example .env
docker compose up -d  # sobe o Postgres local (veja "Banco de dados com Docker")
python run.py
```

Configure `.env` com `SUAP_TOKEN` e `SUAP_REFRESH_TOKEN` fornecidos para a integração e defina `CHAVE_ACESSO_CATRACA` com uma chave secreta compartilhada com o controlador da catraca. Nunca versione valores reais desses segredos. A API sobe em `http://127.0.0.1:5000`.

## Variáveis de ambiente

Lidas do ambiente (e do arquivo `.env`, quando existir) em `app/config.py`. Consulte `.env.example` para os exemplos de configuração.

| Variável | Obrigatória? | Padrão | Descrição |
|---|---|---|---|
| `DATABASE_URL` | Sim (em produção) | `postgresql://ifpass:ifpass@localhost:5432/ifpass` | URL de conexão do PostgreSQL. Com o `docker-compose.yml` padrão, a porta é `5433`. |
| `ADMIN_INICIAL` | Sim, para ter o primeiro administrador | vazio | Matrícula (7 ou 12 dígitos) cadastrada como administradora na inicialização. Sem ela, ninguém consegue cadastrar catracas. |
| `CHAVE_ACESSO_CATRACA` | Sim em produção | vazio | Chave secreta compartilhada, enviada no cabeçalho `X-Chave-Acesso-Catraca`. Vazia = `/v1/acessos/validar` não exige chave (aceitável só em desenvolvimento/demonstração). |
| `SUAP_TOKEN` | Sim, para `/v1/acessos/validar` | vazio | Access token (JWT) do token de serviço. Segredo. |
| `SUAP_REFRESH_TOKEN` | Recomendada | vazio | Refresh token usado para renovar o `SUAP_TOKEN`. Segredo. |
| `SUAP_REFRESH_URL` | Não | `${SUAP_BASE_URL}/jwt/refresh_token/` | Endpoint de renovação, se for diferente do padrão. |
| `SUAP_TOKEN_MARGEM_SEGUNDOS` | Não | `30` | Antecedência, em segundos, para renovar o token antes do `exp`. |
| `SUAP_BASE_URL` | Não | `https://suap.ifpb.edu.br/api` | URL base da API do SUAP. |
| `SUAP_TIMEOUT_SEGUNDOS` | Não | `5` | Tempo máximo de cada chamada ao SUAP. |
| `FLASK_DEBUG` | Não | `0` | `1` ativa o modo de depuração. Mantenha `0` fora do desenvolvimento. |
| `LOGIN_LIMITE_IP` | Não | `20` | Tentativas por IP na janela. |
| `LOGIN_LIMITE_MATRICULA` | Não | `5` | Tentativas por matrícula na janela. |
| `LOGIN_JANELA_SEGUNDOS` | Não | `900` | Duração da janela do limite de login, em segundos. |
| `CATRACA_LIMITE_IP` | Não | `1200` | Requisições por IP na rota de validação da catraca. |
| `CATRACA_LIMITE_MATRICULA` | Não | `120` | Requisições por matrícula na rota de validação da catraca. |
| `CATRACA_JANELA_SEGUNDOS` | Não | `60` | Duração da janela dos limites da catraca, em segundos. |
| `TEST_DATABASE_URL` | Não | derivada de `DATABASE_URL` | Usada só pelo pytest. Sem ela, os testes usam o banco `<nome>_test` do mesmo servidor. |

## Banco de dados com Docker

```bash
docker compose up -d
```

O `docker-compose.yml` sobe o Postgres 16 com usuário, senha e banco `ifpass`, na porta **5433** do computador (a 5432 do contêiner). Configure o `.env`:

```dotenv
DATABASE_URL=postgresql://ifpass:ifpass@localhost:5433/ifpass
```

Com o banco no ar, rode os testes:

```bash
pytest
```

Os testes criam e usam o banco `ifpass_test` no mesmo servidor, sem tocar em `ifpass`. As tabelas do banco `*_test` são apagadas e recriadas a cada execução.

**Porta ocupada:** se a 5433 já estiver em uso (ou você já tiver outro Postgres na porta escolhida), defina `POSTGRES_PORT` ao subir o compose e ajuste a porta da `DATABASE_URL` para o mesmo valor:

```bash
POSTGRES_PORT=5434 docker compose up -d   # PowerShell: $env:POSTGRES_PORT=5434; docker compose up -d
# DATABASE_URL=postgresql://ifpass:ifpass@localhost:5434/ifpass
```

**Tabelas:** `init_db()` roda quando a aplicação é criada e executa `CREATE TABLE IF NOT EXISTS` para `catracas`, `historico_acessos`, `limites_login` e `administradores`; também cadastra o `ADMIN_INICIAL`. Ela **não migra tabelas já existentes**: se o esquema mudou desde a criação do banco (por exemplo, `catraca_id` era texto e hoje é inteiro), apague as tabelas ou o volume (`docker compose down -v` apaga os dados) e suba de novo.

## Primeiros passos como administrador

Fluxo para a demonstração:

1. **Defina `ADMIN_INICIAL`** no `.env` com a sua matrícula (administradora inicial) e confira `DATABASE_URL` e `CHAVE_ACESSO_CATRACA`.
2. **Suba a API** (`python run.py`). Teste `GET /v1/status`.
3. **Cadastre a catraca** e guarde o `id` retornado:

   ```bash
   curl -X POST http://127.0.0.1:5000/v1/administradores/catracas \
     -H "Content-Type: application/json" \
     -d '{"matricula":"<MATRICULA>","senha":"<SENHA>","nome":"Portaria Guarabira","campus":"Guarabira"}'
   # {"catraca":{"id":1,"nome":"Portaria Guarabira","campus":"Guarabira"}}
   ```

4. **Valide um acesso** com esse id (o `catraca_id` é enviado como texto) e a chave configurada no servidor:

   ```bash
   curl -X POST http://127.0.0.1:5000/v1/acessos/validar \
     -H "Content-Type: application/json" \
     -H "X-Chave-Acesso-Catraca: <CHAVE_ACESSO_CATRACA>" \
     -d '{"matricula":"<MATRICULA>","catraca_id":"1"}'
   # {"autorizado":true}
   ```

   Sem `CHAVE_ACESSO_CATRACA` configurada, o cabeçalho é dispensado.

5. **Consulte o histórico** (matrícula e senha do SUAP):

   ```bash
   curl -X POST http://127.0.0.1:5000/v1/acessos/historico \
     -H "Content-Type: application/json" \
     -d '{"matricula":"<MATRICULA>","senha":"<SENHA>"}'
   ```

## Coleção Postman

A coleção [IFPASS API — v1](docs/ifpass-api.postman_collection.json) contém requisições para todos os endpoints: status, login, cadastro de catraca, validação de acesso, histórico próprio e de terceiros, cadastro e revogação de administradores.

1. No Postman, selecione **Import** e importe `docs/ifpass-api.postman_collection.json` (formato Collection v2.1).
2. Crie e selecione um ambiente local. Configure `base_url` (padrão da coleção: `http://127.0.0.1:5000`), `matricula`, `senha` e `chave_acesso_catraca`. Mantenha matrícula, senha e chave apenas nos valores locais; não compartilhe nem exporte um ambiente com segredos.
3. Execute **Status > Verificar disponibilidade** e depois **Autenticação > Login**. Use credenciais de administrador nas rotas administrativas.
4. Em **Catracas > Cadastrar catraca**, ajuste `nome_catraca` e `campus`. Copie o `catraca.id` retornado para `catraca_id`. Em **Acessos > Validar acesso**, a chave será enviada no cabeçalho `X-Chave-Acesso-Catraca`, sem senha pessoal (deixe `chave_acesso_catraca` vazia se o servidor não tiver a chave configurada).
5. Em **Histórico**, use `pagina` e `por_pagina` e, se necessário, habilite os filtros `data_inicial`, `data_final` e `resultado` na aba Params. Para consultar terceiros ou revogar um administrador, preencha `matricula_alvo`; para cadastrar um administrador, preencha `nova_matricula`.

As variáveis de credenciais, chave e matrículas são exportadas vazias. O login não gera um token para as demais requisições: as rotas de histórico e administração recebem matrícula e senha no JSON, e a validação usa a chave da catraca. Os testes do Postman verificam os cenários de sucesso (HTTP 200 ou 201 e respostas JSON). Execute as operações individualmente em ambiente de teste: cadastros, revogações e validações alteram dados, e chamadas autenticadas estão sujeitas aos limites de tentativas da API.

## Endpoints

| Método | Rota | Finalidade |
|---|---|---|
| GET | `/v1/status` | Health check |
| POST | `/v1/auth/login` | Login de aluno ou servidor, com dados básicos do usuário |
| POST | `/v1/acessos/validar` | Validação sem senha pessoal; exige a chave de acesso no cabeçalho quando configurada |
| POST | `/v1/acessos/historico` | Histórico de acessos (próprio ou, para administradores, de outra matrícula) |
| POST | `/v1/administradores` | Cadastra um administrador (somente administradores) |
| DELETE | `/v1/administradores/<matricula_alvo>` | Revoga um administrador (somente administradores) |
| POST | `/v1/administradores/catracas` | Cadastra uma catraca (somente administradores) |

Todas as requisições e respostas são JSON. Matrícula de aluno: 12 dígitos. Matrícula de servidor: 7 dígitos. A especificação completa está em [docs/openapi.yaml](docs/openapi.yaml).

### Status — `GET /v1/status`

```bash
curl http://127.0.0.1:5000/v1/status
```

Resposta `200`:

```json
{"status":"ok"}
```

### Login — `POST /v1/auth/login`

O aplicativo envia a matrícula e a senha pessoal do SUAP. A API autentica no SUAP, consulta o registro correspondente e devolve somente os campos mínimos do perfil. O access token e o refresh token do SUAP são usados internamente e nunca são devolvidos ao aplicativo.

```bash
curl -X POST http://127.0.0.1:5000/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"matricula":"<MATRICULA>","senha":"<SENHA>"}'
```

Resposta `200`:

```json
{"usuario":{"matricula":"<MATRICULA>","nome":"Nome do Aluno","tipo":"aluno"}}
```

Erros: `400 credenciais_invalidas` / `corpo_invalido`, `401 credenciais_invalidas`, `403 acesso_negado`, `404 usuario_nao_encontrado`, `429 limite_tentativas` / `limite_requisicoes`, `500 erro_interno`, `502`, `503`.

O login não persiste senha, access token, refresh token ou perfil no banco. Use HTTPS. A senha é usada somente na chamada de autenticação ao SUAP.

O login também limita tentativas por IP e por matrícula (`LOGIN_LIMITE_IP`, `LOGIN_LIMITE_MATRICULA` e `LOGIN_JANELA_SEGUNDOS`). Ao atingir o limite, a API responde `429 limite_tentativas`, inclui `Retry-After` em segundos e `Cache-Control: no-store`. Requisições com corpo inválido também contam no limite por IP. O mesmo limite de login vale para `/v1/acessos/historico` e para as rotas de administradores e cadastro de catracas. A rota física `/v1/acessos/validar` usa contadores independentes e mais generosos (`CATRACA_LIMITE_IP`, `CATRACA_LIMITE_MATRICULA` e `CATRACA_JANELA_SEGUNDOS`), para que o tráfego de validação não consuma o limite do login nem seja bloqueado pelos limites menores de autenticação.

### Fluxo da catraca — `POST /v1/acessos/validar`

A catraca **não envia nem solicita senha pessoal do SUAP**. O controlador envia a matrícula e o `catraca_id` no corpo JSON e a chave de acesso no cabeçalho HTTP `X-Chave-Acesso-Catraca`, **obrigatório quando `CHAVE_ACESSO_CATRACA` estiver configurada no servidor**. A API obtém o token de serviço configurado no servidor, consulta aluno ou servidor no SUAP e verifica vínculo/situação ativa. **Não há filtro pelo Campus Guarabira**: a autorização considera a situação do vínculo retornada pelo SUAP, independentemente do campus.

O `catraca_id` é o **id numérico** devolvido no cadastro da catraca (`POST /v1/administradores/catracas`), enviado como texto de dígitos (`"1"`). Catraca não cadastrada (ou id que não seja numérico) resulta em `403 catraca_nao_cadastrada`. A rota não exige senha pessoal do usuário.

**Ordem das verificações:**

1. chave da catraca (somente se configurada): ausente ou só espaços → `401`; incorreta → `403`;
2. limite de requisições da catraca, por IP e por matrícula → `429` com `Retry-After` e `Cache-Control: no-store`;
3. corpo, matrícula e `catraca_id` → `400`;
4. catraca cadastrada no banco → `403`;
5. consulta ao SUAP;
6. registro no histórico.

Requisições recusadas pela chave não consomem o limite, não consultam banco nem SUAP e não entram no histórico. As bloqueadas pelo limite também não entram no histórico. Os padrões são 1.200 requisições por IP e 120 por matrícula a cada 60 segundos. Um JSON inválido (com a chave correta) conta no limite do IP.

**Chave de acesso:** configure no `.env` do servidor, por exemplo:

```dotenv
CHAVE_ACESSO_CATRACA=<chave-da-catraca>
```

O valor enviado no cabeçalho deve ser exatamente igual ao configurado no ambiente (comparação com `hmac.compare_digest()`). Não envie a chave no corpo JSON. Em produção, use uma chave longa e aleatória (por exemplo, `python -c "import secrets; print(secrets.token_urlsafe(32))"`), mantenha-a fora de repositórios e logs e use HTTPS. **Sem a variável, a rota fica sem autenticação de catraca**: qualquer pessoa que alcance a API pode consultá-la. Isso só é aceitável em desenvolvimento ou demonstração.

```bash
curl -X POST http://127.0.0.1:5000/v1/acessos/validar \
  -H "Content-Type: application/json" \
  -H "X-Chave-Acesso-Catraca: <CHAVE_ACESSO_CATRACA>" \
  -d '{"matricula":"<MATRICULA>","catraca_id":"1"}'
```

Resposta `200`:

```json
{"autorizado":true}
```

`autorizado` é `false` quando o vínculo não está ativo. As requisições que passam pela chave e pelo limite são registradas no histórico, sejam liberadas, negadas ou retornem erro tratado.

Erros:

- `400 matricula_invalida` ou `catraca_ausente` (matrícula fora do padrão, ou `catraca_id` ausente/não textual);
- `401 chave_acesso_catraca_ausente` (cabeçalho ausente, vazio ou composto apenas por espaços);
- `403 chave_acesso_catraca_invalida` (chave diferente da configurada);
- `403 catraca_nao_cadastrada` (ou `403` repassado do SUAP);
- `401` se o SUAP recusar o token de serviço;
- `429 limite_tentativas` (limite local) ou `limite_requisicoes` (SUAP);
- `502` para resposta inesperada do SUAP;
- `503 token_servico_expirado`, `timeout`, `erro_conexao` ou SUAP indisponível.

Exemplo de resposta `401` (chave ausente):

```json
{"erro":"chave_acesso_catraca_ausente","mensagem":"A chave de acesso da catraca deve ser informada."}
```

Exemplo de resposta `403` (chave inválida):

```json
{"erro":"chave_acesso_catraca_invalida","mensagem":"A chave de acesso da catraca é inválida."}
```

Um erro `503` nunca deve ser interpretado como acesso negado. O cliente deve apresentar indisponibilidade temporária e permitir nova tentativa.

### Histórico — `POST /v1/acessos/historico`

Consulta o histórico de acessos paginado, do mais recente ao mais antigo. A pessoa autentica com a própria matrícula e senha do SUAP e vê o **próprio** histórico. Um administrador pode enviar `matricula_alvo` para ver o histórico de outra matrícula. Os nomes são consultados no SUAP a cada requisição e não são gravados.

Parâmetros de query: `pagina` (padrão `1`, mínimo `1`) e `por_pagina` (padrão `20`, de `1` a `100`).

Filtros opcionais, na query ou no corpo JSON (a query tem prioridade):

- `data_inicial` e `data_final`: `YYYY-MM-DD` ou ISO 8601. Uma data sem hora cobre o dia inteiro.
- `resultado`: `liberado` ou `negado`.

Data inválida, `data_inicial` maior que `data_final` ou `resultado` desconhecido retornam `400 filtro_invalido`.

```bash
curl -X POST "http://127.0.0.1:5000/v1/acessos/historico?pagina=1&por_pagina=20" \
  -H "Content-Type: application/json" \
  -d '{"matricula":"<MATRICULA>","senha":"<SENHA>"}'
```

Para um administrador consultar outra pessoa, acrescente `"matricula_alvo":"<MATRICULA_ALVO>"` ao corpo.

Resposta `200`:

```json
{
  "data": [
    {
      "horario": "2026-06-10T14:32:05.123456",
      "matricula": "<MATRICULA>",
      "nome": "Nome do Aluno",
      "tipo_usuario": "aluno",
      "campus": "Guarabira",
      "catraca": "Portaria Guarabira",
      "resultado": "Liberado"
    }
  ],
  "paginacao": {"pagina": 1, "por_pagina": 20, "total": 1, "total_paginas": 1}
}
```

`resultado` é `Liberado` ou `Negado`. Erros: `400` (`corpo_invalido`, `credenciais_invalidas`, `matricula_invalida` para `matricula_alvo`, `paginacao_invalida`, `filtro_invalido`), `401 credenciais_invalidas`, `403` (`acesso_negado` se `matricula_alvo` for usada por quem não é administrador, `vinculo_inativo`), `429`, `502`, `503`.

### Administradores — `POST /v1/administradores` e `DELETE /v1/administradores/<matricula_alvo>`

Rotas restritas a administradores: o corpo traz a matrícula e a senha do SUAP de quem solicita. A matrícula do primeiro administrador vem de `ADMIN_INICIAL`.

Cadastrar (a nova matrícula também pode ser enviada como `matricula_alvo`; precisa ter vínculo ativo no SUAP):

```bash
curl -X POST http://127.0.0.1:5000/v1/administradores \
  -H "Content-Type: application/json" \
  -d '{"matricula":"<MATRICULA>","senha":"<SENHA>","nova_matricula":"<MATRICULA_NOVA>"}'
```

Resposta `201`:

```json
{"administrador":{"matricula":"<MATRICULA_NOVA>","nome":"Nome da Pessoa","tipo":"servidor"}}
```

Revogar (o corpo da requisição `DELETE` leva as credenciais de quem solicita):

```bash
curl -X DELETE http://127.0.0.1:5000/v1/administradores/<MATRICULA_ALVO> \
  -H "Content-Type: application/json" \
  -d '{"matricula":"<MATRICULA>","senha":"<SENHA>"}'
```

Resposta `200`:

```json
{"mensagem":"Permissão de administrador revogada com sucesso.","matricula":"<MATRICULA_ALVO>"}
```

Erros: `400` (`corpo_invalido`, `credenciais_invalidas`, `matricula_invalida`), `401 credenciais_invalidas`, `403` (`acesso_negado` se quem solicita não é administrador, `vinculo_inativo`, `auto_revogacao_proibida`), `404 administrador_nao_encontrado` (revogação), `409 administrador_existente` (cadastro), `429`, `502`, `503`.

### Catracas — `POST /v1/administradores/catracas`

Cadastra uma catraca. Somente administradores. O `id` retornado é o `catraca_id` usado em `/v1/acessos/validar`.

```bash
curl -X POST http://127.0.0.1:5000/v1/administradores/catracas \
  -H "Content-Type: application/json" \
  -d '{"matricula":"<MATRICULA>","senha":"<SENHA>","nome":"Portaria Guarabira","campus":"Guarabira"}'
```

Resposta `201`:

```json
{"catraca":{"id":1,"nome":"Portaria Guarabira","campus":"Guarabira"}}
```

Erros: `400` (`corpo_invalido`, `credenciais_invalidas` para matrícula/senha em formato inválido, `dados_invalidos` para nome ou campus ausentes), `401 credenciais_invalidas`, `403 acesso_negado` (não administrador), `429 limite_tentativas`, `503 falha_suap`.

### Erros HTTP

Os erros seguem o formato `{"erro":"codigo","mensagem":"descrição"}`. Erros originados no SUAP em `/v1/acessos/validar` incluem também `origem`, `status_suap` e `detalhes`; detalhes brutos do SUAP nunca são expostos. Rotas inexistentes e métodos não permitidos retornam `{"erro":"rota nao encontrada"}` (404) e `{"erro":"metodo nao permitido"}` (405).

| HTTP | Códigos comuns | Significado |
|---|---|---|
| 400 | `corpo_invalido`, `matricula_invalida`, `catraca_ausente`, `credenciais_invalidas`, `dados_invalidos`, `paginacao_invalida`, `filtro_invalido` | Dados enviados inválidos |
| 401 | `credenciais_invalidas`, `chave_acesso_catraca_ausente` | Matrícula/senha recusadas ou chave da catraca ausente |
| 403 | `catraca_nao_cadastrada`, `chave_acesso_catraca_invalida`, `acesso_negado`, `vinculo_inativo`, `auto_revogacao_proibida` | Chave inválida, catraca não cadastrada, operação proibida ou sem permissão de administrador |
| 404 | `usuario_nao_encontrado`, `administrador_nao_encontrado` | Cadastro não localizado |
| 409 | `administrador_existente` | A matrícula já é administradora |
| 429 | `limite_tentativas`, `limite_requisicoes` | Limite local por IP/matrícula ou limite de requisições do SUAP; respeite `Retry-After` quando enviado |
| 500 | `erro_interno` (login) ou `{"erro":"erro interno"}` (demais rotas) | Falha inesperada na API; detalhes não são expostos |
| 502 | `resposta_invalida`, `recurso_nao_encontrado`, `erro_suap`, `falha_suap` | Resposta inesperada/incompatível do SUAP |
| 503 | `token_servico_expirado`, `timeout`, `erro_conexao`, `suap_indisponivel`, `falha_suap` | Token de serviço não pôde ser renovado ou SUAP indisponível |

Em `429`, respeite o intervalo de espera antes de repetir.

## Token de serviço e renovação

O token de serviço é distinto do access token pessoal usado internamente durante o login. Configure no ambiente do servidor:

- `SUAP_TOKEN`: access token JWT atual;
- `SUAP_REFRESH_TOKEN`: refresh token correspondente;
- `SUAP_REFRESH_URL`: opcional; por padrão `${SUAP_BASE_URL}/jwt/refresh_token/`;
- `SUAP_TOKEN_MARGEM_SEGUNDOS`: antecedência para renovar antes do `exp` (padrão 30).

Quando o access token estiver vencido ou próximo de vencer, a API faz `POST` ao endpoint de refresh com `{"refresh":"..."}`. Se o SUAP rotacionar o refresh token, o novo valor é mantido somente em memória até o processo reiniciar. Em caso de refresh inválido/expirado, a API retorna `503 token_servico_expirado`; será necessário cadastrar um novo par de tokens no ambiente. Falhas `429` são repassadas como `429`. Não há persistência de tokens nem de senhas.

## Histórico

As tentativas da catraca que passam pela chave (quando exigida) e pelo limite são registradas no Postgres com matrícula, catraca, campus, tipo de usuário, horário, resultado (`Liberado`/`Negado`) e código de erro. Senhas, tokens e a chave de acesso da catraca não são gravados no histórico. A consulta é feita por `POST /v1/acessos/historico`. Se a gravação falhar, a validação responde normalmente e a API registra um log de erro sem dados pessoais.

## Publicar no Render

O `render.yaml` configura o serviço web e declara como segredos a preencher no painel: `DATABASE_URL`, `ADMIN_INICIAL`, `SUAP_TOKEN`, `SUAP_REFRESH_TOKEN`, `SUAP_REFRESH_URL` e `CHAVE_ACESSO_CATRACA`. O banco **não** é criado pelo blueprint.

1. No painel do Render, crie um **PostgreSQL** (**New > PostgreSQL**) e copie a **Internal Database URL**.
2. Crie/atualize o Blueprint conectado ao repositório e à branch desejada.
3. Abra **Environment** do serviço web e preencha:
   - `DATABASE_URL`: a Internal Database URL copiada (o serviço web e o banco devem estar na mesma região);
   - `ADMIN_INICIAL`: matrícula do primeiro administrador;
   - `SUAP_TOKEN` e `SUAP_REFRESH_TOKEN`: use os campos secretos;
   - `CHAVE_ACESSO_CATRACA`: chave secreta compartilhada com o controlador da catraca;
   - `SUAP_REFRESH_URL`: somente se o endpoint for diferente do padrão (se não for usar, deixe vazio).
4. Salve e aguarde o deploy. Não coloque os valores no `render.yaml`, README, commits ou logs. As tabelas são criadas na inicialização (`init_db()`).
5. Teste `GET https://<servico>.onrender.com/v1/status` (deve retornar `{"status":"ok"}`) e depois siga os "Primeiros passos como administrador" apontando para a URL do serviço.

**A publicação e o teste com o aplicativo dependem da validação prévia da equipe responsável pela catraca.** Não considerar o fluxo liberado para produção antes dessa aprovação.

## Para a próxima turma

Leia primeiro [docs/passagem-do-projeto.md](docs/passagem-do-projeto.md). Veja também o [modelo de dados](docs/modelo-de-dados.md), o [token de serviço](docs/token-servico-suap.md), as [decisões e limitações](docs/decisoes-de-projeto.md) e a [solução de problemas](docs/solucao-de-problemas.md).

**Pronto:** as rotas listadas em "Endpoints", PostgreSQL com Docker, publicação no Render, coleção Postman, chave e limite de requisições da catraca e filtros do histórico.

**Falta:**

- CRUD incompleto: catraca só tem cadastro; administrador só cadastra e revoga (sem listagem); o histórico só recebe registros.
- Regras para prestadores e terceirizados: dependem de decisão do campus e de liberação do SUAP/DGTI.

**Dependências externas (DGTI):**

- Token de serviço do SUAP que não expire. Hoje o access dura cerca de 1 h e o refresh cerca de 24 h, e precisam ser renovados.
- Liberação do IP do servidor. O login pelo SUAP pode ser bloqueado em algumas redes (por exemplo, a do IFPB); teste também de outra rede.

**Hospedagem (Render, plano gratuito):**

- O serviço dorme após cerca de 15 minutos sem uso; a primeira requisição depois disso demora.
- O Postgres gratuito expira cerca de 30 dias após a criação (confira a data no painel). Antes disso, faça backup e migre para um banco persistente/pago, ou recrie o banco e repovoe (o primeiro administrador volta por `ADMIN_INICIAL`; as catracas precisam ser recadastradas, e o `catraca_id` pode mudar).

**Combinar com a equipe da catraca/app:** envio do cabeçalho `X-Chave-Acesso-Catraca` e `catraca_id` como texto de dígitos (`"1"`, não `1`).

**Limites e IP (risco em aberto):** os limites por IP usam `request.remote_addr`, sem ler `X-Forwarded-For`. Atrás do proxy do Render, esse endereço provavelmente é o do proxy, e vários clientes dividem o mesmo contador (no login, 20 tentativas por janela para todos). Um `ProxyFix` não foi adicionado porque o número de proxies na frente do serviço não foi confirmado: um valor baixo não resolve e um valor alto permite forjar o IP. Para resolver, registre temporariamente o `X-Forwarded-For` de uma requisição no serviço publicado, conte os saltos confiáveis e só então ligue o `ProxyFix` com esse número. Enquanto isso, se houver bloqueios indevidos, aumente `LOGIN_LIMITE_IP` no painel.

**Rodar do zero:**

1. Instale Python 3.10+ e Docker e clone o repositório.
2. Siga "Executar localmente".
3. Ajuste o `.env` conforme "Variáveis de ambiente" e "Banco de dados com Docker".
4. Siga "Primeiros passos como administrador".
5. Para publicar, siga "Publicar no Render".

## Estrutura do projeto

```text
app/
  __init__.py        create_app(): monta a aplicação e registra os blueprints
  config.py          configuração lida das variáveis de ambiente
  db/                connection.py (conexão) e schema.py (criação das tabelas)
  models/            classes de dados (catraca.py)
  services/          regras de negócio, sem Flask (suap, suap_token, auth, admin,
                     catraca, historico, login_limit)
  v1/                camada HTTP da API: um módulo por recurso
    status.py, acessos.py (validar e histórico), administradores.py,
    catracas.py, auth.py, além de limite.py (limite de tentativas) e
    decoradores.py (exigir_administrador)
tests/               espelha app/: v1/ (rotas) e services/ (regras); conftest.py na raiz
docs/                passagem do projeto, documentação da API, coleção Postman e guia de token de teste
run.py               inicia o servidor de desenvolvimento
render.yaml          publicação no Render
docker-compose.yml   PostgreSQL local
```
