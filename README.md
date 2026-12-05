



<div align="center">

# Synapse LLM Gateway

**A distributed, OpenAI-compatible gateway for LLM APIs.**
It adds API-key auth, per-key rate limiting, response caching, automatic provider failover and request analytics in front of Groq and Google Gemini.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-4169E1?logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)
![ClickHouse](https://img.shields.io/badge/ClickHouse-analytics-FFCC01?logo=clickhouse&logoColor=black)
![Celery](https://img.shields.io/badge/Celery-RabbitMQ-37814A?logo=celery&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-Vite-3178C6?logo=typescript&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[Demo](#demo) · [Features](#features) · [Architecture](#architecture) · [Quick start](#quick-start) · [API](#api-reference) · [Testing](#testing) · [License](#license)

</div>

---

Point any OpenAI client at `/v1/chat/completions` with a gateway key and the gateway does the rest. Requests go to **Groq** first. If Groq fails, a **circuit breaker** sends them to **Google Gemini**, and the response is translated back to the OpenAI format, so the client never sees the switch. Every request is logged through an async **Celery → Redis → ClickHouse** pipeline and shown in a self-serve **developer portal**.

## Demo
https://github.com/user-attachments/assets/29769f61-c391-4d13-af49-ef7a7915b49f
<!--
  To play the video inline on GitHub: edit this README on github.com, drag
  demo/llm_gateway_demo_16x9.mp4 into the editor, and paste the generated
  https://github.com/user-attachments/assets/... link on its own line here.
-->

<p align="center">
  <a href="demo/llm_gateway_demo_16x9.mp4">
    <img src="docs/images/demo-thumbnail.jpg" alt="Synapse LLM Gateway: 60-second demo video (16:9)" width="100%">
  </a>
</p>

<p align="center"><sub>60-second walkthrough (1920×1080, 16:9): sign-up → API key → Groq request → failover to Gemini → rate limiting → analytics</sub></p>

## Features

| | |
|---|---|
| 🔌 **OpenAI-compatible** | Drop-in `POST /v1/chat/completions`. Works with the official OpenAI SDKs by changing `base_url`. |
| 🔀 **Automatic failover** | Groq is the primary provider, Gemini the fallback. A circuit breaker (`CLOSED → OPEN → HALF_OPEN`) stops calling a failing provider. |
| 🔁 **Format translation** | OpenAI requests are translated to Gemini's `generateContent` format, and responses back to OpenAI's. |
| 🚦 **Rate limiting** | Sliding-window limiter as an atomic Lua script on a Redis sorted set, 50 requests/min per key by default. |
| ⚡ **Response caching** | Identical requests are served from Redis per user (1h TTL), returning `X-Cache: HIT`. |
| 📊 **Async analytics** | Logging never blocks the request: Celery buffers logs in Redis and Celery Beat batch-inserts them into ClickHouse every 5s. |
| 🔐 **Security** | API keys stored only as SHA-256 hashes, bcrypt passwords, JWT portal sessions, provider keys kept out of URLs and logs. |
| 🖥️ **Developer portal** | Sign up, create / disable / delete keys, and view request volume, latency, cache-hit rate and live logs. |
| 🧪 **Tested** | 18 pytest tests against a mock LLM server (auth, caching, rate limits, failover, circuit breaker) plus a Locust load test. |

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/images/portal-dashboard.jpg" alt="Developer portal overview with request, latency and cache metrics"><br><sub><b>Portal overview:</b> requests, average latency, cache-hit rate, active keys</sub></td>
    <td width="50%"><img src="docs/images/live-logs.jpg" alt="Live request logs streamed from ClickHouse"><br><sub><b>Live logs:</b> every request with model, tokens, latency, status and cache state</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/failover-gemini.jpg" alt="Response served by Gemini after Groq failure"><br><sub><b>Failover:</b> Groq is down, so <code>x-gateway-provider: gemini</code> answers in the same OpenAI format</sub></td>
    <td width="50%"><img src="docs/images/rate-limit-burst.jpg" alt="Burst test showing 47 successful and 13 rate-limited requests"><br><sub><b>Rate limiting:</b> 60 parallel calls on one key, everything past 50/min gets <code>429</code></sub></td>
  </tr>
</table>

## Architecture

```mermaid
flowchart LR
    C[Client / OpenAI SDK] -->|Bearer sk_gtwy_...| G[FastAPI Gateway]
    P[Developer Portal<br/>TypeScript + Chart.js] -->|JWT| G

    G -->|users, hashed keys| PG[(PostgreSQL)]
    G -->|sliding-window rate limit<br/>response cache| R[(Redis)]

    G -->|primary| GQ[Groq<br/>GPT-OSS 120B]
    G -.->|failover via<br/>circuit breaker| GM[Google Gemini]

    G -->|log task| MQ[[RabbitMQ]]
    MQ --> W[Celery Worker]
    W -->|buffer| R
    B[Celery Beat<br/>every 5s] --> W
    W -->|batch insert| CH[(ClickHouse)]
    CH -->|analytics & logs| G
```

### Request lifecycle

1. **Authenticate.** The Bearer key is SHA-256 hashed and looked up in PostgreSQL. Raw keys are never stored. Unknown or disabled keys get `401`.
2. **Rate limit.** A Lua script trims the key's Redis sorted set to the last 60 seconds, counts it and records the request in one atomic step. Over the limit returns `429`.
3. **Cache lookup.** `model`, `messages`, `temperature`, `top_p` and `max_tokens` are hashed together with the user ID. On a hit the stored response is returned straight from Redis.
4. **Route.** The request goes to Groq (6s timeout). Each failure is counted by the circuit breaker; after **3 failures** it opens for **30s** and traffic goes straight to Gemini (20s timeout). After 30s one request is let through (`HALF_OPEN`) to test whether Groq has recovered.
5. **Log.** A fire-and-forget Celery task pushes the log entry to a Redis list. Celery Beat atomically renames the list every 5s, batch-inserts it into ClickHouse, and pushes it back if the insert fails, so no log is lost.

### Design notes

- **The request path never waits on analytics.** Writing to ClickHouse one row at a time is slow and puts it on the hot path. Buffering in Redis and inserting in batches keeps the request fast and suits ClickHouse's MergeTree engine.
- **The rate limiter fails open.** If Redis is unreachable, requests are allowed instead of the whole API going down.
- **Cache keys are scoped per user,** so one tenant can never receive another tenant's cached completion.
- **The Gemini API key is sent in the `x-goog-api-key` header,** not the query string, so it never appears in HTTP logs.
- **Model names are normalised.** Clients that send `gpt-*` model names (the OpenAI SDK default) are mapped to `PRIMARY_MODEL`.

## Tech stack

| Layer | Technology |
|---|---|
| API | FastAPI, Pydantic v2, httpx (async), SQLAlchemy 2 (async) + asyncpg |
| Storage | PostgreSQL 15 (users, keys), Redis 7 (rate limits, cache, log buffer), ClickHouse (request logs) |
| Background jobs | Celery 5, RabbitMQ, Celery Beat |
| LLM providers | Groq (`openai/gpt-oss-120b`), Google Gemini (`gemini-3.1-flash-lite`) |
| Auth | bcrypt, PyJWT, SHA-256 hashed API keys |
| Frontend | TypeScript, Vite, Chart.js |
| Testing | Pytest + pytest-asyncio, Locust |
| Deployment | Docker Compose (infrastructure), Dockerfile (Gunicorn + Uvicorn workers) |

## Quick start

### Prerequisites

- Python 3.12, Node.js 18+, Docker
- A [Groq API key](https://console.groq.com/keys) and a [Gemini API key](https://aistudio.google.com/apikey)

### 1. Start the infrastructure

```bash
docker compose up -d   # PostgreSQL, Redis, RabbitMQ, ClickHouse
```

### 2. Configure the environment

```bash
cp .env.example .env   # then set SECRET_KEY, GROQ_API_KEY and GEMINI_API_KEY
```

### 3. Install dependencies and create the tables

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt

python -m app.db.verify_infra     # checks every service and creates the tables
```

### 4. Build the developer portal

```bash
cd frontend && npm install && npm run build && cd ..
```

### 5. Run the API, worker and scheduler (three terminals)

```bash
uvicorn app.main:app --reload --port 8000
celery -A app.workers.celery_app worker --loglevel=info   # Windows: add --pool=solo
celery -A app.workers.celery_app beat --loglevel=info
```

| | URL |
|---|---|
| Developer portal | http://localhost:8000/portal/ |
| Interactive API docs | http://localhost:8000/docs |
| Health check | http://localhost:8000/health |
| RabbitMQ dashboard | http://localhost:15672 (guest / guest) |

## Configuration

All settings are read from `.env` (see [`.env.example`](.env.example)).

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | none (required) | Signs portal JWTs. Use a long random string. |
| `GROQ_API_KEY` | none | Primary provider key |
| `GEMINI_API_KEY` | none | Fallback provider key |
| `PRIMARY_MODEL` | `openai/gpt-oss-120b` | Groq model; also used for `gpt-*` model names |
| `FALLBACK_MODEL` | `gemini-3.1-flash-lite` | Gemini model used on failover |
| `FALLBACK_TIMEOUT_SECONDS` | `20.0` | Timeout for the Gemini call |
| `POSTGRES_*` | see `.env.example` | PostgreSQL connection (port `5433` in Docker Compose) |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection |
| `CLICKHOUSE_*` | see `.env.example` | ClickHouse connection |
| `CELERY_BROKER_URL` | `amqp://guest:guest@localhost:5672//` | RabbitMQ broker |

## Usage

Create a key in the portal (it is shown only once), then call the gateway like the OpenAI API:

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk_gtwy_..." \
  -H "Content-Type: application/json" \
  -d '{
        "model": "openai/gpt-oss-120b",
        "messages": [{"role": "user", "content": "Explain circuit breakers in one line."}]
      }'
```

With the official OpenAI Python SDK:

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="sk_gtwy_...")

resp = client.chat.completions.create(
    model="openai/gpt-oss-120b",
    messages=[{"role": "user", "content": "Hello!"}],
)
print(resp.choices[0].message.content)
```

Successful responses carry gateway headers:

| Header | Values |
|---|---|
| `X-Gateway-Provider` | `groq`, `gemini` or `cache` |
| `X-Cache` | `HIT` or `MISS` |
| `X-Gateway-Latency-Ms` | End-to-end latency inside the gateway |

## API reference

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/v1/chat/completions` | API key | OpenAI-compatible chat completion |
| `POST` | `/api/auth/register` | none | Create a user and return a first API key |
| `POST` | `/api/auth/key` | email + password | Issue an additional API key |
| `POST` | `/api/portal/register` | none | Create a portal account (returns JWT) |
| `POST` | `/api/portal/login` | none | Log in to the portal (returns JWT) |
| `GET` | `/api/portal/keys` | JWT | List your API keys |
| `POST` | `/api/portal/keys` | JWT | Create an API key |
| `POST` | `/api/portal/keys/{id}/toggle` | JWT | Enable or disable a key |
| `DELETE` | `/api/portal/keys/{id}` | JWT | Delete a key |
| `GET` | `/api/portal/analytics` | JWT | Totals, latency, cache-hit rate, hourly series |
| `GET` | `/api/portal/logs` | JWT | 50 most recent request logs |
| `GET` | `/health` | none | Liveness check |

Full interactive docs are served by FastAPI at `/docs`.

## Testing

The test suite starts a **mock LLM server** that stands in for Groq and Gemini, so it can simulate outages, slow responses and errors. The infrastructure from `docker compose up -d` must be running.

```bash
pytest                                                # 18 tests: auth, portal, routing
locust -f locustfile.py --host http://localhost:8000  # load test, UI at http://localhost:8089
```

What is covered:

- **Auth:** registration, duplicate emails, key issuance, invalid credentials, missing or invalid keys
- **Portal:** login and registration, key create / toggle / delete, analytics and logs, unauthorized access
- **Routing:** primary success, cache hits, rate limiting (`429`), failover to Gemini, circuit-breaker trip and recovery

## Project structure

```
.
├── app/
│   ├── api/            # routes: gateway (/v1), auth, portal + auth/rate-limit dependency
│   ├── core/           # settings (pydantic-settings), API-key hashing
│   ├── db/             # PostgreSQL, Redis, ClickHouse clients + infra check script
│   ├── models/         # SQLAlchemy models and ClickHouse schema
│   ├── schemas/        # Pydantic request / response models
│   ├── services/       # router + circuit breaker, translator, cache, rate limiter, auth
│   ├── workers/        # Celery app, log buffering and ClickHouse batch flush
│   └── main.py         # FastAPI app, mounts the portal at /portal
├── frontend/           # developer portal (Vite + TypeScript + Chart.js)
├── tests.py/           # pytest suite with mock LLM server
├── demo/               # 16:9 demo video
├── docs/images/        # README screenshots
├── docker-compose.yml  # PostgreSQL, Redis, RabbitMQ, ClickHouse
├── Dockerfile          # production image: Gunicorn + Uvicorn workers
├── locustfile.py       # load test
└── key_test.py         # minimal client script (reads GATEWAY_API_KEY)
```

## Roadmap

- [ ] Streaming responses (`stream: true`)
- [ ] Shared circuit-breaker state across workers through Redis
- [ ] More providers (OpenAI, Anthropic, Mistral)
- [ ] Token-based cost tracking and budgets per key
- [ ] Per-plan rate limits configurable from the portal

## License

Released under the [MIT License](LICENSE).
