# ifpass-api

API Flask do projeto **Catraca IFPB**. O login de pessoas usa matrícula e senha do SUAP; a validação da catraca usa somente a matrícula e o identificador da catraca, autenticando a consulta com um token de serviço mantido em memória.

## Executar localmente

Requer Python 3.10+.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # no Windows: copy .env.example .env
docker compose up -d  # sobe o Postgres local
python run.py
```

Configure `.env` com `SUAP_TOKEN` e `SUAP_REFRESH_TOKEN` fornecidos para a integração. Nunca versione valores reais desses segredos. `DATABASE_URL` aponta para o banco Postgres (o padrão corresponde ao do `docker-compose.yml`) e `ADMIN_INICIAL` define a matrícula do primeiro administrador, cadastrada na inicialização. Para testes (com o banco no ar):

```bash
pytest
```

## Endpoints

| Método | Rota | Finalidade |
|---|---|---|
| GET | `/v1/status` | Health check |
| POST | `/v1/auth/login` | Login de aluno ou servidor, com dados básicos do usuário |
| POST | `/v1/acessos/validar` | Validação sem senha para a catraca |

### Login — `POST /v1/auth/login`

O aplicativo envia a matrícula (12 dígitos para aluno ou 7 para servidor) e a senha pessoal do SUAP. A API autentica no SUAP, consulta o registro correspondente e devolve somente os campos mínimos do perfil. O access token e o refresh token do SUAP são usados internamente e nunca são devolvidos ao aplicativo.

**Requisição**

```json
{"matricula":"202400000001","senha":"SENHA_DO_USUARIO"}
```

**Resposta `200`**

```json
{
  "usuario":{"matricula":"202400000001","nome":"Nome do Aluno","tipo":"aluno"}
}
```

O login não persiste senha, access token, refresh token ou perfil no banco. Use HTTPS. A senha é usada somente na chamada de autenticação ao SUAP.

O login também limita tentativas por IP e por matrícula. Os padrões são 20 tentativas por IP, 5 por matrícula em uma janela de 120 segundos. Ao atingir o limite, a API responde `429 limite_tentativas`, inclui `Retry-After` em segundos e `Cache-Control: no-store`. Requisições com corpo inválido também contam no limite por IP.

### Fluxo da catraca — `POST /v1/acessos/validar`

A catraca **não envia nem solicita senha**. O aplicativo/controlador envia somente matrícula e `catraca_id`. A API obtém o token de serviço configurado no servidor, consulta aluno ou servidor no SUAP e verifica vínculo/situação ativa. **Não há filtro pelo Campus Guarabira**: a autorização considera a situação do vínculo retornada pelo SUAP, independentemente do campus.

**Requisição**

```json
{"matricula":"202400000001","catraca_id":"CATRACA-01"}
```

**Resposta `200`**

```json
{"autorizado":true}
```

Matrícula de aluno: 12 dígitos. Matrícula de servidor: 7 dígitos. A catraca precisa estar listada em `CATRACAS_CADASTRADAS`.

### Erros HTTP

Todos os erros seguem o formato `{"erro":"codigo","mensagem":"descrição"}` (erros originados no SUAP podem incluir `origem` e `status_suap`; detalhes brutos do SUAP nunca são expostos).

| HTTP | Códigos comuns | Significado |
|---|---|---|
| 400 | `corpo_invalido`, `matricula_invalida`, `catraca_ausente`, `credenciais_invalidas` | Dados enviados inválidos |
| 401 | `credenciais_invalidas` | Matrícula/senha recusadas no login |
| 403 | `catraca_nao_cadastrada`, `acesso_negado` | Catraca não cadastrada ou operação proibida |
| 404 | `usuario_nao_encontrado` | SUAP autenticou, mas não localizou o cadastro |
| 429 | `limite_tentativas`, `limite_requisicoes` | Limite local de login por IP/matrícula ou limite de requisições do SUAP; respeite `Retry-After` quando enviado |
| 502 | `resposta_invalida`, `recurso_nao_encontrado`, `erro_suap` | Resposta inesperada/incompatível do SUAP |
| 503 | `token_servico_expirado`, `timeout`, `erro_conexao`, `suap_indisponivel` | Token de serviço não pôde ser renovado ou SUAP indisponível |

Um erro `503` nunca deve ser interpretado como acesso negado. O cliente deve apresentar indisponibilidade temporária e permitir nova tentativa. Em `429`, respeite o intervalo de espera antes de repetir.

## Token de serviço e renovação

O token de serviço é distinto do access token pessoal usado internamente durante o login. Configure no ambiente do servidor:

- `SUAP_TOKEN`: access token JWT atual;
- `SUAP_REFRESH_TOKEN`: refresh token correspondente;
- `SUAP_REFRESH_URL`: opcional; por padrão `${SUAP_BASE_URL}/jwt/refresh_token/`;
- `SUAP_TOKEN_MARGEM_SEGUNDOS`: antecedência para renovar antes do `exp` (padrão 30).

Quando o access token estiver vencido ou próximo de vencer, a API faz `POST` ao endpoint de refresh com `{"refresh":"..."}`. Se o SUAP rotacionar o refresh token, o novo valor é mantido somente em memória até o processo reiniciar. Em caso de refresh inválido/expirado, a API retorna `503 token_servico_expirado`; será necessário cadastrar um novo par de tokens no ambiente. Falhas `429` são repassadas como `429`. Não há persistência de tokens nem de senhas.

## Histórico

As tentativas da catraca são registradas no Postgres com matrícula, catraca, horário, resultado e código de erro. Senhas e tokens não são gravados.

## Render

O `render.yaml` configura o serviço e declara `SUAP_TOKEN`, `SUAP_REFRESH_TOKEN` e `SUAP_REFRESH_URL` como segredos a preencher manualmente. Para publicar:

1. No Render, crie/atualize o Blueprint conectado ao repositório e branch desejada.
2. Abra **Environment** do serviço e informe `SUAP_TOKEN` e `SUAP_REFRESH_TOKEN` usando os campos secretos. Informe `SUAP_REFRESH_URL` somente se o endpoint for diferente do padrão.
3. Salve e aguarde o deploy. Não coloque os valores no `render.yaml`, README, commits ou logs.
4. Teste `GET https://<servico>.onrender.com/v1/status` e depois os endpoints em ambiente autorizado.

**A publicação e o teste com o aplicativo dependem da validação prévia da equipe responsável pela catraca.** Não considerar o fluxo liberado para produção antes dessa aprovação.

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
docs/                documentação da API (openapi.yaml)
run.py               inicia o servidor de desenvolvimento
render.yaml          publicação no Render
docker-compose.yml   PostgreSQL local
```
