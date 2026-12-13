# Decisões de projeto

## Decisões

| Contexto | Decisão | Consequência |
|---|---|---|
| A API não mantém sessão | O login não devolve token; as rotas autenticadas recebem matrícula e senha no corpo | O aplicativo precisa manter a senha enquanto a sessão durar, HTTPS é obrigatório e cada chamada autenticada vai ao SUAP |
| A pessoa não digita senha na catraca | `/v1/acessos/validar` usa o token de serviço do servidor; a catraca se identifica por uma chave opcional no cabeçalho `X-Chave-Acesso-Catraca` | A chave só é exigida quando `CHAVE_ACESSO_CATRACA` está configurada. Sem ela, a rota é aberta |
| Quem não tem a chave não pode travar a catraca | Ordem: chave → limite → corpo → catraca → SUAP → histórico | Recusas pela chave não consomem o limite nem entram no histórico |
| Os limites precisam valer entre processos e reinícios | Contadores no PostgreSQL | Uma ida ao banco a mais por requisição ([detalhes](modelo-de-dados.md#limites_login)) |
| O tráfego da catraca é muito maior que o de login | Contadores separados; catraca com 1200 por IP e 120 por matrícula a cada 60 s; login com 20 e 5 a cada 900 s (padrões do código) | Um não consome o limite do outro. O limite de login vale também para histórico e rotas administrativas |
| Dados pessoais devem ficar no SUAP | Nomes não são gravados; o histórico consulta o SUAP a cada leitura | A leitura fica mais lenta e depende do SUAP e do token de serviço |
| Ambiente local simples | Docker apenas para o PostgreSQL. **A API não tem Dockerfile** | É preciso Python instalado. Conteinerizar a API é uma melhoria possível |
| Plano gratuito do Render | `gunicorn` com 1 worker e timeout de 30 s ([render.yaml](../render.yaml)) | Com o worker padrão, as requisições são atendidas uma de cada vez: um SUAP lento atrasa as demais |

## Limitações e inconsistências conhecidas

1. **Cadastro de administrador com token de serviço recusado.** Se o SUAP recusar o token de serviço (401) ao consultar o indicado, `POST /v1/administradores` responde `401 credenciais_invalidas`, o que sugere senha errada de quem pediu.
2. **429 do SUAP muda de código.** No cadastro de catraca, um 429 na autenticação vira `503 falha_suap`. Na consulta de nomes do histórico, vira `502` (com `erro` igual a `limite_requisicoes`).
3. **Corpo que não é objeto JSON em `/v1/acessos/validar`** retorna `400 matricula_invalida`, e não `corpo_invalido`.
4. **Dois formatos de erro 500.** O login devolve `{"erro":"erro_interno","mensagem":"..."}`; as demais rotas, `{"erro":"erro interno"}`, sem `mensagem`.
5. **IP atrás do proxy do Render.** Ver "Limites e IP" em [Para a próxima turma](../README.md#para-a-próxima-turma).
6. **Cobertura parcial.**
   - Os testes simulam o SUAP: nada é validado contra o SUAP real, nem `gunicorn`, Render ou Docker.
   - Não há teste para `409 administrador_existente`, `404 administrador_nao_encontrado`, falha do SUAP na consulta de nomes do histórico (`502`/`503`), o erro 500 genérico nem a migração de esquema.
   - A coleção Postman tem requisições para as sete rotas, mas só verifica cenários de sucesso.
7. **Código sem uso pelas rotas.** `exigir_administrador` ([decoradores.py](../app/v1/decoradores.py)) e `confirmar_dono_token` ([suap.py](../app/services/suap.py)) aparecem nos testes, mas nenhuma rota os usa; `invalidar_token` ([suap_token.py](../app/services/suap_token.py)) não é chamado.

## Melhorias sugeridas

- CRUD completo: listar, editar e desativar catraca; listar administradores.
- `ProxyFix` com o número de proxies medido no serviço publicado.
- Token de serviço permanente (DGTI).
- Banco persistente, backups e migrações.
- Dockerfile da API.
- Regras para prestadores e terceirizados.
- Fixar a versão do Python no Render.
