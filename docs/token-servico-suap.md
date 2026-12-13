# Token de serviço do SUAP

## O que é e por que existe

A catraca envia só a matrícula, sem senha. Para consultar o vínculo no SUAP, a API usa um token próprio do serviço, configurado no servidor.

| Usa o token de serviço | Não usa (usa o token de quem fez login) |
|---|---|
| `POST /v1/acessos/validar` | `POST /v1/auth/login` |
| nomes em `POST /v1/acessos/historico` | autenticação nas rotas administrativas |
| consulta do novo administrador em `POST /v1/administradores` | |

Sem um token válido, a catraca para de validar, e o histórico com registros não carrega.

**(a confirmar com o professor/DGTI):** de qual conta institucional é o token usado em produção.

## Como obter

1. Siga a seção 2 de [token-teste-postman.md](token-teste-postman.md): um `POST` em `/api/jwt/obtain_token/` do SUAP devolve `access` e `refresh`.
2. Use uma conta autorizada a consultar alunos e servidores.
3. Não registre os valores em commits, prints, logs ou documentação.

## Onde configurar

| Ambiente | Onde | Variáveis |
|---|---|---|
| Local | arquivo `.env` (não versionado) | `SUAP_TOKEN`, `SUAP_REFRESH_TOKEN` |
| Render | serviço web > **Environment** | as mesmas |

`SUAP_REFRESH_URL` só é necessária se o endpoint for diferente de `${SUAP_BASE_URL}/jwt/refresh_token/`.

## Validade

Pelo guia do projeto, o `access` dura cerca de **1 hora** e o `refresh` cerca de **24 horas**. Esses prazos **não foram verificados com credenciais reais** **(a confirmar)**. Quem define é o SUAP; o campo `exp` do JWT mostra o vencimento (decodifique localmente, sem enviar o token a sites).

## Renovação automática

Comportamento de [app/services/suap_token.py](../app/services/suap_token.py):

- Acontece **sob demanda**, quando uma requisição precisa do token. Não há tarefa em segundo plano.
- Renova se o `access` estiver ausente, vencido ou a menos de `SUAP_TOKEN_MARGEM_SEGUNDOS` (30) do vencimento, com `POST {"refresh": "..."}` no endpoint de renovação.
- Se o SUAP devolver um novo `refresh` (rotação), ele fica **só em memória**. As variáveis de ambiente não são alteradas.
- **Se o processo reiniciar**, a API volta a usar os valores das variáveis. Se eles já venceram (ou foram invalidados pela rotação **(a confirmar)**), a validação falha até a troca manual. No plano gratuito do Render, o serviço é desligado por inatividade, então reinícios são frequentes.
- Se ninguém usar a API por mais tempo que a validade do `refresh`, não há como renovar.

| Situação | Resposta em `/v1/acessos/validar` |
|---|---|
| `access` vencido e sem `refresh`, ou nenhum dos dois | `503 token_servico_expirado` |
| SUAP recusa o `refresh` (400, 401 ou 403) | `503 token_servico_expirado` |
| SUAP limita a renovação (429) | `429 limite_requisicoes` |
| Erro 5xx na renovação | `503 suap_indisponivel` |
| Falha de rede ou timeout na renovação | `503 erro_conexao` |

Nas rotas administrativas, o token de serviço expirado aparece como `503 suap_indisponivel`.

**Limitação:** se o SUAP recusar um `access` que ainda não venceu (por exemplo, revogado), a API não força a renovação e responde `401`. Reinicie o serviço depois de trocar os tokens.

## Renovação manual (quando o refresh vence)

Sintoma: `503 token_servico_expirado`. Obtenha um novo par (seção "Como obter") e troque as variáveis.

### Trocar tokens no Render

1. Abra o serviço web > **Environment**.
2. Edite `SUAP_TOKEN` e `SUAP_REFRESH_TOKEN`.
3. Salve (escolha a opção que faz o deploy, se o painel perguntar).
4. Aguarde o redeploy em **Events**.
5. Teste `GET /v1/status` e depois uma validação em `/v1/acessos/validar`.

Localmente: edite o `.env` e reinicie `python run.py`.

## Validar a renovação ao vivo

> A renovação automática **nunca foi validada ao vivo**: os testes usam respostas simuladas.

Para validar, em ambiente local:

1. No `.env`, deixe `SUAP_TOKEN=` **vazio** e preencha só `SUAP_REFRESH_TOKEN` com um valor recém-obtido. Isso obriga a API a renovar na primeira consulta.
2. Confira se não há `SUAP_TOKEN` definido como variável do sistema (ela tem prioridade sobre o `.env`).
3. Suba a API e faça uma validação (ver "Primeiros passos como administrador" no [README](../README.md)).
4. Resultado:
   - `200` com `autorizado`: a renovação funcionou;
   - `503 token_servico_expirado`: o SUAP recusou o `refresh` ou a resposta não trouxe `access`;
   - `503 suap_indisponivel` ou `erro_conexao`: confira `SUAP_REFRESH_URL` e a rede.
5. Reinicie a API e repita. Se falhar na segunda vez, o SUAP provavelmente invalida o `refresh` antigo ao rotacionar.
6. Anote o resultado neste arquivo, sem copiar tokens nem respostas do SUAP.

## Solução definitiva

**(a confirmar com o professor/DGTI):** pedir ao DGTI um **token de serviço que não expire**, em conta institucional, com **liberação do IP do servidor**.
