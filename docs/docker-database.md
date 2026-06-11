# Gerenciamento do Banco de Dados via Docker

Referência rápida para subir, parar e reiniciar o PostgreSQL+PostGIS do projeto.
Todos os comandos devem ser executados a partir da **raiz do repositório** (onde está o `docker-compose.yml`).

---

## Serviços disponíveis

| Serviço | Container | Porta padrão | Ativação |
|---------|-----------|-------------|---------|
| PostgreSQL 16 + PostGIS 3.4 | `gps_bus_postgres` | `5432` (`DB_PORT`) | sempre |
| pgAdmin 4 | `gps_bus_pgadmin` | `5050` (`PGADMIN_PORT`) | somente com `--profile tools` |

> As portas do host são configuráveis pelo `.env` (`DB_PORT`, `PGADMIN_PORT`). Se a porta já estiver
> ocupada por outro processo, o container falha ao subir — veja [Solução de problemas](#solução-de-problemas).

---

## Subir o banco (uso normal)

```bash
docker compose up -d postgres
```

- Nomear o serviço (`postgres`) deixa explícito que apenas o banco sobe — o pgAdmin está no profile `tools` e não é afetado.
- Os dados persistem no volume `gps_bus_postgres_data` entre reinicializações.
- Aguarde o healthcheck ficar `healthy` antes de conectar (pode levar ~30 s na primeira vez):

```bash
docker compose ps
# Esperado: gps_bus_postgres   Up (healthy)   0.0.0.0:5432->5432/tcp
```

### Subir também o pgAdmin

```bash
docker compose --profile tools up -d
```

Depois confirme que a porta foi **realmente publicada** no host (e não só que o container está `Up`):

```bash
docker compose port pgadmin 80
# Esperado: 0.0.0.0:5050   (ou o valor de PGADMIN_PORT)
```

- Acesso: `http://localhost:5050` (ou a porta definida em `PGADMIN_PORT`).
- O compose roda o pgAdmin em **modo desktop** (`PGADMIN_CONFIG_SERVER_MODE=False`): ele **não exibe tela de login** e abre direto na interface. As variáveis `PGADMIN_EMAIL`/`PGADMIN_PASSWORD` só são usadas internamente.
- Se o comando acima não retornar nada, a porta provavelmente está ocupada — veja [Solução de problemas](#solução-de-problemas).

---

## Parar o banco (dados preservados)

```bash
docker compose stop
```

Paralisa os containers **sem remover** dados, volumes ou rede.
Para subir novamente depois:

```bash
docker compose start
```

---

## Reiniciar o banco

```bash
docker compose restart
```

Equivale a `stop` + `start`. Use quando o processo do PostgreSQL travar ou para aplicar mudanças de configuração.

Para reiniciar apenas o PostgreSQL (sem afetar o pgAdmin, se estiver rodando):

```bash
docker compose restart postgres
```

---

## Derrubar completamente

### Manter os dados

```bash
docker compose down
```

Remove containers e rede, mas **preserva os volumes** (`gps_bus_postgres_data`, `gps_bus_postgres_logs`).
Os dados continuam disponíveis ao fazer `docker compose up -d` novamente.

### Remover tudo, incluindo os dados

> **Irreversível.** Todos os dados ingeridos serão perdidos.

```bash
docker compose down -v
```

A flag `-v` apaga os volumes. O próximo `docker compose up -d` recriará o banco do zero e executará os scripts de inicialização em `sql/`.

---

## Verificar status e logs

```bash
# Status dos containers
docker compose ps

# Logs em tempo real
docker compose logs -f postgres

# Últimas 50 linhas de log
docker compose logs --tail=50 postgres

# Verificar conexão diretamente
docker exec gps_bus_postgres pg_isready -U gps_user -d gps_bus_rio
```

---

## Acessar o banco via psql

```bash
# Shell interativo dentro do container
docker exec -it gps_bus_postgres psql -U gps_user -d gps_bus_rio

# Executar uma query diretamente
docker exec gps_bus_postgres psql -U gps_user -d gps_bus_rio \
  -c "SELECT COUNT(*) FROM gps.bus_tracking;"
```

---

## Solução de problemas

### `address already in use` ao subir um container

Mensagem típica:

```
Error response from daemon: ... failed to bind host port 0.0.0.0:5050/tcp: address already in use
```

Algum processo no host já ocupa a porta. Descubra qual:

```bash
ss -ltnp | grep -E ':5050'   # troque 5050 pela porta do erro
```

> Caso comum: a porta `5050` do pgAdmin pode colidir com o **VS Code** ou outro serviço local.

**Correção** — aponte o serviço para uma porta livre no `.env` e recrie o container:

```bash
# .env
PGADMIN_PORT=5480        # qualquer porta livre

docker compose --profile tools up -d --force-recreate pgadmin
docker compose port pgadmin 80   # confirme: 0.0.0.0:5480
```

### Container `Up` mas sem porta publicada

Se o `docker compose ps` mostra o pgAdmin `Up` porém com a coluna **PORTS vazia** (e `docker compose port pgadmin 80` não retorna nada), o container foi criado durante uma tentativa que falhou no bind da porta e ficou num estado inconsistente. Um `up -d` simples reaproveita esse container. Force a recriação:

```bash
docker compose --profile tools up -d --force-recreate pgadmin
```

---

## Fluxo resumido

```
Primeira vez / após down -v:
  docker compose up -d postgres  →  aguardar healthy  →  pipeline de ingestão

Uso diário:
  docker compose start   (subir)
  docker compose stop    (parar, dados preservados)
  docker compose restart (reiniciar processo)

Limpeza total:
  docker compose down -v  (apaga tudo)
```
