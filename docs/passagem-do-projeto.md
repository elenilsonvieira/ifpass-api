# Passagem do projeto

Comece por aqui.

## Quem chama o quê

| Cliente | Rotas | Autenticação |
|---|---|---|
| Aplicativo móvel | `POST /v1/auth/login`, `POST /v1/acessos/historico` | matrícula e senha do SUAP no corpo |
| Controlador da catraca | `POST /v1/acessos/validar` | cabeçalho `X-Chave-Acesso-Catraca` (quando configurada) |
| Administradores | `POST /v1/administradores`, `DELETE /v1/administradores/<matricula_alvo>`, `POST /v1/administradores/catracas`, histórico com `matricula_alvo` | matrícula e senha de administrador no corpo |
| Monitoramento | `GET /v1/status` | nenhuma |

Exemplos e erros por rota: [README](../README.md#endpoints) e [openapi.yaml](openapi.yaml).

## O que o controlador da catraca deve fazer

O `catraca_id` vai como **texto de dígitos** (`"1"`, não `1`). Decida pelo status **e** pelo campo `erro`: alguns status têm mais de uma causa.

| Resposta | Significado | O que fazer |
|---|---|---|
| `200` com `autorizado: true` | Vínculo ativo | Liberar |
| `200` com `autorizado: false` | Vínculo não ativo ou matrícula não encontrada | Não liberar |
| `400` | Requisição mal formada | Corrigir a integração; não repetir igual |
| `401 chave_acesso_catraca_ausente` ou `403 chave_acesso_catraca_invalida` | Problema de **configuração** | Alertar a manutenção; **não** é acesso negado à pessoa |
| `403 catraca_nao_cadastrada` | `catraca_id` errado | Alertar a manutenção |
| `401` ou `403` com `"origem":"SUAP"` | O SUAP recusou o serviço | Tratar como indisponibilidade e alertar |
| `429` | Limite excedido | Aguardar o `Retry-After` (ou um intervalo, se não vier) antes de repetir |
| `5xx`, timeout ou sem rede | Indisponibilidade temporária | **Nunca** tratar como acesso negado nem liberar sem validação; informar e permitir nova tentativa |

O tempo de espera do controlador deve tolerar o SUAP lento e a primeira requisição depois de o serviço dormir. O valor deve ser combinado com a equipe da catraca **(a confirmar)**.

## Operação no Render

| Item | Valor |
|---|---|
| Serviço | Web, Python, plano gratuito |
| Região | Oregon **(a confirmar no painel; não está no `render.yaml`)** |
| Branch de deploy | `main` **(a confirmar no painel)** |
| Health check | `/v1/status` |
| Build | `pip install -r requirements.txt` |
| Start | `gunicorn "app:create_app()" --bind 0.0.0.0:$PORT --workers 1 --timeout 30` |
| Banco | PostgreSQL gratuito, criado à parte |

**Variáveis no painel (preencher os valores):** `DATABASE_URL`, `ADMIN_INICIAL`, `CHAVE_ACESSO_CATRACA`, `SUAP_TOKEN`, `SUAP_REFRESH_TOKEN`, `SUAP_REFRESH_URL` (opcional). As demais têm valor no [render.yaml](../render.yaml).

Pontos de atenção:

- **O banco gratuito expira por volta de 05/01/2027** (confira a data no painel). Faça backup antes, ou o histórico, as catracas e os administradores serão perdidos.
- O serviço dorme após cerca de 15 minutos sem uso.
- **Deploy:** o disparo automático por commit não foi observado de forma confiável. Depois de um merge, confira **Events** e, se preciso, use **Manual Deploy > Deploy latest commit**.
- Alterar variável de ambiente dispara um redeploy; confira em **Events**.
- **Versão do Python:** o projeto não a fixa. O Render usa a versão padrão dele (3.14 nos logs de 13/12/2026), e a suíte foi validada localmente com 3.14.7. O padrão do Render pode mudar; para ter previsibilidade, fixe a versão com a variável `PYTHON_VERSION` ou um arquivo `.python-version`.

## Como trabalhar neste repositório

- Uma branch por tarefa, pull request, revisão e merge por quem integra.
- Nomes de branch: `feat/`, `fix/`, `docs/`, `refactor/` + descrição curta. Ex.: `fix/limite-catraca`.
- Commits em português no padrão `tipo: descrição` (`feat`, `fix`, `docs`, `refactor`).
- Nada de segredos em commits. O `.env` nunca é versionado, e `.vscode/` é ignorado.
- Os testes devem passar antes do PR:

  ```powershell
  docker compose up -d
  $env:DATABASE_URL = "postgresql://ifpass:ifpass@localhost:5433/ifpass"
  python -m pytest
  ```

- Histórico de tarefas e sprints: quadro **IFPass - API** no Trello (link fornecido pelo professor).

## Por onde a próxima turma começa

- [ ] Ler o [README](../README.md) e os arquivos de `docs/`.
- [ ] Rodar a API localmente.
- [ ] Rodar a suíte e ver todos os testes passarem.
- [ ] Importar a [coleção Postman](ifpass-api.postman_collection.json) e testar as rotas.
- [ ] Confirmar acesso ao painel do Render, ao repositório e ao quadro do Trello **(a confirmar com o professor quem concede)**.
- [ ] Conferir a data de expiração do banco e fazer backup.
- [ ] Confirmar com o professor/DGTI a conta do [token de serviço](token-servico-suap.md), o token permanente e a liberação do IP.
- [ ] Validar a renovação automática do token ao vivo.
- [ ] Combinar com a equipe da catraca a chave, o `catraca_id` e o tratamento das respostas.
- [ ] Priorizar as [melhorias sugeridas](decisoes-de-projeto.md#melhorias-sugeridas).
