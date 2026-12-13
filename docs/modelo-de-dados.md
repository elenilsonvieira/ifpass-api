# Modelo de dados

PostgreSQL com quatro tabelas, criadas por `init_db()` em [app/db/schema.py](../app/db/schema.py).

## Relações

```mermaid
erDiagram
    catracas ||--o{ historico_acessos : "catraca_id (ON DELETE RESTRICT)"
    catracas {
        serial id PK
        text nome
        text campus
    }
    historico_acessos {
        serial id PK
        text matricula
        integer catraca_id FK
        timestamp data_hora
        text resultado
        text detalhes_erro
        text catraca
        text campus
        text tipo_usuario
    }
    administradores {
        text matricula PK
        text criado_por
        timestamp criado_em
    }
    limites_login {
        text chave PK
        integer tentativas
        double expira_em
    }
```

- A **única** chave estrangeira é `historico_acessos.catraca_id` → `catracas.id`, com `ON DELETE RESTRICT`. Consequência: não é possível apagar uma catraca que já tem histórico. Uma futura rota de exclusão precisa tratar esse caso (por exemplo, desativar em vez de apagar).
- **Não há tabela de usuários.** A matrícula é texto, porque a fonte é o SUAP. Nome, tipo e vínculo são consultados no SUAP quando necessários.
- Do SUAP, nada é gravado no histórico. `catraca` e `campus` são cópias da tabela `catracas` no momento do acesso, e `tipo_usuario` é deduzido do tamanho da matrícula (12 = aluno, 7 = servidor). Na tabela `administradores` fica só a matrícula.

## catracas

Catracas autorizadas a validar acessos.

| Coluna | Tipo | Nulo? | Padrão |
|---|---|---|---|
| `id` | `SERIAL` (chave primária) | não | sequência |
| `nome` | `TEXT` | não | |
| `campus` | `TEXT` | não | |

- **Escreve:** `cadastrar_catraca` (`POST /v1/administradores/catracas`).
- **Lê:** `buscar_por_id` (`POST /v1/acessos/validar`).

## historico_acessos

Uma linha por tentativa em `/v1/acessos/validar` que passou pela chave (quando exigida) e pelo limite.

| Coluna | Tipo | Nulo? | Padrão | Conteúdo gravado |
|---|---|---|---|---|
| `id` | `SERIAL` (chave primária) | não | sequência | |
| `matricula` | `TEXT` | sim | | o texto **como foi enviado**, mesmo inválido; nulo se não veio texto |
| `catraca_id` | `INTEGER` (chave estrangeira) | sim | | só quando a catraca existe |
| `data_hora` | `TIMESTAMP` (sem fuso) | sim | `CURRENT_TIMESTAMP` | a aplicação grava `datetime.now()`, o horário do servidor |
| `resultado` | `TEXT` | não | | `Liberado` ou `Negado` |
| `detalhes_erro` | `TEXT` | sim | | código de erro da resposta |
| `catraca` | `TEXT` | sim | | nome da catraca; se não existir, o `catraca_id` informado |
| `campus` | `TEXT` | sim | | só quando a catraca existe |
| `tipo_usuario` | `TEXT` | sim | | `aluno`, `servidor` ou nulo |

- Índices: `idx_historico_catraca (catraca_id)` e `idx_historico_matricula_data (matricula, data_hora DESC)`.
- **Escreve:** `registrar_tentativa_acesso` (`/v1/acessos/validar`). Se a gravação falhar, a resposta segue normal e só há um log de erro.
- **Lê:** `listar_por_matricula` (`POST /v1/acessos/historico`).
- Como `data_hora` não tem fuso, o horário depende do fuso do servidor. O fuso do servidor no Render está **(a confirmar)**.
- Não há política de retenção nem de limpeza: a tabela só cresce.

## limites_login

Contadores dos limites de tentativas (login e catraca).

| Coluna | Tipo | Nulo? | Conteúdo |
|---|---|---|---|
| `chave` | `TEXT` (chave primária) | não | hash SHA-256 |
| `tentativas` | `INTEGER` | não | total na janela |
| `expira_em` | `DOUBLE PRECISION` | não | fim da janela, em segundos (epoch) |

- Índice: `idx_limites_login_expira (expira_em)`.
- **Escreve e lê:** `LoginLimiter` ([app/services/login_limit.py](../app/services/login_limit.py)).
- A chave é o SHA-256 de `<namespace>:ip:<ip>` ou `<namespace>:matricula:<matricula>`, com namespace `login` ou `catraca`. Assim, IP e matrícula não ficam legíveis na tabela e os dois contadores são independentes.
- **Janela fixa:** começa na primeira requisição admitida; as seguintes só incrementam o contador, sem adiar o fim. Requisições bloqueadas não contam.
- A cada chamada as linhas expiradas são apagadas.
- A cada chamada é feito `LOCK TABLE limites_login IN SHARE ROW EXCLUSIVE MODE`, em uma conexão própria. Consequência: mais uma ida ao banco por requisição, e as verificações de limite são feitas uma de cada vez. É aceitável na escala atual.

## administradores

Matrículas com permissão administrativa.

| Coluna | Tipo | Nulo? | Padrão |
|---|---|---|---|
| `matricula` | `TEXT` (chave primária) | não | |
| `criado_por` | `TEXT` | sim | (`sistema` para o `ADMIN_INICIAL`) |
| `criado_em` | `TIMESTAMP` | sim | `CURRENT_TIMESTAMP` |

- **Escreve:** `init_db` (`ADMIN_INICIAL`), `cadastrar_administrador` e `revogar_administrador` (`/v1/administradores`).
- **Lê:** `eh_administrador` (rotas administrativas e histórico de terceiros) e `cadastrar_catraca`.
- Se o `ADMIN_INICIAL` for revogado e a variável continuar definida, ele **volta a ser cadastrado** na próxima inicialização.

## init_db()

Roda sempre que a aplicação é criada. Ela:

1. cria tabelas e índices que não existem (`IF NOT EXISTS`);
2. aplica `ADD COLUMN IF NOT EXISTS` para `catraca`, `campus` e `tipo_usuario` do histórico;
3. cadastra o `ADMIN_INICIAL`, se for uma matrícula de 7 ou 12 dígitos.

Ela **não migra esquemas antigos**: não muda tipo de coluna, restrição nem chave.

### Recriar o banco local

> **Atenção:** os passos abaixo apagam os dados. Use só no banco local, nunca no do Render sem backup.

Com o contêiner no ar, faça primeiro um backup (PowerShell):

```powershell
docker exec ifpass-postgres pg_dump -U ifpass -f /tmp/backup.sql ifpass
docker cp ifpass-postgres:/tmp/backup.sql ./backup-ifpass.sql
```

O arquivo contém matrículas: guarde fora do repositório e não faça commit dele.

Depois apague as tabelas e inicie a API, que as recria:

```bash
docker exec ifpass-postgres psql -U ifpass -d ifpass -c "DROP TABLE IF EXISTS historico_acessos, limites_login, administradores, catracas CASCADE"
python run.py
```

Alternativa que apaga o volume inteiro: `docker compose down -v` seguido de `docker compose up -d`.

As catracas precisam ser cadastradas de novo, e o `catraca_id` pode mudar.

**Melhoria futura:** adotar migrações versionadas (Alembic ou similar).
