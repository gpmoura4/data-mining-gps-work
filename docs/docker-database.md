# Gerenciamento do Banco de Dados via Docker

Referência rápida para subir, parar e reiniciar o PostgreSQL+PostGIS do projeto.
Todos os comandos devem ser executados a partir da **raiz do repositório** (onde está o `docker-compose.yml`).

---

## Serviços disponíveis

| Serviço | Container | Porta padrão | Ativação |
|---------|-----------|-------------|---------|
| PostgreSQL 16 + PostGIS 3.4 | `gps_bus_postgres` | `5432` | sempre |
| pgAdmin 4 | `gps_bus_pgadmin` | `5050` | somente com `--profile tools` |

---

## Subir o banco (uso normal)

```bash
docker compose up -d
```

- Inicia apenas o `postgres` (o pgAdmin está no profile `tools` e não sobe por padrão).
- Os dados persistem no volume `gps_bus_postgres_data` entre reinicializações.
- Aguarde o healthcheck ficar `healthy` antes de conectar (pode levar ~30 s na primeira vez):

```bash
docker compose ps
# Esperado: gps_bus_postgres   running (healthy)
```

### Subir também o pgAdmin

```bash
docker compose --profile tools up -d
# Acesso: http://localhost:5050
# Login: admin@gps.com / admin123  (ou valores do .env)
```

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

## Fluxo resumido

```
Primeira vez / após down -v:
  docker compose up -d  →  aguardar healthy  →  pipeline de ingestão

Uso diário:
  docker compose start   (subir)
  docker compose stop    (parar, dados preservados)
  docker compose restart (reiniciar processo)

Limpeza total:
  docker compose down -v  (apaga tudo)
```
