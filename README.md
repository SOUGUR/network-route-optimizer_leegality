<<<<<<< HEAD
# Network Route Optimization API

A Django REST Framework service that stores a **directed, latency-weighted network of server
nodes** in PostgreSQL and computes **minimum-latency routes with Dijkstra's algorithm**, keeping
a history of every executed route query.

## 1. Project overview

| | |
|---|---|
| Language / runtime | Python 3.12 |
| Framework | Django 5.2 LTS + Django REST Framework |
| Database | PostgreSQL 16 |
| API docs | OpenAPI 3 via drf-spectacular: `/api/docs/` (Swagger UI), `/api/schema/` |
| Quality tooling | pytest + pytest-django, Ruff, mypy (django-stubs) |

## 2. Problem statement

Given servers (nodes) connected by links with a latency, find the route between two servers
with the lowest cumulative latency, and let operators review past route queries.
The source of requirements is the supplied assessment PDF ("API Design for Network Route
Optimization").

## 3. Functional requirements

**Mandatory (from the PDF)**

| Endpoint | Purpose |
|---|---|
| `POST /nodes` | Add a node |
| `POST /edges` | Add an edge with latency |
| `POST /routes/shortest` | Shortest route between two nodes (Dijkstra) |
| `GET /routes/history` | Route query history with `source`, `destination`, `limit`, `date_from`, `date_to` filters |

**Optional (from the PDF, all implemented):** `GET /nodes`, `GET /edges`, `DELETE /nodes/{id}`, `DELETE /edges/{id}`.
**Extra (mine, not in the PDF):** `GET /health`, `/api/docs/`, `/api/schema/`.

## 4. Architecture overview

```mermaid
flowchart LR
    Client --> Views["Views (DRF APIView)"]
    Views --> Serializers["Serializers<br/>validation + response shape"]
    Views --> Services["Services<br/>business rules, history"]
    Services --> Repos["Repositories<br/>ORM access, error translation"]
    Services --> Dijkstra["graph/dijkstra.py<br/>pure function"]
    Repos --> DB[("PostgreSQL")]
    Views -. exceptions .-> Handler["Central exception handler<br/>error envelope"]
    Services -. raise .-> Domain["Domain exceptions"]
    Providers["providers.py<br/>(DI composition root)"] -. builds .-> Services
```

* **Views** parse and validate input, call one service method, serialize the result. No business logic.
* **Services** hold rules (self-loop rejection, existence checks, history recording).
* **Repositories** are the only code using the ORM; they translate `IntegrityError` into domain exceptions.
* **`graph/dijkstra.py`** has no Django or DB imports and is unit-tested in isolation.
* **Dependency injection:** services take repositories via their constructors; views take a
  `service_factory` class attribute wired in `providers.py`, overridable with
  `View.as_view(service_factory=...)` (used by the error-safety tests). No DI framework is used on purpose.

## 5. Technology stack

Django 5.2 LTS, DRF 3.16, drf-spectacular, psycopg 3, dj-database-url, gunicorn, pytest,
pytest-django, Ruff, mypy + django-stubs, Docker / Compose.

> The original brief preferred FastAPI/SQLAlchemy/Alembic/Pydantic; DRF was requested later, so
> SQLAlchemy→Django ORM, Alembic→Django migrations, Pydantic→DRF serializers, HTTPX→DRF `APIClient`.

## 6. Folder structure

```
network-route-optimizer/
├── README.md  Makefile  pyproject.toml  manage.py
├── requirements.txt  requirements-dev.txt  .env.example
├── Dockerfile  docker-compose.yml  .dockerignore  .gitignore
├── config/
│   ├── settings.py          # env-driven settings
│   ├── settings_test.py     # used by pytest and mypy
│   ├── urls.py  wsgi.py
├── network/
│   ├── models.py            # Node, Edge, RouteHistory
│   ├── migrations/0001_initial.py
│   ├── repositories.py      # data access
│   ├── services.py          # business logic
│   ├── providers.py         # DI wiring
│   ├── serializers.py       # validation + response schemas
│   ├── views.py  urls.py
│   ├── pagination.py        # bare-array pagination + headers
│   ├── parsers.py           # bounded JSON body size
│   ├── exceptions.py        # domain errors + central handler
│   └── graph/dijkstra.py    # pure algorithm
└── tests/
    ├── unit/                # algorithm
    ├── api/                 # endpoints, platform/error safety
    ├── integration/         # constraints, transactions, concurrency
    └── benchmarks/          # Dijkstra timings
```

## 7. Database schema and relationships

```mermaid
erDiagram
    NODE ||--o{ EDGE : "source (CASCADE)"
    NODE ||--o{ EDGE : "destination (CASCADE)"
    NODE { bigint id PK
           varchar64 name UK
           timestamptz created_at
           timestamptz updated_at }
    EDGE { bigint id PK
           bigint source_id FK
           bigint destination_id FK
           numeric12_3 latency
           timestamptz created_at
           timestamptz updated_at }
    ROUTE_HISTORY { bigint id PK
                    varchar64 source_name
                    varchar64 destination_name
                    varchar16 status
                    numeric14_3 total_latency
                    jsonb path
                    timestamptz created_at }
```

| Table | Constraints / indexes |
|---|---|
| `node` | `UNIQUE(name)` |
| `edge` | `UNIQUE(source_id, destination_id)` (also serves source lookups) · `CHECK(latency > 0)` · `CHECK(source_id <> destination_id)` · index on `destination_id` |
| `route_history` | **No foreign keys** (snapshot by value, see below) · `CHECK` that `FOUND` rows have path+latency and `NO_PATH` rows have neither · indexes `(source_name, destination_name, created_at DESC)` and `(created_at DESC)` |

* **Deletion:** deleting a node removes its incident edges. This cascade is performed by Django's
  deletion collector **inside one transaction** (not by a database-level `ON DELETE CASCADE`), so
  the node and its edges disappear atomically. Direct raw-SQL deletes of a node that still has
  edges would be refused by the FK, which is the safe failure mode.
* **History snapshots:** `route_history` stores node *names* and the path as JSON, so deleting or
  renaming graph rows never changes history.
* Migrations live in `network/migrations`; tables are never auto-created.

## 8. Algorithm explanation

Graph: adjacency list `dict[str, list[(neighbour, latency)]]`, built from **one** SQL query per route request.

1. Min-heap (`heapq`) of `(distance, node)`, seeded with the source.
2. Pop the smallest entry; skip it if the node is already settled (stale entry).
3. If it is the destination, reconstruct the path from the predecessor map and return.
4. Relax each outgoing edge: strictly shorter distance → update distance and predecessor, push;
   **equal** distance → keep the lexicographically smaller predecessor (determinism).
5. Heap exhausted → no path.

| | |
|---|---|
| Time | O((V + E) log V) |
| Space | O(V + E) |

**Why Dijkstra:** latencies are strictly positive, which is exactly its precondition; it is
optimal for single-source/single-target queries and simple to reason about. Bellman-Ford is
only needed for negative weights; Floyd-Warshall solves all-pairs (unneeded and O(V³)); A\* needs
coordinates for a heuristic that we do not have. The function raises `InvalidWeightError` for
zero, negative, NaN or infinite weights.

Arithmetic uses `Decimal` (stored as `NUMERIC(12,3)`) so sums such as `0.1 + 0.2` are exact and tie detection is reliable.

## 9. API endpoint documentation

Interactive docs: `/api/docs/`. Success bodies match the PDF exactly (unwrapped); only errors use the envelope.

| Method & path | Success | Failures |
|---|---|---|
| `POST /nodes` | **201** `{id, name}` | 400 `VALIDATION_ERROR`, 400 `DUPLICATE_NODE`, 413, 415 |
| `GET /nodes?limit&offset` | 200 `[{id, name}]` | 400 `VALIDATION_ERROR` |
| `DELETE /nodes/{id}` | 204 (edges cascaded) | 404 `NODE_NOT_FOUND` |
| `POST /edges` | **201** `{id, source, destination, latency}` | 400 `VALIDATION_ERROR`, `NODE_NOT_FOUND`, `SELF_LOOP_NOT_ALLOWED`, `DUPLICATE_EDGE` |
| `GET /edges?limit&offset` | 200 `[...]` | 400 |
| `DELETE /edges/{id}` | 204 | 404 `EDGE_NOT_FOUND` |
| `POST /routes/shortest` | **200** `{total_latency, path}` | 400 `VALIDATION_ERROR`, 400 `NODE_NOT_FOUND`, **404 `NO_PATH_EXISTS`** |
| `GET /routes/history` | 200 `[{id, source, destination, status, total_latency, path, created_at}]` | 400 `VALIDATION_ERROR` |
| `GET /health` | 200 `{"status":"ok","database":"up"}` | 503 |

**Validation rules.** Node name: string, 1–64 chars, `[A-Za-z0-9._-]+`, case-sensitive unique.
Latency: number in `[0.001, 1 000 000]`, at most 3 decimals, finite. Pagination: `limit` 1–100
(default 20), `offset` ≥ 0. Strings must really be strings (`123` is rejected). JSON body ≤ `MAX_REQUEST_BODY_BYTES`.

**History query parameters:** `source`, `destination` (exact match), `limit`, `offset`,
`date_from`, `date_to` (ISO 8601; use `Z`, or encode `+` as `%2B`; `date_from` ≤ `date_to`).
Newest first. Total and links are in the `X-Total-Count` and `Link` response headers.

## 10. Request and response examples

```bash
curl -X POST localhost:8000/nodes  -H 'Content-Type: application/json' -d '{"name":"ServerA"}'
# 201 {"id":1,"name":"ServerA"}

curl -X POST localhost:8000/edges  -H 'Content-Type: application/json' \
     -d '{"source":"ServerA","destination":"ServerB","latency":12.5}'
# 201 {"id":1,"source":"ServerA","destination":"ServerB","latency":12.5}

curl -X POST localhost:8000/routes/shortest -H 'Content-Type: application/json' \
     -d '{"source":"ServerA","destination":"ServerD"}'
# 200 {"total_latency":23.4,"path":["ServerA","ServerB","ServerD"]}
# 404 {"success":false,"error":{"code":"NO_PATH_EXISTS","message":"No path exists between ServerA and ServerD"}}

curl 'localhost:8000/routes/history?source=ServerA&limit=10&date_from=2026-02-20T00:00:00Z'
# 200 [{"id":2,"source":"ServerA","destination":"ServerD","status":"FOUND","total_latency":23.4,
#       "path":["ServerA","ServerB","ServerD"],"created_at":"2026-02-20T14:32:00.123456Z"}]
```

A failed query is stored with `"status":"NO_PATH","total_latency":null,"path":null`.

## 11. Error handling

Every error uses one envelope; `details` appears only for validation errors.

```json
{"success": false, "error": {"code": "NODE_NOT_FOUND", "message": "Source node 'X' does not exist."}}
```

Codes: `VALIDATION_ERROR`, `DUPLICATE_NODE`, `DUPLICATE_EDGE`, `NODE_NOT_FOUND`, `EDGE_NOT_FOUND`,
`SELF_LOOP_NOT_ALLOWED`, `NO_PATH_EXISTS`, `MALFORMED_REQUEST`, `METHOD_NOT_ALLOWED`,
`UNSUPPORTED_MEDIA_TYPE`, `REQUEST_TOO_LARGE`, `NOT_FOUND`, `DATABASE_UNAVAILABLE` (503),
`INTERNAL_ERROR` (500). Unexpected exceptions are logged server-side and returned as a generic
message; stack traces, SQL and hostnames never reach the client (covered by tests).

`NODE_NOT_FOUND` is **400** when a node is *referenced in a request body* and **404** when it is
*addressed in the URL* (`DELETE /nodes/{id}`).

## 12. Setup instructions (local development)

Requires Python 3.12+ and a running PostgreSQL.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # then edit; export the variables (e.g. `set -a; source .env; set +a`)
python manage.py migrate
python manage.py runserver      # http://127.0.0.1:8000/api/docs/
```

## 13. Environment configuration

| Variable | Required | Description |
|---|---|---|
| `DJANGO_SECRET_KEY` | yes | App fails fast if missing |
| `DATABASE_URL` | yes | `postgres://user:password@host:5432/dbname` |
| `DJANGO_DEBUG` | no | default `false` |
| `DJANGO_ALLOWED_HOSTS` | no | comma-separated, default `localhost,127.0.0.1` |
| `MAX_REQUEST_BODY_BYTES` | no | default 16384 |
| `LOG_LEVEL` | no | default `INFO` |
| `POSTGRES_DB/USER/PASSWORD/PORT` | Docker | consumed by `docker-compose.yml` |

No credentials are committed; `.env` is git-ignored.

## 14. Database migrations

```bash
python manage.py migrate                      # apply
python manage.py makemigrations network       # after changing models
python manage.py makemigrations --check --dry-run   # CI drift check
```
In Docker, the one-shot `migrate` service runs before `web` starts.

## 15. Running tests

Tests need PostgreSQL (JSONB, check constraints, real concurrency). `DATABASE_URL` must point to
a server whose user may `CREATE DATABASE`; pytest-django creates and drops a separate `test_<name>` database.

```bash
export DATABASE_URL=postgres://user:password@localhost:5432/route_optimizer
make test        # unit + API + integration
make bench       # Dijkstra timings (prints with -s)
make lint        # ruff
make typecheck   # mypy (export DATABASE_URL first; settings are loaded by the plugin)
```

| Suite | Covers |
|---|---|
| `tests/unit` | direct route, multiple routes, shortest selection, disconnected, source = destination, equal cost + insertion-order independence, decimal exactness, invalid weights, 20 000-node chain, randomized comparison with a Bellman-Ford reference |
| `tests/api` | every endpoint's success and failure paths, validation matrices, pagination, history filters/date range, deletion cascade, history survival, error envelope, no-leak 500/503, OpenAPI |
| `tests/integration` | DB constraints, repository error translation, rollback, cascade atomicity, history snapshot, concurrent duplicate creation, concurrent route queries during writes |

## 16. Running with Docker

```bash
cp .env.example .env            # set DJANGO_SECRET_KEY and POSTGRES_PASSWORD
docker compose up --build       # db -> migrate (one-shot) -> web
curl localhost:8000/health
```
Avoid characters such as `@ : / ?` in `POSTGRES_PASSWORD` (it is embedded in a URL).

## 17. Design assumptions

| # | Decision | Alternative |
|---|---|---|
| A1 | **Directed** graph; A→B does not imply B→A | Undirected |
| A2 | Duplicate edge = same ordered `(source, destination)` | Parallel edges |
| A3 | Self-loops rejected (400) | Allow; never useful with positive weights |
| A4 | Duplicate node → 400 (PDF says 400) | 409 |
| A5 | Unknown nodes in route/edge request → 400; 404 reserved for "no path" and missing URL resources | 404 |
| A6 | Success bodies unwrapped to match the PDF; errors use the envelope from the brief | Wrap all |
| A7 | History is a bare array, **newest first**; `offset` and headers added for pagination | Envelope; ascending |
| A8 | Failed queries stored (`NO_PATH`); invalid requests (400) not stored | Store everything |
| A9 | `source == destination` → 200, latency 0, path `[name]`, recorded | 400 |
| A10 | Ties: lexicographically smaller predecessor | Fewest hops |
| A11 | Latency `NUMERIC(12,3)`, `Decimal` math | Floats |
| A12 | Node deletion cascades to edges | Block with 409 |
| A13 | **No authentication** (scope decision for the assessment) | API keys / JWT |
| A14 | **Concurrency:** each route query reads all edges in one statement (a consistent snapshot under PostgreSQL READ COMMITTED); writers rely on unique constraints, violations map to 400. No in-process cache, so nothing can go stale | Cached graph + invalidation |

## 18. Known limitations

* The whole edge table is loaded for every route request (O(E) I/O). Fine at assessment scale; a
  cached or incrementally-maintained graph would be the next step for large networks.
* A node deleted between the existence check and the edge read can make a route query report
  `NO_PATH` instead of `NODE_NOT_FOUND` (narrow window; history still records what was answered).
* No authentication, rate limiting or throttling.
* Request-size limit relies on `Content-Length`; chunked uploads should be limited at the reverse proxy.
* Names are case-sensitive; latency has 3 decimal places.
* The Docker files and Compose stack were written but **not executed** in the authoring environment.
* Swagger UI loads its assets from a CDN.

## 19. Potential future improvements

`PATCH /edges/{id}` for latency, `409` for conflicts, cached graph with invalidation,
k-shortest paths, authentication and rate limiting, CI pipeline (`make check`), structured JSON logging and metrics.

### Benchmark note
`make bench` prints build and query timings for graphs of 1k / 10k / 50k nodes. Results depend on
the machine and on how much of the graph is explored before the destination is settled
(the algorithm stops early), so treat them as relative indicators, not scalability claims.
=======
# network-route-optimizer_leegality
Python backend API for network route optimization for leegality using Dijkstra's algorithm 
>>>>>>> cf0dbde0bed32dd749192019a6483cfd7b126ff5
