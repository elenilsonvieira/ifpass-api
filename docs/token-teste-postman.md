# Gerar token de teste no Postman e rodar a API local

## 1. Preparar o ambiente local (Windows)

Abra o terminal na raiz do projeto. Execute:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Se já existir `.env`, preserve o arquivo e acrescente somente as variáveis ausentes.

## 2. Gerar um token diretamente no SUAP

1. Abra o Postman e crie uma requisição **POST** para `https://suap.ifpb.edu.br/api/jwt/obtain_token/`.
2. Em **Body > raw > JSON**, envie:

```json
{
  "username": "{{matricula_suap}}",
  "password": "{{senha_suap}}"
}
```

3. Configure as variáveis com sua matrícula e senha em um ambiente local ou no Vault do Postman. Não compartilhe nem exporte valores reais. Se usar Vault, utilize a referência correspondente (`{{vault:senha_suap}}`).
4. Clique em **Send**. O SUAP, se autenticar as credenciais, retorna os campos `access` e `refresh`. Eles são segredos; copie somente o necessário e não registre em logs, prints, commits ou documentação.
5. O prazo esperado para `access` é cerca de 1 hora e para `refresh`, cerca de 24 horas (conforme a tarefa). A duração real é determinada pelo SUAP. Não foi verificada com credenciais reais; confira o campo `exp` do JWT localmente, sem enviar o token a sites externos.
6. Quando necessário, obtenha novo token repetindo o login. O código do projeto prevê renovação em `/api/jwt/refresh_token/` com `{"refresh": "{{refresh_suap}}"}`; essa rota não foi validada ao vivo neste trabalho.

## 3. Configurar a API e iniciar

No `.env`, mantenha `FLASK_DEBUG=0`. Configure `SUAP_TOKEN` com o access de uma conta autorizada para consultas da catraca (o token de teste não precisa ser o mesmo da conta de login do app). Nunca versionar o `.env`.

```dotenv
SUAP_BASE_URL=https://suap.ifpb.edu.br/api
FLASK_DEBUG=0
SUAP_TOKEN=<access obtido no SUAP>
DATABASE_URL=postgresql://ifpass:ifpass@localhost:5433/ifpass
ADMIN_INICIAL=<MATRICULA_ADMINISTRADORA>
# Opcional no desenvolvimento; vazia = /validar sem chave.
CHAVE_ACESSO_CATRACA=<chave-da-catraca>
LOGIN_LIMITE_IP=20
LOGIN_LIMITE_MATRICULA=5
LOGIN_JANELA_SEGUNDOS=900
```

O banco precisa estar no ar antes de iniciar a API (`docker compose up -d`, porta 5433 por padrão). `ADMIN_INICIAL` é a matrícula do primeiro administrador, cadastrada na inicialização.

```powershell
python run.py
```

Acesse `GET http://127.0.0.1:5000/v1/status` no Postman. Resultado esperado: `200` com `{"status":"ok"}`.

## 4. Testar o login local

Crie uma requisição **POST** `http://127.0.0.1:5000/v1/auth/login`, em **Body > raw > JSON**:

```json
{
  "matricula": "{{matricula_suap}}",
  "senha": "{{senha_suap}}"
}
```

O login faz autenticação real no SUAP (não há modo simulado). Em caso de sucesso, o retorno da IFPASS contém apenas os dados do usuário, por exemplo:

```json
{
  "usuario": {
    "matricula": "202400000001",
    "nome": "Pessoa Exemplo",
    "tipo": "aluno"
  }
}
```

O access e o refresh são usados/descartados internamente, sem aparecer na resposta da IFPASS. Não confundir a resposta da IFPASS com a resposta da autenticação diretamente no SUAP.

## 5. Testar o bloqueio sem sobrecarregar o SUAP

Prefira os testes automatizados com SUAP simulado por mocks:

```powershell
python -m pytest tests/v1/test_auth.py tests/v1/test_auth_limite_login.py -q
```

Para uma demonstração no Postman sem chamar o SUAP, envie uma matrícula de formato válido e senha vazia: as primeiras 5 requisições para essa matrícula retornam 400; a sexta retorna 429 (supondo contadores vazios). Todas as requisições admitidas contam, inclusive sucessos e entradas inválidas. Envie as requisições em JSON; o cabeçalho `Retry-After` informa quantos segundos aguardar.

```json
{
  "erro": "limite_tentativas",
  "mensagem": "Muitas tentativas de login. Tente novamente mais tarde."
}
```

Os limites são independentes: 5 por matrícula válida e 20 por IP, durante uma janela de 900 segundos iniciada na primeira tentativa admitida. Os valores podem ser alterados no `.env`; reinicie a API após editar. O contador não é zerado após sucesso e requisições já bloqueadas não consomem novas tentativas. Os contadores ficam na tabela `limites_login` do Postgres e são conservados até expirar, inclusive após reiniciar a aplicação.

## 6. Cadastrar a catraca e testar a validação local

A catraca precisa estar cadastrada antes do teste. Como administrador (a matrícula de `ADMIN_INICIAL`), envie **POST** `http://127.0.0.1:5000/v1/administradores/catracas`:

```json
{
  "matricula": "{{matricula_suap}}",
  "senha": "{{senha_suap}}",
  "nome": "Portaria Guarabira",
  "campus": "Guarabira"
}
```

A resposta `201` traz o `id` numérico da catraca; guarde-o:

```json
{"catraca": {"id": 1, "nome": "Portaria Guarabira", "campus": "Guarabira"}}
```

Depois envie **POST** `http://127.0.0.1:5000/v1/acessos/validar`, usando esse id (como texto) em `catraca_id`. Se `CHAVE_ACESSO_CATRACA` estiver configurada, envie também o cabeçalho `X-Chave-Acesso-Catraca: <chave-da-catraca>`:

```json
{
  "matricula": "{{matricula_suap}}",
  "catraca_id": "1"
}
```

Uma catraca não cadastrada retorna `403 catraca_nao_cadastrada`.

A API usa `SUAP_TOKEN` no servidor; não envie senha nem token do SUAP na requisição da catraca. O retorno esperado de uma consulta bem-sucedida é `{"autorizado": true}` ou `{"autorizado": false}`, conforme o vínculo. Em caso de token de serviço ausente/expirado, retorna 503; gere um novo access e atualize `.env`, reiniciando a API.

## Observações de implantação

- O IP é `request.remote_addr`, sem confiar em `X-Forwarded-For` fornecido pelo cliente. Em ambiente com proxy reverso, configure a resolução de IP somente após verificar a quantidade de proxies confiáveis; do contrário, clientes podem compartilhar o mesmo IP de origem.
- Os contadores ficam no Postgres, compartilhados entre processos e instâncias que usam o mesmo banco.
- Nunca envie segredos por URL/query string. Use HTTPS fora de localhost e mantenha logs de proxy/APM sem corpo ou cabeçalhos de autenticação. Não habilite depuração HTTP.
