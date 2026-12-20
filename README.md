# Network Route Optimizer API

A Django REST API for managing a directed network and finding the route with the lowest total latency. I have used Dijkstra’s algorithm and PostgreSQL as Database.

## You can do following operations using APIs : 

- Add and list network nodes.

- Add and list one-way connections (edges) with latency values.

- Find the lowest-latency route between two nodes.

- View route lookup history.

- Run the API with Docker or Python.

## Requirements

For Docker, install Docker Desktop and make sure it is running.

For running Python directly, install Python 3.12 or newer and PostgreSQL.

## Run with Docker

Open PowerShell or a terminal in the project folder—the folder containing `docker-compose.yml`.

Create the environment file:

```
and add values for: 
1. DJANGO_SECRET_KEY
2. DJANGO_DEBUG
3. DJANGO_ALLOWED_HOSTS
4. MAX_REQUEST_BODY_BYTES
5. LOG_LEVEL

# --- PostgreSQL (used by docker-compose for the db service) ---
6. POSTGRES_DB=route_optimizer
7. POSTGRES_USER
8. POSTGRES_PASSWORD
9. POSTGRES_PORT

# --- Used when running the app OUTSIDE docker (local development) ---
# docker-compose builds its own DATABASE_URL from the POSTGRES_* values above.
DATABASE_URL=postgres://postgres:<password>@localhost:<port>/route_optimizer

```

Open `.env`. Set a private Django secret and a PostgreSQL password. For an easy local setup, use letters and numbers in the password, without quotes. Use the same password in `DATABASE_URL` if you plan to run Django outside Docker.

Example values:

```
DJANGO_SECRET_KEY=replace-with-a-long-random-value
DJANGO_DEBUG=false
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1

POSTGRES_DB=route_optimizer
POSTGRES_USER=route_user
POSTGRES_PASSWORD=RoutePass456
POSTGRES_PORT=5433

DATABASE_URL=postgres://route_user:RoutePass456@localhost:5433/route_optimizer
```

Start the application:

```
docker compose up --build
```

Compose starts PostgreSQL, applies migrations, and then starts the API. Keep this terminal open while using the API. If port `8000` is already in use, change the `web` service mapping in `docker-compose.yml` from `8000:8000` to `8001:8000`. Then use port `8001` in the URLs below.

Check that the API and database are ready:

```
Invoke-RestMethod http://localhost:8000/health
```

Expected response:

```json
{"status":"ok","database":"up"}
```

Stop the containers with `Ctrl+C`. To stop them from another terminal, run `docker compose down`. To also erase the Docker database data, run `docker compose down -v`.

## API documentation

Open Swagger UI in your browser:

```
http://localhost:8000/api/docs/
```

If you changed the web port to `8001`, use `http://localhost:8001/api/docs/` instead. The OpenAPI schema is at `/api/schema/` on the same host and port.

In Swagger, expand an endpoint, click **Try it out**, enter the request data, and click **Execute**.

## Try the API

Use `http://localhost:8000` as the base URL. If you changed the web port, replace `8000` with `8001`. In Postman, use **Body → raw → JSON** for POST requests and set `Content-Type: application/json`.

### 1. Check the service

```
GET /health
```

### 2. Create nodes

Send this request for each node you need:

```
POST /nodes
Content-Type: application/json
```

```json
{"name":"ServerA"}
```

Create more nodes, for example `ServerB`, `ServerC`, and `ServerD`. Node names are case-sensitive and may contain letters, numbers, dots, underscores, or hyphens.

### 3. Add one-way connections

Both nodes must exist before you add an edge.

```
POST /edges
Content-Type: application/json
```

```json
{
  "source": "ServerA",
  "destination": "ServerB",
  "latency": 12.5
}
```

This creates a connection from `ServerA` to `ServerB`. It does not create a connection in the reverse direction. Latency must be greater than zero and can have up to three decimal places.

You can add more connections, such as:

```json
{"source":"ServerB","destination":"ServerD","latency":10.9}
```

```json
{"source":"ServerA","destination":"ServerC","latency":5}
```

```json
{"source":"ServerC","destination":"ServerD","latency":40}
```

### 4. Find the lowest-latency route

```
POST /routes/shortest
Content-Type: application/json
```

```json
{
  "source": "ServerA",
  "destination": "ServerD"
}
```

With the sample connections above, the response is:

```json
{
  "total_latency": 23.4,
  "path": ["ServerA", "ServerB", "ServerD"]
}
```

### 5. List data and history

```
GET /nodes
GET /edges
GET /routes/history
```

Lists support `limit` and `offset`, for example `GET /nodes?limit=10&offset=0`. Route history can also be filtered by `source`, `destination`, `date_from`, and `date_to`.

### 6. Delete a node or edge

Use the numeric ID returned when creating a node or edge:

```
DELETE /nodes/1
DELETE /edges/1
```

Deleting a node also deletes its connected edges.

## Endpoint list

Health
GET /health checks API and database status.

Nodes
POST /nodes creates a node.

GET /nodes lists nodes.

DELETE /nodes/{id} deletes a node and its edges.

Edges
POST /edges creates a directed edge.

GET /edges lists edges.

DELETE /edges/{id} deletes an edge.

Routes
POST /routes/shortest finds the minimum-latency route.

GET /routes/history lists saved route queries.
## Run tests

The tests use pytest and pytest-django. PostgreSQL must be running for API and integration tests. The PostgreSQL account in `DATABASE_URL` must be allowed to create databases, because pytest-django creates a temporary test database.

### Run tests using Docker PostgreSQL

Start just the database from the project folder:

```
docker compose up -d db
```

In PowerShell, set the database URL for the test process. Match the user, password, database, and host-side port in your `.env` file:

```
$env:DATABASE_URL = "postgres://route_user:RoutePass456@localhost:5433/route_optimizer"
```

Install development requirements and run all tests:

```
pip install -r requirements-dev.txt
python -m pytest -v
```

The environment variable applies only to the current PowerShell window. Set it again in a new window. To run an individual group:

```
python -m pytest tests/unit -v
python -m pytest tests/api -v
python -m pytest tests/integration -v
```

On macOS or Linux, activate the virtual environment and export `DATABASE_URL` before running `python -m pytest -v`:

```bash
source .venv/bin/activate
export DATABASE_URL='postgres://route_user:RoutePass456@localhost:5433/route_optimizer'
python -m pytest -v
```

## Test folders

- `tests/unit/` tests the Dijkstra route algorithm directly.

- `tests/api/` sends simulated HTTP requests to the Django API and checks responses and validation.

- `tests/integration/` tests the application working with PostgreSQL, including database constraints and transactions.

- `tests/benchmarks/` contains performance tests. Run these separately with `make bench` where `make` is available.

